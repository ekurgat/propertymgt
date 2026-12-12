from datetime import date
from decimal import Decimal
from itertools import pairwise
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.errors import DomainError
from app.models import Invoice, InvoiceLine, MeterReading, Property, Tenancy, Tenant, Unit
from app.readings import service
from app.readings.schemas import (
    BulkReadingsIn,
    GridRow,
    ReadingPoint,
    SavedReading,
    UnitReadingOut,
)

router = APIRouter(prefix="/api", tags=["readings"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanReadingsView = Annotated[CompanyContext, Depends(require_perm("readings.view"))]
CanReadingsManage = Annotated[CompanyContext, Depends(require_perm("readings.manage"))]

JUMP_FACTOR = 3  # flag consumption above 3× the unit's recent average (spec §8.1)


def _point(r: MeterReading | None) -> ReadingPoint | None:
    return None if r is None else ReadingPoint(id=r.id, reading_date=r.reading_date,
                                               value=r.value)


def _grid_row(ctx: CompanyContext, unit: Unit, on: date,
              tenancy: tuple[int, str] | None) -> GridRow:
    before = ctx.db.scalars(
        select(MeterReading)
        .where(MeterReading.unit_id == unit.id, MeterReading.reading_date < on)
        .order_by(MeterReading.reading_date.desc()).limit(4)
    ).all()
    current = ctx.db.scalars(
        select(MeterReading)
        .where(MeterReading.unit_id == unit.id, MeterReading.reading_date == on)
    ).first()
    prev = before[0] if before else None
    diffs = [a.value - b.value for a, b in pairwise(before)]
    avg = sum(diffs, Decimal(0)) / len(diffs) if diffs else None
    consumption = None
    flags = []
    if current is not None and prev is not None:
        consumption = current.value - prev.value
        if consumption < 0:
            flags.append("lower_than_previous")
        elif avg is not None and avg > 0 and consumption > JUMP_FACTOR * avg:
            flags.append("unusual_jump")
    return GridRow(
        unit_id=unit.id, unit_label=unit.label,
        tenancy_id=tenancy and tenancy[0], tenant_name=tenancy and tenancy[1],
        meter_number=unit.water_meter_number, previous=_point(prev), current=_point(current),
        consumption=consumption,
        average_consumption=None if avg is None else avg.quantize(Decimal("0.01")),
        flags=flags,
    )


@router.get("/properties/{pid}/readings-grid", response_model=list[GridRow])
def readings_grid(pid: int, ctx: CanReadingsView,
                  on: Annotated[date | None, Query(alias="date")] = None) -> list[GridRow]:
    """Bulk-entry grid: every active unit of the property with its previous reading (before
    `date`, default today), the reading on `date` if entered, and flags."""
    if ctx.db.get(Property, pid) is None:
        raise DomainError(404, "not_found")
    on = on or clock.today()
    units = ctx.db.scalars(
        select(Unit).where(Unit.property_id == pid, Unit.is_active).order_by(Unit.id)
    ).all()
    active = {
        uid: (tid, name)
        for uid, tid, name in ctx.db.execute(
            select(Tenancy.unit_id, Tenancy.id, Tenant.full_name)
            .join(Tenant, Tenant.id == Tenancy.tenant_id)
            .where(Tenancy.unit_id.in_([u.id for u in units]), Tenancy.status == "active")
        )
    } if units else {}
    return [_grid_row(ctx, u, on, active.get(u.id)) for u in units]


@router.post("/readings/bulk", response_model=list[SavedReading])
def bulk_readings(body: BulkReadingsIn, ctx: CanReadingsManage) -> list[SavedReading]:
    """Upsert one reading per unit on `reading_date` (all or nothing). Errors carry the
    offending `unit_id`: 404 unit_not_found, 422 reading_below_previous / reading_above_next,
    409 reading_already_billed / reading_conflict, 422 duplicate_unit. Draft invoices' water
    lines of those units are recomputed."""
    ids = [r.unit_id for r in body.readings]
    if len(set(ids)) != len(ids):
        dup = next(i for i in ids if ids.count(i) > 1)
        raise DomainError(422, "duplicate_unit", unit_id=dup)
    # lock every affected tenancy up front, in id order (no deadlock between bulk saves)
    service.lock_unit_tenancies(ctx.db, ids)
    out = []
    for item in body.readings:
        unit = ctx.db.get(Unit, item.unit_id)  # RLS: other companies' units are invisible
        if unit is None or not unit.is_active:
            raise DomainError(404, "unit_not_found", unit_id=item.unit_id)
        try:
            r = service.save_reading(ctx.db, company_id=ctx.company_id, user_id=ctx.user.id,
                                     unit_id=unit.id, on=body.reading_date, value=item.value,
                                     allow_lower=body.allow_lower)
        except DomainError as e:
            raise DomainError(e.status, e.code, unit_id=unit.id) from e
        out.append(SavedReading(id=r.id, unit_id=unit.id, reading_date=r.reading_date,
                                value=r.value))
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="readings.saved", entity_type="meter_reading", entity_id=None,
                data={"reading_date": body.reading_date.isoformat(),
                      "allow_lower": body.allow_lower,
                      "readings": [{"unit_id": r.unit_id, "value": f"{r.value:.2f}"}
                                   for r in out]})
    return out


@router.get("/units/{uid}/readings", response_model=list[UnitReadingOut])
def unit_readings(uid: int, ctx: CanReadingsView) -> list[UnitReadingOut]:
    """All readings of the unit, oldest first, with consumption and whether each is billed
    (on an issued invoice)."""
    if ctx.db.get(Unit, uid) is None:
        raise DomainError(404, "not_found")
    rows = ctx.db.scalars(
        select(MeterReading).where(MeterReading.unit_id == uid)
        .order_by(MeterReading.reading_date)
    ).all()
    billed = set(ctx.db.scalars(
        select(InvoiceLine.meta["reading_id"].astext)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.status.in_(("open", "closed")), InvoiceLine.category == "water",
               InvoiceLine.meta["reading_id"].astext.in_([str(r.id) for r in rows]))
    )) if rows else set()
    out = []
    for i, r in enumerate(rows):
        out.append(UnitReadingOut(
            id=r.id, reading_date=r.reading_date, value=r.value,
            consumption=None if i == 0 else r.value - rows[i - 1].value,
            billed=str(r.id) in billed,
        ))
    return out
