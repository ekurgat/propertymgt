from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.errors import DomainError
from app.models import Property, Tenancy, Tenant, Unit
from app.properties.schemas import (
    PropertyIn,
    PropertyOut,
    PropertyPatch,
    UnitBulkIn,
    UnitIn,
    UnitOut,
    UnitPatch,
)

router = APIRouter(prefix="/api", tags=["properties"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanPropertiesManage = Annotated[CompanyContext, Depends(require_perm("properties.manage"))]


def _not_found() -> DomainError:
    return DomainError(404, "not_found")


def _get_property(ctx: CompanyContext, pid: int) -> Property:
    p = ctx.db.get(Property, pid)  # RLS hides other companies' rows
    if p is None:
        raise _not_found()
    return p


def _get_unit(ctx: CompanyContext, uid: int) -> Unit:
    u = ctx.db.get(Unit, uid)
    if u is None:
        raise _not_found()
    return u


def _flush_unique(ctx: CompanyContext, code: str) -> None:
    try:
        with ctx.db.begin_nested():
            ctx.db.flush()
    except IntegrityError as e:
        raise DomainError(409, code) from e


def _ensure_vacant(ctx: CompanyContext, *conds) -> None:
    """409 unit_occupied if any unit matching `conds` has an active tenancy."""
    busy = ctx.db.scalar(
        select(Tenancy.id).join(Unit, Unit.id == Tenancy.unit_id)
        .where(Tenancy.status == "active", *conds).limit(1)
    )
    if busy is not None:
        raise DomainError(409, "unit_occupied")


def _occupied_counts():
    """Per property: active units that have an active tenancy."""
    return (
        select(Unit.property_id, func.count().label("occ"))
        .join(Tenancy, (Tenancy.unit_id == Unit.id) & (Tenancy.status == "active"))
        .where(Unit.is_active)
        .group_by(Unit.property_id)
        .subquery()
    )


def _prop_out(ctx: CompanyContext, p: Property) -> PropertyOut:
    count = ctx.db.scalar(
        select(func.count()).where(Unit.property_id == p.id, Unit.is_active)
    )
    occ = _occupied_counts()
    out = PropertyOut.model_validate(p, from_attributes=True)
    out.unit_count = count or 0
    out.occupied_count = ctx.db.scalar(
        select(occ.c.occ).where(occ.c.property_id == p.id)
    ) or 0
    return out


def _units_out(ctx: CompanyContext, units: list[Unit]) -> list[UnitOut]:
    """Units with vacancy info (active tenancy and its tenant's name)."""
    ids = [u.id for u in units]
    active = {
        uid: (tid, tenant_id, name)
        for uid, tid, tenant_id, name in ctx.db.execute(
            select(Tenancy.unit_id, Tenancy.id, Tenant.id, Tenant.full_name)
            .join(Tenant, Tenant.id == Tenancy.tenant_id)
            .where(Tenancy.unit_id.in_(ids), Tenancy.status == "active")
        )
    } if ids else {}
    out = []
    for u in units:
        o = UnitOut.model_validate(u, from_attributes=True)
        if u.id in active:
            o.occupied = True
            o.tenancy_id, o.tenant_id, o.tenant_name = active[u.id]
        out.append(o)
    return out


def _audit(ctx: CompanyContext, action: str, etype: str, eid: int, data=None) -> None:
    write_audit(
        ctx.db,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        action=action,
        entity_type=etype,
        entity_id=eid,
        data=data,
    )


def _jsonable(d: dict) -> dict:
    return {k: (str(v) if v is not None and not isinstance(v, str | int | bool) else v)
            for k, v in d.items()}


@router.get("/properties", response_model=list[PropertyOut])
def list_properties(ctx: Ctx, include_archived: bool = False) -> list[PropertyOut]:
    counts = (
        select(Unit.property_id, func.count().label("n"))
        .where(Unit.is_active)
        .group_by(Unit.property_id)
        .subquery()
    )
    occ = _occupied_counts()
    q = (
        select(Property, func.coalesce(counts.c.n, 0), func.coalesce(occ.c.occ, 0))
        .outerjoin(counts, counts.c.property_id == Property.id)
        .outerjoin(occ, occ.c.property_id == Property.id)
    )
    if not include_archived:
        q = q.where(Property.is_active)
    out = []
    for p, n, occupied in ctx.db.execute(q.order_by(func.lower(Property.name))):
        o = PropertyOut.model_validate(p, from_attributes=True)
        o.unit_count = n
        o.occupied_count = occupied
        out.append(o)
    return out


@router.post("/properties", response_model=PropertyOut, status_code=201)
def create_property(body: PropertyIn, ctx: CanPropertiesManage) -> PropertyOut:
    p = Property(company_id=ctx.company_id, **body.model_dump())
    ctx.db.add(p)
    _flush_unique(ctx, "duplicate_name")
    _audit(ctx, "property.created", "property", p.id, _jsonable(body.model_dump()))
    return _prop_out(ctx, p)


@router.get("/properties/{pid}", response_model=PropertyOut)
def get_property(pid: int, ctx: Ctx) -> PropertyOut:
    return _prop_out(ctx, _get_property(ctx, pid))


@router.patch("/properties/{pid}", response_model=PropertyOut)
def update_property(pid: int, body: PropertyPatch, ctx: CanPropertiesManage) -> PropertyOut:
    p = _get_property(ctx, pid)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(p, k, v)
    if changes:
        _flush_unique(ctx, "duplicate_name")
        _audit(ctx, "property.updated", "property", p.id, _jsonable(changes))
    return _prop_out(ctx, p)


@router.post("/properties/{pid}/archive", response_model=PropertyOut)
def archive_property(pid: int, ctx: CanPropertiesManage) -> PropertyOut:
    p = _get_property(ctx, pid)
    _ensure_vacant(ctx, Unit.property_id == p.id)
    p.is_active = False
    ctx.db.execute(
        update(Unit).where(Unit.property_id == p.id, Unit.is_active).values(is_active=False)
    )
    ctx.db.flush()
    ctx.db.refresh(p)
    _audit(ctx, "property.archived", "property", p.id)
    return _prop_out(ctx, p)


@router.get("/properties/{pid}/units", response_model=list[UnitOut])
def list_units(pid: int, ctx: Ctx, include_archived: bool = False) -> list[UnitOut]:
    _get_property(ctx, pid)
    q = select(Unit).where(Unit.property_id == pid)
    if not include_archived:
        q = q.where(Unit.is_active)
    return _units_out(ctx, list(ctx.db.scalars(q.order_by(Unit.id))))


@router.post("/properties/{pid}/units", response_model=UnitOut, status_code=201)
def create_unit(pid: int, body: UnitIn, ctx: CanPropertiesManage) -> Unit:
    _get_property(ctx, pid)
    u = Unit(company_id=ctx.company_id, property_id=pid, **body.model_dump())
    ctx.db.add(u)
    _flush_unique(ctx, "duplicate_label")
    _audit(ctx, "unit.created", "unit", u.id, _jsonable(body.model_dump()))
    return u


@router.post("/properties/{pid}/units/bulk", response_model=list[UnitOut], status_code=201)
def create_units_bulk(pid: int, body: UnitBulkIn, ctx: CanPropertiesManage) -> list[UnitOut]:
    """All or nothing: any label already used in the property (any case, archived too) is a 409."""
    _get_property(ctx, pid)
    labels = body.labels()
    taken = ctx.db.scalars(
        select(Unit.label).where(
            Unit.property_id == pid, func.lower(Unit.label).in_([lb.lower() for lb in labels])
        )
    ).all()
    if taken:
        raise DomainError(409, "duplicate_label", labels=sorted(taken))
    units = [
        Unit(company_id=ctx.company_id, property_id=pid, label=lb,
             unit_type=body.unit_type, default_rent=body.default_rent)
        for lb in labels
    ]
    ctx.db.add_all(units)
    _flush_unique(ctx, "duplicate_label")
    _audit(ctx, "unit.bulk_created", "property", pid,
           _jsonable({**body.model_dump(), "labels": ", ".join(labels)}))
    return _units_out(ctx, units)


@router.patch("/units/{uid}", response_model=UnitOut)
def update_unit(uid: int, body: UnitPatch, ctx: CanPropertiesManage) -> UnitOut:
    u = _get_unit(ctx, uid)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(u, k, v)
    if changes:
        _flush_unique(ctx, "duplicate_label")
        _audit(ctx, "unit.updated", "unit", u.id, _jsonable(changes))
    return _units_out(ctx, [u])[0]


@router.post("/units/{uid}/archive", response_model=UnitOut)
def archive_unit(uid: int, ctx: CanPropertiesManage) -> UnitOut:
    u = _get_unit(ctx, uid)
    _ensure_vacant(ctx, Unit.id == u.id)
    u.is_active = False
    ctx.db.flush()
    _audit(ctx, "unit.archived", "unit", u.id)
    return _units_out(ctx, [u])[0]
