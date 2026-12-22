"""Financial statements, derived on read from what TenMS already holds (nothing is posted).

`profit_and_loss` is on an accrual basis: income is what the tenant ledger billed, costs are
the expenses recorded plus the payroll of the period's pay months."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.billing.service import ZERO, money
from app.errors import DomainError
from app.expenses.schemas import CASH_ONLY, CATEGORIES
from app.models import Expense, InvoiceLine, LedgerEntry, Tenancy, Unit
from app.payroll.reports import by_property
from app.reports import service

MAX_DAYS = 366

INCOME = (("rent", "Rent"), ("water", "Water"), ("power", "Power"), ("internet", "Internet"),
          ("service_charge", "Service charge"), ("garbage", "Garbage"),
          ("late_penalty", "Late penalties"), ("damages", "Damages and move-out charges"),
          ("other", "Other income"))
# ledger categories that are not income: deposits move cash the tenant gets back, applying a
# deposit settles a charge already counted, and a reversed payment is not a charge at all
NOT_INCOME = ("deposit", "deposit_applied", "payment_reversal")
STAFF = (("salaries", "Salaries and wages"),
         ("employer_statutory", "Employer statutory contributions"))


@dataclass
class Line:
    code: str
    label: str
    amount: Decimal


def check_period(first: date, last: date) -> None:
    """422 invalid_period when the period runs backwards or is longer than 366 days."""
    if first > last or (last - first).days + 1 > MAX_DAYS:
        raise DomainError(422, "invalid_period")


def _lines(labels, sums: dict[str, Decimal]) -> list[Line]:
    """`sums` in the order of `labels`, leaving out what is zero."""
    return [Line(code, label, sums[code]) for code, label in labels if sums.get(code)]


def _total(lines: list[Line]) -> Decimal:
    return sum((x.amount for x in lines), ZERO)


def _income(db: Session, first: date, last: date, property_id: int | None) -> list[Line]:
    codes = {c for c, _ in INCOME}
    sums: dict[str, Decimal] = dict.fromkeys(codes, ZERO)

    def add(category: str, amount: Decimal) -> None:
        sums[category if category in codes else "other"] += amount

    def scoped(stmt):
        stmt = (stmt.join(Tenancy, Tenancy.id == LedgerEntry.tenancy_id)
                .join(Unit, Unit.id == Tenancy.unit_id))
        return stmt if property_id is None else stmt.where(Unit.property_id == property_id)

    in_period = (LedgerEntry.entry_type.in_(("charge", "adjustment")),
                 LedgerEntry.entry_date >= first, LedgerEntry.entry_date <= last)
    stmt = scoped(select(LedgerEntry.category, func.sum(LedgerEntry.amount)).where(
        *in_period, LedgerEntry.category.not_in((*NOT_INCOME, "void"))
    ).group_by(LedgerEntry.category))
    for category, amount in db.execute(stmt):
        add(category, money(amount))

    # An invoice voided in the period gives back what its lines billed, under their own
    # categories, in the month of the void (earlier months are never restated).
    voids = scoped(select(LedgerEntry.invoice_id.label("invoice_id"),
                          LedgerEntry.entry_date.label("entry_date")).where(
        *in_period, LedgerEntry.category == "void", LedgerEntry.invoice_id.is_not(None)
    ).distinct()).subquery()  # one void entry per line: count each invoice once
    stmt = (select(InvoiceLine.category, func.sum(InvoiceLine.amount))
            .join(voids, voids.c.invoice_id == InvoiceLine.invoice_id)
            .where(InvoiceLine.category != "deposit").group_by(InvoiceLine.category))
    for category, amount in db.execute(stmt):
        add(category, -money(amount))
    return _lines(INCOME, sums)


def _expenses(db: Session, first: date, last: date, property_id: int | None) -> list[Line]:
    stmt = (select(Expense.category, func.sum(Expense.amount))
            .where(Expense.voided_at.is_(None), Expense.expense_date >= first,
                   Expense.expense_date <= last, Expense.category.not_in(CASH_ONLY))
            .group_by(Expense.category))
    if property_id is not None:
        stmt = stmt.where(Expense.property_id == property_id)
    sums = {c: money(a) for c, a in db.execute(stmt)}
    return _lines(CATEGORIES, sums)


def _staff(db: Session, first: date, last: date,
           property_id: int | None) -> tuple[list[Line], list[date]]:
    """Gross and employer contributions of the pay months whose 1st falls in the period, and
    the months that had any payroll (for the double-counting warning)."""
    gross = employer = ZERO
    paid_months: list[date] = []
    for m in service.months(first, last):
        if m < first:
            continue
        rows = by_property(db, m.year, m.month)
        rows = [r for r in rows if property_id is None or r.property_id == property_id]
        if rows:
            paid_months.append(m)
        for r in rows:
            gross += r.gross
            employer += r.employer_nssf + r.employer_levy
    sums = {"salaries": money(gross), "employer_statutory": money(employer)}
    return _lines(STAFF, sums), paid_months


def _staff_warnings(db: Session, first: date, last: date, property_id: int | None,
                    paid_months: list[date]) -> list[str]:
    stmt = select(func.date_trunc("month", Expense.expense_date)).where(
        Expense.voided_at.is_(None), Expense.category == "staff_costs",
        Expense.expense_date >= first, Expense.expense_date <= last).distinct()
    if property_id is not None:
        stmt = stmt.where(Expense.property_id == property_id)
    typed = {m.date() if hasattr(m, "date") else m for (m,) in db.execute(stmt)}
    return [f"Staff costs were also typed as expenses in {m:%B %Y}"
            for m in paid_months if m in typed]


def profit_and_loss(db: Session, first: date, last: date, property_id: int | None, *,
                    hr_enabled: bool) -> dict:
    check_period(first, last)
    income = _income(db, first, last, property_id)
    expenses = _expenses(db, first, last, property_id)
    staff, warnings = [], []
    if hr_enabled:
        staff, paid_months = _staff(db, first, last, property_id)
        warnings = _staff_warnings(db, first, last, property_id, paid_months)
    income_total = _total(income)
    costs_total = _total(expenses) + _total(staff)
    net = income_total - costs_total
    return {"income": income, "income_total": income_total, "expenses": expenses,
            "staff": staff, "costs_total": costs_total, "net": net,
            "margin_pct": service.percent(net, income_total) if income_total > 0 else None, "warnings": warnings}
