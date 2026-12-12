"""Complaints and maintenance requests (migration 0013). Runs under the caller's RLS context:
staff see the whole company, a portal tenant only the requests of their own tenancies."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.errors import DomainError
from app.maintenance.schemas import DONE_STATUSES, OPEN_STATUSES
from app.models import MaintenanceRequest, Property, Tenancy, Tenant, Unit


def _local_day(ts: datetime) -> date:
    return ts.astimezone(clock.TZ).date()


def _row(m: MaintenanceRequest, p: Property, u: Unit | None, tn: Tenant | None,
         today: date) -> dict[str, Any]:
    created = _local_day(m.created_at)
    end = _local_day(m.resolved_at) if m.resolved_at else today
    return {
        "id": m.id, "property_id": m.property_id, "property_name": p.name,
        "unit_id": m.unit_id, "unit_label": u and u.label, "tenancy_id": m.tenancy_id,
        "tenant_name": tn and tn.full_name, "kind": m.kind, "category": m.category,
        "priority": m.priority, "title": m.title, "description": m.description,
        "status": m.status, "assigned_to": m.assigned_to,
        "resolution_note": m.resolution_note, "reported_via": m.reported_via,
        "reported_by_user_id": m.reported_by_user_id, "created_at": m.created_at,
        "updated_at": m.updated_at, "resolved_at": m.resolved_at,
        "age_days": max(0, (today - created).days), "days_open": max(0, (end - created).days),
    }


def rows(db: Session, *conds) -> list[dict[str, Any]]:
    """Requests matching `conds`, newest first, with names and ages."""
    stmt = (
        select(MaintenanceRequest, Property, Unit, Tenant)
        .join(Property, Property.id == MaintenanceRequest.property_id)
        .outerjoin(Unit, Unit.id == MaintenanceRequest.unit_id)
        .outerjoin(Tenancy, Tenancy.id == MaintenanceRequest.tenancy_id)
        .outerjoin(Tenant, Tenant.id == Tenancy.tenant_id)
        .where(*conds)
        .order_by(MaintenanceRequest.created_at.desc(), MaintenanceRequest.id.desc())
    )
    today = clock.today()
    return [_row(m, p, u, tn, today) for m, p, u, tn in db.execute(stmt)]


def one(db: Session, request_id: int) -> dict[str, Any]:
    found = rows(db, MaintenanceRequest.id == request_id)
    if not found:
        raise DomainError(404, "not_found")
    return found[0]


def created_between(first: date, last: date):
    """Condition: created on Nairobi dates first..last inclusive."""
    return (MaintenanceRequest.created_at >= datetime.combine(first, time.min, tzinfo=clock.TZ),
            MaintenanceRequest.created_at
            < datetime.combine(last + timedelta(days=1), time.min, tzinfo=clock.TZ))


def open_counts(db: Session, property_id: int | None = None) -> tuple[int, int]:
    """(open + in_progress, of which urgent), company-wide or for one property."""
    stmt = (select(func.count(),
                   func.count().filter(MaintenanceRequest.priority == "urgent"))
            .where(MaintenanceRequest.status.in_(OPEN_STATUSES)))
    if property_id is not None:
        stmt = stmt.where(MaintenanceRequest.property_id == property_id)
    total, urgent = db.execute(stmt).one()
    return total, urgent


def create(db: Session, *, company_id: int, actor_user_id: int | None, property_id: int,
           unit_id: int | None, tenancy_id: int | None, kind: str, category: str,
           priority: str, title: str, description: str, reported_via: str) -> MaintenanceRequest:
    m = MaintenanceRequest(
        company_id=company_id, property_id=property_id, unit_id=unit_id, tenancy_id=tenancy_id,
        kind=kind, category=category, priority=priority, title=title, description=description,
        reported_by_user_id=actor_user_id, reported_via=reported_via)
    db.add(m)
    db.flush()
    db.refresh(m)
    return m


def apply_patch(m: MaintenanceRequest, changes: dict[str, Any]) -> dict[str, Any]:
    """Apply PATCH fields; returns {field: [old, new]} of what changed. Moving to
    resolved/closed sets resolved_at (kept when moving between the two); reopening (open /
    in_progress) clears it."""
    diff = {}
    for k, v in changes.items():
        old = getattr(m, k)
        if old != v:
            diff[k] = [old, v]
            setattr(m, k, v)
    if "status" in diff:
        if m.status in DONE_STATUSES and m.resolved_at is None:
            m.resolved_at = func.now()
        elif m.status in OPEN_STATUSES:
            m.resolved_at = None
    if diff:
        m.updated_at = func.now()
    return diff


def audit(db: Session, *, company_id: int, actor_user_id: int | None, action: str,
          request_id: int, data: dict[str, Any]) -> None:
    write_audit(db, company_id=company_id, actor_user_id=actor_user_id, action=action,
                entity_type="maintenance_request", entity_id=request_id, data=data)


def summary(items: list[dict[str, Any]]) -> list[str]:
    """PDF subtitle lines: counts by status and kind, average days to resolve."""
    by_status = Counter(r["status"] for r in items)
    by_kind = Counter(r["kind"] for r in items)
    done = [r["days_open"] for r in items if r["resolved_at"] is not None]
    avg = f"{sum(done) / len(done):.1f} days ({len(done)} resolved)" if done else "-"
    return [
        "By status: " + " · ".join(f"{s.replace('_', ' ').capitalize()} {by_status[s]}"
                                   for s in (*OPEN_STATUSES, *DONE_STATUSES)),
        (f"By kind: Complaints {by_kind['complaint']} · Maintenance {by_kind['maintenance']}"
         f" · Average time to resolve: {avg}"),
    ]
