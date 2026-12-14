"""Complaints and maintenance requests (staff). The tenant portal's routes are in
app/portal/router.py; the report is GET /api/reports/maintenance."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.auth.deps import CompanyContext, require_perm, require_role
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.maintenance import service
from app.maintenance.schemas import (
    Kind,
    MaintenanceIn,
    MaintenanceOut,
    MaintenancePatch,
    Status,
)
from app.models import MaintenanceRequest, Property, Tenancy, Unit

router = APIRouter(prefix="/api", tags=["maintenance"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanMaintenanceView = Annotated[CompanyContext, Depends(require_perm("maintenance.view"))]
CanMaintenanceManage = Annotated[CompanyContext, Depends(require_perm("maintenance.manage"))]
Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]  # sent after commit


@router.get("/maintenance", response_model=list[MaintenanceOut])
def list_requests(ctx: CanMaintenanceView, status: Status | None = None, property_id: int | None = None,
                  kind: Kind | None = None) -> list[dict]:
    conds = []
    if status is not None:
        conds.append(MaintenanceRequest.status == status)
    if property_id is not None:
        conds.append(MaintenanceRequest.property_id == property_id)
    if kind is not None:
        conds.append(MaintenanceRequest.kind == kind)
    return service.rows(ctx.db, *conds)


@router.post("/maintenance", response_model=MaintenanceOut, status_code=201)
def create_request(body: MaintenanceIn, ctx: CanMaintenanceManage) -> dict:
    """404 property_not_found / unit_not_found; 422 unit_not_in_property. tenancy_id is the
    unit's active tenancy (none for a vacant unit or a common area)."""
    db = ctx.db
    if db.get(Property, body.property_id) is None:
        raise DomainError(404, "property_not_found")
    tenancy_id = None
    if body.unit_id is not None:
        unit = db.get(Unit, body.unit_id)
        if unit is None:
            raise DomainError(404, "unit_not_found")
        if unit.property_id != body.property_id:
            raise DomainError(422, "unit_not_in_property")
        tenancy_id = db.scalar(select(Tenancy.id).where(
            Tenancy.unit_id == unit.id, Tenancy.status == "active").order_by(Tenancy.id.desc()))
    m = service.create(
        db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
        property_id=body.property_id, unit_id=body.unit_id, tenancy_id=tenancy_id,
        kind=body.kind, category=body.category, priority=body.priority, title=body.title,
        description=body.description, reported_via="staff")
    service.audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                  action="maintenance.created", request_id=m.id,
                  data={"kind": m.kind, "category": m.category, "priority": m.priority,
                        "title": m.title, "property_id": m.property_id, "unit_id": m.unit_id,
                        "tenancy_id": m.tenancy_id, "reported_via": "staff"})
    return service.one(db, m.id)


@router.patch("/maintenance/{request_id}", response_model=MaintenanceOut)
def update_request(request_id: int, body: MaintenancePatch, ctx: CanMaintenanceManage,
                   sender: Sender) -> dict:
    """Save the changes; with `notify_assignee`, then email the request to the responsible
    person (422 assignee_email_required when no address is on the request)."""
    db = ctx.db
    m = db.get(MaintenanceRequest, request_id, with_for_update=True)  # RLS: own company
    if m is None:
        raise DomainError(404, "not_found")
    changes = body.model_dump(exclude_unset=True)
    notify = changes.pop("notify_assignee", False)
    diff = service.apply_patch(m, changes)
    if diff:
        db.flush()
        service.audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                      action="maintenance.updated", request_id=m.id, data=diff)
    if notify:
        to = service.notify_assignee(db, m, sender)
        db.flush()
        service.audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                      action="maintenance.assignee_notified", request_id=m.id, data={"to": to})
    return service.one(db, m.id)
