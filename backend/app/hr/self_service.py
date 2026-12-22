"""Employee <-> login link, and a linked user's own payslips.

HR (hr.manage) links an employee to a user who already signs in to the company as admin or
staff. That user then sees their own payslips from approved runs, whatever their role's
permissions: every query here is narrowed to the employee linked to the signed-in user.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select

from app.audit import write_audit
from app.auth.deps import CompanyContext, get_company_context
from app.errors import DomainError
from app.hr import service
from app.hr.deps import require_hr
from app.hr.router import _one
from app.hr.schemas import EmployeeOut
from app.models import Company, Employee, Membership, PayrollLine, PayrollRun, User
from app.payroll import payslip_pdf
from app.tenants.schemas import MoneyOut

STAFF_ROLES = ("company_admin", "company_staff")

router = APIRouter(tags=["hr"])

HrView = Annotated[CompanyContext, Depends(require_hr("hr.view"))]
HrManage = Annotated[CompanyContext, Depends(require_hr("hr.manage"))]


class LinkableUserOut(BaseModel):
    id: int
    full_name: str
    email: str
    employee_id: int | None  # the employee this user is already linked to


class LinkIn(BaseModel):
    user_id: int | None  # null unlinks


class MyEmployeeOut(BaseModel):
    id: int
    number: str
    full_name: str


class MyPayslipOut(BaseModel):
    line_id: int
    run_id: int
    year: int
    month: int
    kind: str
    sequence: int
    gross: MoneyOut
    net: MoneyOut


@router.get("/api/hr/users", response_model=list[LinkableUserOut])
def linkable_users(ctx: HrView):
    """Active admins and staff of the company, for the "Link user" picker."""
    db = ctx.db
    rows = db.execute(
        select(User.id, User.full_name, User.email)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.company_id == ctx.company_id, Membership.is_active,
               Membership.role.in_(STAFF_ROLES), User.is_active)
        .distinct().order_by(User.full_name, User.id)).all()
    linked = dict(db.execute(select(Employee.user_id, Employee.id)
                             .where(Employee.user_id.is_not(None))).all())
    return [LinkableUserOut(id=i, full_name=n or e, email=e, employee_id=linked.get(i))
            for i, n, e in rows]


@router.put("/api/hr/employees/{employee_id}/user", response_model=EmployeeOut)
def link_user(employee_id: int, body: LinkIn, ctx: HrManage):
    """404 user_not_member (not an active admin/staff of this company); 409 user_already_linked."""
    db = ctx.db
    e = service.get_employee(db, employee_id, lock=True)
    before = e.user_id
    if body.user_id is not None and body.user_id != before:
        member = db.scalar(select(Membership.id).join(User, User.id == Membership.user_id).where(
            Membership.company_id == ctx.company_id, Membership.user_id == body.user_id,
            Membership.is_active, Membership.role.in_(STAFF_ROLES), User.is_active).limit(1))
        if member is None:
            raise DomainError(404, "user_not_member")
        if db.scalar(select(Employee.id).where(Employee.user_id == body.user_id,
                                               Employee.id != e.id)):
            raise DomainError(409, "user_already_linked")
    if body.user_id != before:
        e.user_id = body.user_id
        db.flush()
        write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                    action="hr.employee.user_linked" if body.user_id else "hr.employee.user_unlinked",
                    entity_type="employee", entity_id=e.id,
                    data={"user_id": body.user_id, "previous_user_id": before})
    return _one(ctx, e)


# --- the signed-in user's own records ---

def _my_context(ctx: Annotated[CompanyContext, Depends(get_company_context)]) -> CompanyContext:
    if not ctx.db.scalar(select(Company.hr_enabled).where(Company.id == ctx.company_id)):
        raise DomainError(404, "hr_not_enabled")
    return ctx


Mine = Annotated[CompanyContext, Depends(_my_context)]


def _my_employee(ctx: CompanyContext) -> Employee | None:
    if not set(ctx.roles) & set(STAFF_ROLES):  # tenants never see employee rows
        return None
    return ctx.db.scalar(select(Employee).where(Employee.user_id == ctx.user.id))


@router.get("/api/my/employee", response_model=MyEmployeeOut | None)
def my_employee(ctx: Mine):
    """The employee record linked to the signed-in user in this company, or null."""
    return _my_employee(ctx)


@router.get("/api/my/payslips", response_model=list[MyPayslipOut])
def my_payslips(ctx: Mine):
    """Own payslips from approved (or paid) runs, newest first; empty when not linked."""
    e = _my_employee(ctx)
    if e is None:
        return []
    rows = ctx.db.execute(
        select(PayrollLine, PayrollRun).join(PayrollRun, PayrollRun.id == PayrollLine.run_id)
        .where(PayrollLine.employee_id == e.id, PayrollLine.skipped.is_(False),
               PayrollRun.status != "draft")
        .order_by(PayrollRun.year.desc(), PayrollRun.month.desc(), PayrollRun.sequence.desc(),
                  PayrollRun.id.desc())).all()
    return [MyPayslipOut(line_id=l.id, run_id=r.id, year=r.year, month=r.month, kind=r.kind,
                         sequence=r.sequence, gross=l.gross, net=l.net) for l, r in rows]


@router.get("/api/my/payslips/{payroll_line_id}")
def my_payslip(payroll_line_id: int, ctx: Mine) -> Response:
    """PDF of one own payslip; 404 line_not_found for anyone else's line, a draft or a skip."""
    e = _my_employee(ctx)
    line = ctx.db.get(PayrollLine, payroll_line_id)
    run = ctx.db.get(PayrollRun, line.run_id) if line is not None else None
    if e is None or line is None or line.employee_id != e.id or line.skipped or run.status == "draft":
        raise DomainError(404, "line_not_found")
    data = payslip_pdf.payslip_data(ctx.db, line.id)
    return Response(payslip_pdf.render_payslip_pdf(data), media_type="application/pdf",
                    headers={"Content-Disposition":
                             f'inline; filename="{payslip_pdf.payslip_filename(data)}"'})
