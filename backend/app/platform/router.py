from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.auth.deps import CurrentUser, get_current_user
from app.db import platform_session
from app.errors import DomainError
from app.models import Company

PlatformDb = Annotated[Session, Depends(platform_session, scope="function")]


def require_platform_admin(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> CurrentUser:
    if not user.is_platform_admin:
        raise DomainError(403, "forbidden")
    return user


Admin = Annotated[CurrentUser, Depends(require_platform_admin)]

router = APIRouter(prefix="/api/platform", tags=["platform"])

# verb -> (required current status, new status)
TRANSITIONS = {
    "approve": ("pending", "active"),
    "suspend": ("active", "suspended"),
    "reactivate": ("suspended", "active"),
}


class PlatformCompanyOut(BaseModel):
    id: int
    name: str
    status: str
    email: str | None
    phone: str | None
    created_at: datetime
    admin_email: str | None


@router.get("/companies", response_model=list[PlatformCompanyOut])
def list_companies(
    admin: Admin,
    db: PlatformDb,
    status: Literal["pending", "active", "suspended"] | None = Query(None),
) -> list[PlatformCompanyOut]:
    q = """
        select c.id, c.name, c.status, c.email, c.phone, c.created_at,
               (select u.email from memberships m join users u on u.id = m.user_id
                 where m.company_id = c.id and m.role = 'company_admin'
                 order by m.id limit 1) as admin_email
        from companies c
        where (cast(:s as text) is null or c.status = :s)
        order by c.created_at desc, c.id desc
    """
    rows = db.execute(text(q), {"s": status}).mappings().all()
    write_audit(db, company_id=None, actor_user_id=admin.id, action="platform.company.list",
                entity_type="company", entity_id=None, data={"status": status})
    return [PlatformCompanyOut(**r) for r in rows]


def _transition(verb: str, company_id: int, admin: CurrentUser, db: Session) -> dict[str, object]:
    required, new = TRANSITIONS[verb]
    company = db.execute(
        select(Company.status).where(Company.id == company_id)
    ).first()
    if company is None:
        raise DomainError(404, "not_found")
    values: dict[str, object] = {"status": new}
    if verb == "approve":
        values["approved_at"] = func.now()
    result = db.execute(
        update(Company).where(Company.id == company_id, Company.status == required).values(**values)
    )
    if result.rowcount != 1:
        raise DomainError(409, "invalid_status")
    write_audit(db, company_id=company_id, actor_user_id=admin.id,
                action=f"platform.company.{verb}", entity_type="company", entity_id=company_id,
                data={"from": required, "to": new})
    return {"id": company_id, "status": new}


@router.post("/companies/{company_id}/approve")
def approve(company_id: int, admin: Admin, db: PlatformDb) -> dict[str, object]:
    return _transition("approve", company_id, admin, db)


@router.post("/companies/{company_id}/suspend")
def suspend(company_id: int, admin: Admin, db: PlatformDb) -> dict[str, object]:
    return _transition("suspend", company_id, admin, db)


@router.post("/companies/{company_id}/reactivate")
def reactivate(company_id: int, admin: Admin, db: PlatformDb) -> dict[str, object]:
    return _transition("reactivate", company_id, admin, db)
