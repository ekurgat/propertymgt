"""Financial statements, derived on read from what TenMS already holds (nothing is posted).

`profit_and_loss` is on an accrual basis: income is what was billed for the period, on the
Collections report's basis (rent counts in the month it is for, see `_income`), costs are the
expenses recorded plus the payroll of the period's pay months."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.billing.service import ZERO, money
from app.errors import DomainError
from app.expenses.schemas import CASH_ONLY, CATEGORIES
from app.models import (
    Employee,
    EmployeeLoan,
    Expense,
    Invoice,
    InvoiceLine,
    LatePenalty,
    LedgerEntry,
    Payment,
    PayrollLine,
    Tenancy,
    Unit,
)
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
STAFF_HIDDEN = "Staff costs are not shown for a single property without payroll access."


@dataclass
class Line:
    code: str
    label: str
    amount: Decimal


def check_period(first: date, last: date) -> None:
    """422 invalid_report_period when the period runs backwards or is longer than 366 days
    (its own code: billing's invalid_period means "not the 1st of a month")."""
    if first > last or (last - first).days + 1 > MAX_DAYS:
        raise DomainError(422, "invalid_report_period")


def _lines(labels, sums: dict[str, Decimal]) -> list[Line]:
    """`sums` in the order of `labels`, leaving out what is zero."""
    return [Line(code, label, sums[code]) for code, label in labels if sums.get(code)]


def _total(lines: list[Line]) -> Decimal:
    return sum((x.amount for x in lines), ZERO)


def _income(db: Session, first: date, last: date, property_id: int | None) -> list[Line]:
    """Income on the same basis as the Collections report's "billed" (`service.billed_by_month`),
    split by category:
    1. invoice lines of issued (open or closed) invoices whose `period` (the 1st of the month
       billed for) falls in first..last, deposit lines left out. A voided invoice is in no
       period at all (restated), so its `void` adjustments are never counted;
    2. late penalties not waived, by the entry_date of their charge entry. A waived penalty
       (also every penalty of a voided invoice) is restated away, so the waiver is not counted;
    3. any other `charge` / `adjustment` ledger row not tied to an invoice, by entry_date,
       except `deposit`, `deposit_applied` and `payment_reversal` (no code path posts one
       today apart from those exclusions; kept so a future manual charge is not lost).
    Ledger rows tied to an invoice are taken only through 1 and 2, so nothing counts twice."""
    codes = {c for c, _ in INCOME}
    sums: dict[str, Decimal] = dict.fromkeys(codes, ZERO)

    def add(category: str, amount: Decimal) -> None:
        sums[category if category in codes else "other"] += amount

    def scoped(stmt, tenancy_id):
        stmt = (stmt.join(Tenancy, Tenancy.id == tenancy_id)
                .join(Unit, Unit.id == Tenancy.unit_id))
        return stmt if property_id is None else stmt.where(Unit.property_id == property_id)

    lines = scoped(
        select(InvoiceLine.category, func.sum(InvoiceLine.amount))
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.status.in_(("open", "closed")), InvoiceLine.category != "deposit",
               Invoice.period >= first, Invoice.period <= last), Invoice.tenancy_id
    ).group_by(InvoiceLine.category)
    penalties = scoped(
        select(func.sum(LatePenalty.amount))
        .join(LedgerEntry, LedgerEntry.id == LatePenalty.ledger_entry_id)
        .where(LatePenalty.waived_at.is_(None), LedgerEntry.entry_date >= first,
               LedgerEntry.entry_date <= last), LatePenalty.tenancy_id)
    other = scoped(
        select(LedgerEntry.category, func.sum(LedgerEntry.amount))
        .where(LedgerEntry.invoice_id.is_(None),
               LedgerEntry.entry_type.in_(("charge", "adjustment")),
               LedgerEntry.category.not_in(NOT_INCOME),
               LedgerEntry.entry_date >= first, LedgerEntry.entry_date <= last),
        LedgerEntry.tenancy_id
    ).group_by(LedgerEntry.category)
    for category, amount in (*db.execute(lines), *db.execute(other)):
        add(category, money(amount))
    add("late_penalty", money(db.scalar(penalties) or ZERO))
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


def _staff_shown(property_id: int | None, can_see_payroll: bool) -> bool:
    """A property often has one or two staff, so its staff lines would show their pay: they
    need `payroll.view` there. Whole-company totals need only `reports.view`."""
    return property_id is None or can_see_payroll


def profit_and_loss(db: Session, first: date, last: date, property_id: int | None, *,
                    hr_enabled: bool, can_see_payroll: bool) -> dict:
    check_period(first, last)
    income = _income(db, first, last, property_id)
    expenses = _expenses(db, first, last, property_id)
    staff, warnings = [], []
    if hr_enabled and not _staff_shown(property_id, can_see_payroll):
        warnings = [STAFF_HIDDEN]
    elif hr_enabled:
        staff, paid_months = _staff(db, first, last, property_id)
        warnings = _staff_warnings(db, first, last, property_id, paid_months)
    income_total = _total(income)
    costs_total = _total(expenses) + _total(staff)
    net = income_total - costs_total
    return {"income": income, "income_total": income_total, "expenses": expenses,
            "staff": staff, "costs_total": costs_total, "net": net,
            "margin_pct": service.percent(net, income_total) if income_total > 0 else None, "warnings": warnings}


# ------------------------------------------------------------------ cashflow

METHODS = (("mpesa", "Received from tenants: M-Pesa"), ("bank", "Received from tenants: bank"),
           ("cash", "Received from tenants: cash"), ("other", "Received from tenants: other"))
UNALLOCATED = ("unallocated", "Received, not yet allocated")
IMPORTED_LOAN = "Opening balance (import)"
NO_OPENING = "Add an opening cash balance in Company settings to see opening and closing cash."
COMPANY_ONLY = "Opening and closing cash are shown for the whole company only."


def _bounds(first: date, last: date):
    """The Nairobi days first..last as a half-open [start, end) range of timestamps."""
    return service._local(first), service._local(last + timedelta(days=1))


def _received(db: Session, first: date, last: date, property_id: int | None) -> list[Line]:
    start, end = _bounds(first, last)
    codes = {c for c, _ in METHODS}
    sums: dict[str, Decimal] = dict.fromkeys((*codes, UNALLOCATED[0]), ZERO)
    stmt = (select(Payment.status, Payment.method, func.sum(Payment.amount))
            .where(Payment.status.in_(("matched", "unmatched")), Payment.paid_at >= start,
                   Payment.paid_at < end).group_by(Payment.status, Payment.method))
    if property_id is not None:  # unmatched money belongs to no property
        stmt = stmt.where(Payment.status == "matched",
                          Payment.tenancy_id.in_(service._in_property(property_id)))
    for status, method, amount in db.execute(stmt):
        key = UNALLOCATED[0] if status == "unmatched" else (method if method in codes else "other")
        sums[key] += money(amount)
    return _lines((*METHODS, UNALLOCATED), sums)


def _expenses_paid(db: Session, first: date, last: date, property_id: int | None) -> list[Line]:
    stmt = (select(Expense.category, func.sum(Expense.amount))
            .where(Expense.voided_at.is_(None), Expense.status == "paid",
                   Expense.paid_on >= first, Expense.paid_on <= last)
            .group_by(Expense.category))
    if property_id is not None:
        stmt = stmt.where(Expense.property_id == property_id)
    sums = {f"exp_{c}": money(a) for c, a in db.execute(stmt)}
    return _lines([(f"exp_{c}", label) for c, label in CATEGORIES], sums)


def _net_pay(db: Session, first: date, last: date, property_id: int | None) -> Decimal:
    start, end = _bounds(first, last)
    rows = db.execute(select(PayrollLine.net, PayrollLine.snapshot).where(
        PayrollLine.paid_at.is_not(None), PayrollLine.skipped.is_(False),
        PayrollLine.paid_at >= start, PayrollLine.paid_at < end))
    return money(sum((net for net, snap in rows
                      if property_id is None or (snap or {}).get("property_id") == property_id),
                     ZERO))


def _loans_given(db: Session, first: date, last: date, property_id: int | None) -> Decimal:
    """Principal by the Nairobi date the loan was recorded, leaving out loans that existed
    before TenMS (imported, or already partly recovered when entered)."""
    start, end = _bounds(first, last)
    stmt = select(func.sum(EmployeeLoan.principal)).where(
        EmployeeLoan.created_at >= start, EmployeeLoan.created_at < end,
        EmployeeLoan.opening_recovered <= 0,
        func.coalesce(EmployeeLoan.notes, "") != IMPORTED_LOAN)
    if property_id is not None:
        stmt = stmt.join(Employee, and_(Employee.id == EmployeeLoan.employee_id,
                                        Employee.company_id == EmployeeLoan.company_id)
                         ).where(Employee.property_id == property_id)
    return money(db.scalar(stmt) or ZERO)


def _refunds(db: Session, first: date, last: date, property_id: int | None) -> Decimal:
    stmt = (select(func.sum(LedgerEntry.amount))
            .join(Tenancy, Tenancy.id == LedgerEntry.tenancy_id)
            .join(Unit, Unit.id == Tenancy.unit_id)
            .where(LedgerEntry.entry_type == "refund", LedgerEntry.entry_date >= first,
                   LedgerEntry.entry_date <= last))
    if property_id is not None:
        stmt = stmt.where(Unit.property_id == property_id)
    return money(db.scalar(stmt) or ZERO)  # stored positive: it pays a tenant credit out


def _movement(db: Session, first: date, last: date, property_id: int | None,
              staff: bool = True) -> tuple[list[Line], list[Line]]:
    """Cash that moved. Net pay and staff loans are counted from the rows that exist, whatever
    the HR switch says today: cash that left is cash that left. `staff` False leaves those two
    lines out (see `_staff_shown`)."""
    money_in = _received(db, first, last, property_id)
    money_out = _expenses_paid(db, first, last, property_id)
    if staff:
        money_out += _lines(
            (("net_pay", "Net pay to staff"), ("staff_loans", "Staff loans and advances given")),
            {"net_pay": _net_pay(db, first, last, property_id),
             "staff_loans": _loans_given(db, first, last, property_id)})
    money_out += _lines((("refunds", "Refunds to tenants"),),
                        {"refunds": _refunds(db, first, last, property_id)})
    return money_in, money_out


def cashflow(db: Session, first: date, last: date, property_id: int | None, *,
             opening: tuple[Decimal, date] | None, can_see_payroll: bool) -> dict:
    """Cash basis: what moved, when it moved. `opening` is the company's recorded balance and
    its date: the cash at the start of that day, before that day's receipts and payments; the
    whole-company statement uses it, a property statement does not.
    `deposits_held` is today's figure (the deposits report has no as-at date)."""
    check_period(first, last)
    staff = _staff_shown(property_id, can_see_payroll)
    money_in, money_out = _movement(db, first, last, property_id, staff)
    in_total, out_total = _total(money_in), _total(money_out)
    net = in_total - out_total
    notes: list[str] = []
    opening_cash = closing = None
    if property_id is not None:
        notes.append(COMPANY_ONLY)
    if not staff:
        notes.append(STAFF_HIDDEN)
    if opening is not None and opening[1] <= first and property_id is None:
        balance, since = opening
        opening_cash = money(balance)
        if since < first:  # movements from the balance date up to the day before the period
            before_in, before_out = _movement(db, since, first - timedelta(days=1), None)
            opening_cash += _total(before_in) - _total(before_out)
        closing = opening_cash + net
    elif opening is None:
        notes.append(NO_OPENING)
    elif property_id is None:  # recorded, but dated after the period began
        notes.append(f"Opening cash balance starts on {opening[1].day} {opening[1]:%b %Y}; "
                     "this period begins before it.")
    held = sum((r["deposit_held"] for r in service.deposits(db)
                if property_id is None or r["property_id"] == property_id), ZERO)
    return {"money_in": money_in, "in_total": in_total, "money_out": money_out,
            "out_total": out_total, "net_movement": net, "opening": opening_cash,
            "closing": closing, "deposits_held": money(held), "notes": notes}
