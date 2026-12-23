"""One month's statutory figures per employee, the base of every return and the P9.

Only approved and paid runs count (drafts are not final); the regular run and any
supplementary runs of the month add up into one row per employee. Skipped lines are ignored.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PayrollLine, PayrollLineItem, PayrollRun

ZERO = Decimal("0.00")  # stored amounts are cents already, so sums need no rounding
_FINAL = ("approved", "paid")
# line item code -> EmployeeMonth field
_CODE_FIELD = {"NSSF": "nssf", "SHIF": "shif", "LEVY": "levy",
               "NSSF_ER": "employer_nssf", "LEVY_ER": "employer_levy"}
_IDENTITY = ("number", "kra_pin", "id_number", "nssf_number", "sha_number")
_MONEY = ("basic", "base", "gross", "taxable", "paye", "nssf", "shif", "levy", "employer_nssf",
          "employer_levy", "pension", "personal_relief", "insurance_relief")


@dataclass(frozen=True)
class EmployeeMonth:
    employee_id: int
    number: str | None
    full_name: str
    kra_pin: str | None
    id_number: str | None
    nssf_number: str | None
    sha_number: str | None
    disability_exempt: bool
    secondary_employment: bool
    basic: Decimal
    base: Decimal  # statutory base: basic + taxable earnings
    gross: Decimal
    taxable: Decimal
    paye: Decimal
    nssf: Decimal
    shif: Decimal
    levy: Decimal
    employer_nssf: Decimal
    employer_levy: Decimal
    pension: Decimal  # deductions that reduce taxable pay
    personal_relief: Decimal
    insurance_relief: Decimal


@dataclass(frozen=True)
class MonthFigures:
    year: int
    month: int
    rows: tuple[EmployeeMonth, ...]  # ordered by employee number
    last_approved_at: datetime | None
    has_draft: bool
    rate_id: int | None  # statutory_rate_id of the month's regular run


def _item_figures(item: PayrollLineItem) -> dict[str, Decimal]:
    """What one line item adds to the month's figures."""
    if item.source == "basic":
        return {"basic": item.amount, "base": item.amount}
    if item.kind == "earning" and item.taxable:
        return {"base": item.amount}
    if item.kind in ("statutory", "employer") and item.code in _CODE_FIELD:
        return {_CODE_FIELD[item.code]: item.amount}
    if item.kind == "deduction" and item.reduces_taxable:
        return {"pension": item.amount}
    return {}


def month_figures(db: Session, year: int, month: int,
                  employee_id: int | None = None) -> MonthFigures | None:
    """The month's figures, or None when no run of the month is approved.

    `employee_id` limits the rows (lines and items loaded) to one employee; the run-level
    fields do not change."""
    runs = list(db.scalars(select(PayrollRun).where(
        PayrollRun.year == year, PayrollRun.month == month).order_by(PayrollRun.sequence)))
    final = [r for r in runs if r.status in _FINAL]
    if not final:
        return None
    ids = [r.id for r in final]
    stmt = select(PayrollLine).where(PayrollLine.run_id.in_(ids), PayrollLine.skipped.is_(False))
    if employee_id is not None:
        stmt = stmt.where(PayrollLine.employee_id == employee_id)
    lines = list(db.scalars(stmt))
    items_by_line: dict[int, list[PayrollLineItem]] = {}
    for item in db.scalars(select(PayrollLineItem).where(
            PayrollLineItem.line_id.in_([ln.id for ln in lines]))):
        items_by_line.setdefault(item.line_id, []).append(item)
    lines_by_run: dict[int, list[PayrollLine]] = {}
    for line in lines:
        lines_by_run.setdefault(line.run_id, []).append(line)

    acc: dict[int, dict] = {}
    for run in final:  # ascending sequence: the latest run's identity wins
        for line in lines_by_run.get(run.id, []):
            snap = line.snapshot or {}
            e = acc.setdefault(line.employee_id, {f: ZERO for f in _MONEY})
            e["full_name"] = snap.get("full_name") or e.get("full_name") or ""
            for f in _IDENTITY:
                e[f] = snap.get(f)
            e["disability_exempt"] = bool(snap.get("disability_exempt"))
            e["secondary_employment"] = bool(snap.get("secondary_employment"))
            e["gross"] += line.gross
            e["taxable"] += line.taxable
            e["paye"] += line.paye
            reliefs = snap.get("reliefs") or {}
            e["personal_relief"] += Decimal(reliefs.get("personal", "0"))
            e["insurance_relief"] += Decimal(reliefs.get("insurance", "0"))
            for item in items_by_line.get(line.id, []):
                for f, amount in _item_figures(item).items():
                    e[f] += amount

    rows = [EmployeeMonth(employee_id=eid, **d) for eid, d in acc.items()]
    rows.sort(key=lambda r: (r.number is None, r.number or "", r.employee_id))
    approved = [r.approved_at for r in final if r.approved_at is not None]
    regular = next((r for r in final if r.kind == "regular"), None)
    return MonthFigures(
        year=year, month=month, rows=tuple(rows),
        last_approved_at=max(approved) if approved else None,
        has_draft=any(r.status == "draft" for r in runs),
        rate_id=regular.statutory_rate_id if regular else None)
