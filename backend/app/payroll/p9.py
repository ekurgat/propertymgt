"""P9 tax deduction cards: one per employee and tax year, from approved and paid runs.

Each month's figures come from `month_figures` (so the card agrees with the returns); the
card adds what the P9 shows on top of them: chargeable pay (after the disability exemption),
the tax charged before reliefs, and the pension limit of the month's rates. Opening figures
entered for the year (a mid-year start on TenMS) form the "Brought forward" row.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import AppSession, set_context
from app.errors import DomainError
from app.models import Employee, EmployeeOpeningYtd
from app.payroll.calc import _r, band_tax
from app.payroll.returns.figures import EmployeeMonth, month_figures
from app.payroll.rules import Rules, rules_by_id, rules_for

ZERO = Decimal("0.00")
BROUGHT_FORWARD = "Brought forward"
_MONEY = ("basic", "other_taxable", "gross", "pension", "pension_limit", "levy", "shif", "nssf", "deductions",
          "chargeable", "tax_charged", "personal_relief", "insurance_relief", "paye")


@dataclass(frozen=True)
class P9Row:
    label: str  # "Brought forward", "January" ... "December", "Total"
    basic: Decimal | None
    other_taxable: Decimal | None  # taxable earnings other than basic
    gross: Decimal | None  # basic + taxable earnings (the statutory base)
    pension: Decimal | None
    pension_limit: Decimal | None
    levy: Decimal | None
    shif: Decimal | None
    nssf: Decimal | None
    deductions: Decimal | None  # pension allowed (min of actual and limit) + levy + shif + nssf
    chargeable: Decimal | None
    tax_charged: Decimal | None
    personal_relief: Decimal | None
    insurance_relief: Decimal | None
    paye: Decimal | None


@dataclass(frozen=True)
class P9:
    employee_id: int
    number: str | None
    name: str
    kra_pin: str | None
    year: int
    rows: tuple[P9Row, ...]
    totals: P9Row


@dataclass(frozen=True)
class _Year:
    """What the year holds, per employee."""

    months: dict[int, dict[int, EmployeeMonth]]  # employee -> month -> figures
    rules: dict[int, Rules]  # month -> the rates its regular run used
    opening: dict[int, EmployeeOpeningYtd]


def _load(db: Session, year: int, employee_id: int | None = None) -> _Year:
    months: dict[int, dict[int, EmployeeMonth]] = {}
    rules: dict[int, Rules] = {}
    by_id: dict[int, Rules] = {}
    for month in range(1, 13):
        fig = month_figures(db, year, month, employee_id)
        if fig is None:
            continue
        if fig.rate_id is None:  # old data: the rates in force that month
            rules[month] = rules_for(db, year, month)
        else:
            if fig.rate_id not in by_id:
                by_id[fig.rate_id] = rules_by_id(db, fig.rate_id)
            rules[month] = by_id[fig.rate_id]
        for row in fig.rows:
            months.setdefault(row.employee_id, {})[month] = row
    stmt = select(EmployeeOpeningYtd).where(EmployeeOpeningYtd.tax_year == year)
    if employee_id is not None:
        stmt = stmt.where(EmployeeOpeningYtd.employee_id == employee_id)
    opening = {o.employee_id: o for o in db.scalars(stmt)}
    return _Year(months, rules, opening)


def _month_row(label: str, e: EmployeeMonth | None, rules: Rules | None) -> P9Row:
    if e is None or rules is None:
        return P9Row(label, *([ZERO] * len(_MONEY)))
    chargeable = e.taxable
    if e.disability_exempt:
        chargeable = max(chargeable - rules.disability_exemption, ZERO)
    chargeable = max(chargeable, ZERO)
    tax = _r(chargeable * rules.bands[-1].rate) if e.secondary_employment \
        else _r(band_tax(chargeable, rules))
    allowed = min(e.pension, rules.pension_cap)
    if rules.nssf_deductible:
        allowed += e.nssf
    if rules.shif_deductible:
        allowed += e.shif
    if rules.levy_deductible:
        allowed += e.levy
    return P9Row(
        label, basic=e.basic, other_taxable=e.base - e.basic, gross=e.base, pension=e.pension,
        pension_limit=rules.pension_cap, levy=e.levy, shif=e.shif, nssf=e.nssf,
        deductions=allowed,
        chargeable=chargeable, tax_charged=tax, personal_relief=e.personal_relief,
        insurance_relief=e.insurance_relief, paye=e.paye)


def _brought_forward(o: EmployeeOpeningYtd) -> P9Row:
    return P9Row(
        BROUGHT_FORWARD, basic=None, other_taxable=None, gross=o.gross, pension=o.pension, pension_limit=None,
        levy=o.levy, shif=o.shif, nssf=o.nssf, deductions=None, chargeable=o.taxable,
        tax_charged=None, personal_relief=None, insurance_relief=o.insurance_relief, paye=o.paye)


def _totals(rows: list[P9Row]) -> P9Row:
    """Column sums of what is not None; the pension limit has no total (a sum of limits means nothing)."""
    return P9Row("Total", pension_limit=None, **{
        f: sum((v for r in rows if (v := getattr(r, f)) is not None), ZERO)
        for f in _MONEY if f != "pension_limit"})


def _card(y: _Year, employee_id: int, year: int, emp: Employee | None) -> P9:
    months = y.months.get(employee_id, {})
    rows = [_month_row(date(year, m, 1).strftime("%B"), months.get(m), y.rules.get(m))
            for m in range(1, 13)]
    if employee_id in y.opening:
        rows.insert(0, _brought_forward(y.opening[employee_id]))
    if months:  # identity as of the latest month with pay
        latest = months[max(months)]
        number, name, pin = latest.number, latest.full_name, latest.kra_pin
        if not pin and emp is not None:
            pin = emp.kra_pin
    else:
        number, name, pin = emp.number, emp.full_name, emp.kra_pin
    return P9(employee_id, number, name, pin, year, tuple(rows), _totals(rows))


def all_p9(db: Session, year: int) -> list[P9]:
    """Every employee's card for the year, by employee number."""
    y = _load(db, year)
    ids = set(y.months) | set(y.opening)
    # the Employee record: identity of opening-only cards, PIN fallback for the rest
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.id.in_(ids)))} \
        if ids else {}
    cards = [_card(y, i, year, emps.get(i)) for i in ids]
    cards.sort(key=lambda c: (c.number is None, c.number or "", c.employee_id))
    return cards


def p9_list(db: Session, year: int) -> list[dict]:
    return [{"employee_id": c.employee_id, "number": c.number, "name": c.name,
             "gross": c.totals.gross, "chargeable": c.totals.chargeable, "paye": c.totals.paye}
            for c in all_p9(db, year)]


def p9_for(db: Session, employee_id: int, year: int) -> P9:
    """The employee's card; 404 `no_p9` when no approved pay and no opening row fall in the year."""
    y = _load(db, year, employee_id)
    if employee_id not in y.months and employee_id not in y.opening:
        raise DomainError(404, "no_p9")
    return _card(y, employee_id, year, db.get(Employee, employee_id))


def p9_filename(card: P9) -> str:
    from app.reports.pdf import safe_name

    return f"P9-{card.year}-{safe_name(card.number or 'employee')}.pdf"


def p9_attachment(db: Session, employee_id: int, year: int,
                  company_id: int | None) -> tuple[str, bytes] | None:
    """(filename, PDF) for a P9 email; None unless the employee is `company_id`'s and has a P9.

    The email job has no company context, so the card is built in a session scoped to the
    company (row-level security keeps every figure to its own runs)."""
    from app.payroll import p9_pdf

    if company_id is None:
        return None
    emp = db.get(Employee, employee_id)
    if emp is None or emp.company_id != company_id:
        return None
    with AppSession() as scoped:
        set_context(scoped, company_id=company_id, user_id=None)
        try:
            card = p9_for(scoped, employee_id, year)
        except DomainError:
            return None
        return p9_filename(card), p9_pdf.render_p9_pdf([card], p9_pdf.company_header(scoped, company_id))
