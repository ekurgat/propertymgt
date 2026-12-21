from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.auth.deps import CurrentUser, get_current_user
from app.config import get_settings
from app.db import platform_session
from app.emailer import EmailSender, OutboxSender, get_email_sender
from app.errors import DomainError
from app.models import Company
from app.tenants.schemas import MoneyOut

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
    hr_enabled: bool


@router.get("/companies", response_model=list[PlatformCompanyOut])
def list_companies(
    admin: Admin,
    db: PlatformDb,
    status: Literal["pending", "active", "suspended"] | None = Query(None),
) -> list[PlatformCompanyOut]:
    q = """
        select c.id, c.name, c.status, c.email, c.phone, c.created_at, c.hr_enabled,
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


def _approval_email(db: Session, company_id: int, sender: EmailSender) -> None:
    """Tell the company's admins that the registration is approved and they can sign in."""
    name = db.execute(select(Company.name).where(Company.id == company_id)).scalar_one()
    admins = db.execute(text(
        "select distinct u.email from memberships m join users u on u.id = m.user_id "
        "where m.company_id = :c and m.role = 'company_admin' and m.is_active and u.is_active"),
        {"c": company_id}).scalars().all()
    body = "\n".join([
        f"Hello {name},", "",
        f"Your registration of {name} on TenMS has been approved. Your account is now active.",
        "", f"Sign in here: {get_settings().frontend_base_url}/login", "",
        "Start by adding your properties and their units, then enrol your tenants."])
    for email in admins:
        sender.send(email, f"{name} is approved on TenMS", body)


@router.post("/companies/{company_id}/approve")
def approve(company_id: int, admin: Admin, db: PlatformDb, tasks: BackgroundTasks,
            sender: Annotated[EmailSender, Depends(get_email_sender)]) -> dict[str, object]:
    """Approve a pending company and email its admins. The email is queued in this request's
    transaction (a refused approval sends nothing) and delivered after it commits."""
    out = _transition("approve", company_id, admin, db)
    _approval_email(db, company_id, OutboxSender(db, sender, tasks))
    return out


@router.post("/companies/{company_id}/suspend")
def suspend(company_id: int, admin: Admin, db: PlatformDb) -> dict[str, object]:
    return _transition("suspend", company_id, admin, db)


@router.post("/companies/{company_id}/reactivate")
def reactivate(company_id: int, admin: Admin, db: PlatformDb) -> dict[str, object]:
    return _transition("reactivate", company_id, admin, db)


class HrSwitchIn(BaseModel):
    enabled: bool


@router.post("/companies/{company_id}/hr")
def set_hr_enabled(company_id: int, body: HrSwitchIn, admin: Admin,
                   db: PlatformDb) -> dict[str, object]:
    """Switch the HR & Payroll module on or off for a company."""
    before = db.execute(select(Company.hr_enabled).where(Company.id == company_id)).first()
    if before is None:
        raise DomainError(404, "not_found")
    db.execute(update(Company).where(Company.id == company_id).values(hr_enabled=body.enabled))
    write_audit(db, company_id=company_id, actor_user_id=admin.id,
                action="platform.hr_enabled", entity_type="company", entity_id=company_id,
                data={"from": bool(before[0]), "to": body.enabled})
    return {"id": company_id, "hr_enabled": body.enabled}


# ---- Platform dashboard -------------------------------------------------------------


class CompanyCounts(BaseModel):
    total: int
    pending: int
    active: int
    suspended: int
    new_this_month: int


class PlatformTotals(BaseModel):
    properties: int
    units: int
    occupied: int
    active_tenancies: int
    staff_users: int
    portal_tenants: int
    collected_this_month: MoneyOut
    payments_this_month: int
    open_maintenance: int


class SignupMonth(BaseModel):
    month: date  # 1st of the month
    signups: int


class CompanyUsage(BaseModel):
    id: int
    name: str
    status: str
    created_at: datetime
    admin_email: str | None
    properties: int
    units: int
    occupied: int
    staff_users: int
    collected_this_month: MoneyOut
    last_activity: datetime | None


class PlatformDashboard(BaseModel):
    as_at: date
    companies: CompanyCounts
    totals: PlatformTotals
    signups_by_month: list[SignupMonth]  # last 12 months, oldest first
    pending: list[PlatformCompanyOut]  # oldest waiting first, at most 5
    by_company: list[CompanyUsage]  # every company, most units first


def _month_start(d: date, back: int = 0) -> date:
    y, m = d.year, d.month - back
    while m < 1:
        y, m = y - 1, m + 12
    return date(y, m, 1)


@router.get("/dashboard", response_model=PlatformDashboard)
def platform_dashboard(admin: Admin, db: PlatformDb) -> PlatformDashboard:
    """Counts across every company (platform role bypasses RLS). Months are Nairobi months;
    collected = matched payments with paid_at in the current Nairobi month."""
    today = clock.today()
    this_month = _month_start(today)
    first_month = _month_start(today, 11)
    p = {"m": this_month, "f": first_month, "tz": "Africa/Nairobi"}

    c = db.execute(text("""
        select count(*) as total,
               count(*) filter (where status = 'pending') as pending,
               count(*) filter (where status = 'active') as active,
               count(*) filter (where status = 'suspended') as suspended,
               count(*) filter (where (created_at at time zone :tz)::date >= :m) as new_this_month
        from companies"""), p).mappings().one()

    usage = db.execute(text("""
        select c.id, c.name, c.status, c.created_at,
               (select u.email from memberships m join users u on u.id = m.user_id
                 where m.company_id = c.id and m.role = 'company_admin'
                 order by m.id limit 1) as admin_email,
               (select count(*) from properties p where p.company_id = c.id and p.is_active) as properties,
               (select count(*) from units u join properties p on p.id = u.property_id
                 where u.company_id = c.id and u.is_active and p.is_active) as units,
               (select count(distinct t.unit_id) from tenancies t join units u on u.id = t.unit_id
                 join properties p on p.id = u.property_id
                 where t.company_id = c.id and t.status = 'active' and u.is_active and p.is_active) as occupied,
               (select count(*) from memberships m where m.company_id = c.id and m.is_active
                 and m.role in ('company_admin', 'company_staff')) as staff_users,
               (select coalesce(sum(amount), 0) from payments y where y.company_id = c.id
                 and y.status = 'matched' and (y.paid_at at time zone :tz)::date >= :m) as collected_this_month,
               (select max(a.created_at) from audit_log a where a.company_id = c.id) as last_activity
        from companies c
        order by units desc, c.name"""), p).mappings().all()

    other = db.execute(text("""
        select (select count(*) from tenancies where status = 'active') as active_tenancies,
               (select count(*) from memberships where role = 'tenant' and is_active) as portal_tenants,
               (select count(*) from payments where status = 'matched'
                 and (paid_at at time zone :tz)::date >= :m) as payments_this_month,
               (select count(*) from maintenance_requests
                 where status in ('open', 'in_progress')) as open_maintenance"""), p).mappings().one()

    signups = dict(db.execute(text("""
        select date_trunc('month', (created_at at time zone :tz))::date as month, count(*)
        from companies where (created_at at time zone :tz)::date >= :f group by 1"""), p).all())
    months = [_month_start(today, back) for back in range(11, -1, -1)]

    by_company = [CompanyUsage(**r) for r in usage]
    pending = sorted((r for r in by_company if r.status == "pending"), key=lambda r: r.created_at)[:5]
    write_audit(db, company_id=None, actor_user_id=admin.id, action="platform.dashboard.view",
                entity_type="company", entity_id=None, data={})
    return PlatformDashboard(
        as_at=today,
        companies=CompanyCounts(**c),
        totals=PlatformTotals(
            properties=sum(r.properties for r in by_company),
            units=sum(r.units for r in by_company),
            occupied=sum(r.occupied for r in by_company),
            staff_users=sum(r.staff_users for r in by_company),
            collected_this_month=sum((r.collected_this_month for r in by_company), Decimal(0)),
            **other,
        ),
        signups_by_month=[SignupMonth(month=m, signups=signups.get(m, 0)) for m in months],
        pending=[PlatformCompanyOut(id=r.id, name=r.name, status=r.status, email=None, phone=None,
                                    created_at=r.created_at, admin_email=r.admin_email,
                                    hr_enabled=False)
                 for r in pending],
        by_company=by_company,
    )
