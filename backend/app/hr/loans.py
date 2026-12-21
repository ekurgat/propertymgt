"""Staff loans and salary advances: recovery balances and instalments for payroll runs."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.auth.deps import CompanyContext
from app.errors import DomainError
from app.hr import service
from app.hr.deps import require_hr
from app.models import EmployeeLoan, PayrollLine, PayrollLineItem, PayrollRun
from app.tenants.schemas import MoneyOut

router = APIRouter(prefix="/api/hr", tags=["hr"])

PayView = Annotated[CompanyContext, Depends(require_hr("payroll.view"))]
PayRun = Annotated[CompanyContext, Depends(require_hr("payroll.run"))]
PayApprove = Annotated[CompanyContext, Depends(require_hr("payroll.approve"))]

_Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class LoanIn(BaseModel):
    kind: Literal["loan", "advance"]
    principal: _Money
    instalment: _Money | None = None
    start_month: date
    opening_recovered: Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)] = Decimal("0")
    notes: Annotated[str, Field(max_length=500)] | None = None


class LoanOut(BaseModel):
    id: int
    employee_id: int
    kind: str
    principal: MoneyOut
    instalment: MoneyOut
    opening_recovered: MoneyOut
    start_month: date
    status: str
    notes: str | None
    recovered: MoneyOut
    balance: MoneyOut


# --- balances (used by payroll runs) ---------------------------------------------------------


def _approved_recovered(db: Session, loan_id: int) -> Decimal:
    """Sum of recoveries on this loan from runs that are no longer drafts (skipped lines
    recover nothing)."""
    return db.scalar(
        select(func.coalesce(func.sum(PayrollLineItem.amount), 0))
        .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
              & (PayrollLine.company_id == PayrollLineItem.company_id))
        .join(PayrollRun, (PayrollRun.id == PayrollLine.run_id)
              & (PayrollRun.company_id == PayrollLine.company_id))
        .where(PayrollLineItem.loan_id == loan_id, PayrollRun.status != "draft",
               PayrollLine.skipped.is_(False))
    )


def recovered(db: Session, loan: EmployeeLoan) -> Decimal:
    return loan.opening_recovered + _approved_recovered(db, loan.id)


def balance(db: Session, loan_id: int) -> Decimal:
    loan = db.get(EmployeeLoan, loan_id)
    if loan is None:
        raise DomainError(404, "loan_not_found")
    return loan.principal - recovered(db, loan)


def due_for(db: Session, employee_id: int, year: int, month: int) -> list[tuple[EmployeeLoan, Decimal]]:
    """Instalments to deduct this month: (loan, amount) for each active loan with a balance."""
    first = date(year, month, 1)
    loans = db.scalars(
        select(EmployeeLoan)
        .where(EmployeeLoan.employee_id == employee_id, EmployeeLoan.status == "active",
               EmployeeLoan.start_month <= first)
        .order_by(EmployeeLoan.start_month, EmployeeLoan.id)).all()
    out = []
    for loan in loans:
        bal = loan.principal - recovered(db, loan)
        if bal > 0:
            out.append((loan, min(loan.instalment, bal)))
    return out


def settle_after_approval(db: Session, run_id: int) -> None:
    """Mark loans cleared once an approved run has recovered them in full."""
    ids = db.scalars(
        select(PayrollLineItem.loan_id).distinct()
        .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
              & (PayrollLine.company_id == PayrollLineItem.company_id))
        .where(PayrollLine.run_id == run_id, PayrollLineItem.loan_id.is_not(None))).all()
    for loan_id in ids:
        loan = db.get(EmployeeLoan, loan_id, with_for_update=True)
        if loan.status == "active" and loan.principal - recovered(db, loan) <= 0:
            loan.status = "cleared"
    db.flush()


# --- routes ----------------------------------------------------------------------------------


def _out(db: Session, loan: EmployeeLoan) -> LoanOut:
    rec = recovered(db, loan)
    return LoanOut.model_validate({
        **{k: getattr(loan, k) for k in ('id', 'employee_id', 'kind', 'principal', 'instalment',
                                         'opening_recovered', 'start_month', 'status', 'notes')},
        'recovered': rec, 'balance': loan.principal - rec})


@router.get("/employees/{employee_id}/loans", response_model=list[LoanOut])
def list_loans(employee_id: int, ctx: PayView):
    service.get_employee(ctx.db, employee_id)
    rows = ctx.db.scalars(select(EmployeeLoan).where(EmployeeLoan.employee_id == employee_id)
                          .order_by(EmployeeLoan.start_month, EmployeeLoan.id)).all()
    return [_out(ctx.db, r) for r in rows]


@router.post("/employees/{employee_id}/loans", response_model=LoanOut, status_code=201)
def create_loan(employee_id: int, body: LoanIn, ctx: PayRun):
    db = ctx.db
    e = service.get_employee(db, employee_id, lock=True)
    if e.status == "exited":
        raise DomainError(409, "employee_exited")
    if body.start_month.day != 1:
        raise DomainError(422, "month_not_month_start")
    instalment = body.principal if body.kind == "advance" else body.instalment
    if instalment is None:
        raise DomainError(422, "instalment_required")
    if instalment > body.principal:
        raise DomainError(422, "instalment_exceeds_principal")
    if body.opening_recovered >= body.principal:
        raise DomainError(422, "opening_recovered_exceeds_principal")
    loan = EmployeeLoan(company_id=ctx.company_id, employee_id=e.id, kind=body.kind,
                        principal=body.principal, instalment=instalment,
                        opening_recovered=body.opening_recovered, start_month=body.start_month,
                        notes=body.notes, created_by=ctx.user.id)
    db.add(loan)
    db.flush()
    write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action="hr.loan.created",
                entity_type="employee_loan", entity_id=loan.id,
                data={"employee_id": e.id, "kind": loan.kind, "principal": f"{loan.principal:.2f}"})
    db.refresh(loan)
    return _out(db, loan)


@router.post("/loans/{loan_id}/write-off", response_model=LoanOut)
def write_off(loan_id: int, ctx: PayApprove):
    db = ctx.db
    loan = db.get(EmployeeLoan, loan_id, with_for_update=True)
    if loan is None:
        raise DomainError(404, "loan_not_found")
    if loan.status != "active":
        raise DomainError(409, "loan_not_active")
    left = loan.principal - recovered(db, loan)
    loan.status = "written_off"
    db.flush()
    write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="hr.loan.written_off", entity_type="employee_loan", entity_id=loan.id,
                data={"employee_id": loan.employee_id, "written_off": f"{left:.2f}"})
    return _out(db, loan)
