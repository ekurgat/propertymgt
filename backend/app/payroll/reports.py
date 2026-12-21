"""Payroll reports: monthly summary, by property, open loan balances. Only approved and paid
runs count (drafts are not final); regular and supplementary runs of a month add up."""

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.hr.loans import recovered
from app.models import Employee, EmployeeLoan, PayrollLine, PayrollLineItem, PayrollRun
from app.reports import pdf
from app.tenants.schemas import MoneyOut

ZERO = Decimal("0.00")
HEAD_OFFICE = "Head office"
FIGURES = ("gross", "nssf", "shif", "levy", "paye", "other_deductions", "net", "employer_nssf",
           "employer_levy")
# line item code -> figure (deductions are summed under DEDUCTION by kind)
_CODE_FIGURE = {"NSSF": "nssf", "SHIF": "shif", "LEVY": "levy",
                "NSSF_ER": "employer_nssf", "LEVY_ER": "employer_levy"}


class SummaryRow(BaseModel):
    month: int
    headcount: int
    gross: MoneyOut
    nssf: MoneyOut
    shif: MoneyOut
    levy: MoneyOut
    paye: MoneyOut
    other_deductions: MoneyOut
    net: MoneyOut
    employer_nssf: MoneyOut
    employer_levy: MoneyOut


class PropertyRow(BaseModel):
    property_id: int | None
    property: str
    headcount: int
    gross: MoneyOut
    nssf: MoneyOut
    shif: MoneyOut
    levy: MoneyOut
    paye: MoneyOut
    other_deductions: MoneyOut
    net: MoneyOut
    employer_nssf: MoneyOut
    employer_levy: MoneyOut


class LoanRow(BaseModel):
    loan_id: int
    employee_id: int
    employee_number: str
    employee_name: str
    kind: str
    start_month: str
    principal: MoneyOut
    instalment: MoneyOut
    recovered: MoneyOut
    balance: MoneyOut


def _final_runs(year: int, month: int | None = None):
    q = select(PayrollRun.id).where(PayrollRun.year == year,
                                    PayrollRun.status.in_(("approved", "paid")))
    return q.where(PayrollRun.month == month) if month is not None else q


def summary(db: Session, year: int) -> list[SummaryRow]:
    runs = db.scalars(select(PayrollRun).where(
        PayrollRun.year == year, PayrollRun.status.in_(("approved", "paid")))
        .order_by(PayrollRun.month, PayrollRun.sequence)).all()
    heads = dict(db.execute(
        select(PayrollRun.month, func.count(func.distinct(PayrollLine.employee_id)))
        .join(PayrollLine, (PayrollLine.run_id == PayrollRun.id)
              & (PayrollLine.company_id == PayrollRun.company_id))
        .where(PayrollRun.id.in_(_final_runs(year)), PayrollLine.skipped.is_(False))
        .group_by(PayrollRun.month)).all())
    by_month: dict[int, dict[str, Decimal]] = {}
    for run in runs:
        acc = by_month.setdefault(run.month, {f: ZERO for f in FIGURES})
        for f in FIGURES:
            acc[f] += Decimal((run.totals or {}).get(f, "0"))
    return [SummaryRow(month=m, headcount=heads.get(m, 0), **acc)
            for m, acc in sorted(by_month.items())]


def by_property(db: Session, year: int, month: int) -> list[PropertyRow]:
    lines = db.scalars(select(PayrollLine).where(
        PayrollLine.run_id.in_(_final_runs(year, month)), PayrollLine.skipped.is_(False))).all()
    items: dict[int, dict[str, Decimal]] = {}
    for line_id, kind, code, amount in db.execute(
            select(PayrollLineItem.line_id, PayrollLineItem.kind, PayrollLineItem.code,
                   PayrollLineItem.amount)
            .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
                  & (PayrollLine.company_id == PayrollLineItem.company_id))
            .where(PayrollLine.run_id.in_(_final_runs(year, month)),
                   PayrollLine.skipped.is_(False))):
        fig = "other_deductions" if kind == "deduction" else _CODE_FIGURE.get(code)
        if fig is not None:
            d = items.setdefault(line_id, {})
            d[fig] = d.get(fig, ZERO) + amount
    groups: dict[tuple[int | None, str], dict] = {}
    for line in lines:
        snap = line.snapshot or {}
        pid, name = snap.get("property_id"), snap.get("property")
        key = (pid, name) if pid is not None and name else (None, HEAD_OFFICE)
        g = groups.setdefault(key, {"emps": set(), **{f: ZERO for f in FIGURES}})
        g["emps"].add(line.employee_id)
        g["gross"] += line.gross
        g["net"] += line.net
        g["paye"] += line.paye
        for f in ("nssf", "shif", "levy", "other_deductions", "employer_nssf", "employer_levy"):
            g[f] += items.get(line.id, {}).get(f, ZERO)
    out = []
    for (pid, name), g in sorted(groups.items(), key=lambda kv: (kv[0][1] == HEAD_OFFICE,
                                                                kv[0][1].casefold())):
        out.append(PropertyRow(property_id=pid, property=name, headcount=len(g["emps"]),
                               **{f: g[f] for f in FIGURES}))
    return out


def open_loans(db: Session) -> list[LoanRow]:
    rows = db.execute(
        select(EmployeeLoan, Employee).join(
            Employee, (Employee.id == EmployeeLoan.employee_id)
            & (Employee.company_id == EmployeeLoan.company_id))
        .where(EmployeeLoan.status == "active")
        .order_by(Employee.number, EmployeeLoan.start_month, EmployeeLoan.id)).all()
    out = []
    for loan, emp in rows:
        rec = recovered(db, loan)
        if loan.principal - rec <= 0:
            continue
        out.append(LoanRow(loan_id=loan.id, employee_id=emp.id, employee_number=emp.number,
                           employee_name=emp.full_name, kind=loan.kind,
                           start_month=loan.start_month.isoformat(), principal=loan.principal,
                           instalment=loan.instalment, recovered=rec,
                           balance=loan.principal - rec))
    return out


# ---------------------------------------------------------------- PDF

_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")
_MONEY_COLS = [pdf.Col("gross", "Gross", "money"), pdf.Col("nssf", "NSSF", "money"),
               pdf.Col("shif", "SHIF", "money"), pdf.Col("levy", "Housing levy", "money"),
               pdf.Col("paye", "PAYE", "money"),
               pdf.Col("other_deductions", "Other deductions", "money"),
               pdf.Col("net", "Net pay", "money"),
               pdf.Col("employer_nssf", "Employer NSSF", "money"),
               pdf.Col("employer_levy", "Employer levy", "money")]


def _totals(rows) -> dict:
    return pdf.sum_fields(rows, FIGURES)


def summary_report(company: str, year: int, rows: list[SummaryRow]) -> pdf.Report:
    shown = [{**r.model_dump(), "month_name": _MONTHS[r.month - 1]} for r in rows]
    cols = [pdf.Col("month_name", "Month", width=1.4), pdf.Col("headcount", "Staff", "int", 0.7),
            *_MONEY_COLS]
    return pdf.Report(company, "Payroll summary", [f"Year {year}; approved and paid runs"],
                      [pdf.table_from(shown, cols, totals=_totals(rows))])


def by_property_report(company: str, year: int, month: int, rows: list[PropertyRow]) -> pdf.Report:
    cols = [pdf.Col("property", "Property", width=2), pdf.Col("headcount", "Staff", "int", 0.7),
            *_MONEY_COLS]
    totals = {**_totals(rows), "headcount": sum(r.headcount for r in rows)}
    return pdf.Report(company, "Payroll by property",
                      [f"{_MONTHS[month - 1]} {year}; approved and paid runs"],
                      [pdf.table_from(rows, cols, totals=totals)])


def loans_report(company: str, rows: list[LoanRow]) -> pdf.Report:
    cols = [pdf.Col("employee_number", "No."), pdf.Col("employee_name", "Employee", width=2),
            pdf.Col("kind", "Kind", "label", 0.8), pdf.Col("start_month", "Since"),
            pdf.Col("principal", "Principal", "money"),
            pdf.Col("instalment", "Instalment", "money"),
            pdf.Col("recovered", "Recovered", "money"), pdf.Col("balance", "Balance", "money")]
    return pdf.Report(company, "Staff loans and advances", [pdf.as_at_label()],
                      [pdf.table_from(rows, cols, totals=pdf.sum_fields(rows, ("principal", "recovered", "balance")))])
