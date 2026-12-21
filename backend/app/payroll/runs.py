"""Payroll runs: build lines from employees, compute statutory pay, approve, reopen.

A run's lines are recomputed whenever their items change, and only while the run is a draft.
Every mutating call locks the run row first (`lock_draft`) so an edit and an approval of the
same run cannot interleave. Approved runs are never recomputed: they keep the statutory rate
row they were approved against and the figures stored on their lines.
"""

import calendar
import re
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.errors import DomainError
from app.hr import loans as hr_loans
from app.hr.service import current_pay, get_employee, items_for, mpesa_destination
from app.models import (
    Employee,
    EmployeeLoan,
    PayGrade,
    PayrollLine,
    PayrollLineItem,
    PayrollRun,
    Property,
)
from app.payroll.calc import Item, PayInput, PayResult, Prior, compute, gross_up, prorate
from app.payroll.rules import Rules, lock_rate, rules_by_id, rules_for

_MPESA_NUMBER = re.compile(r"^254[17]\d{8}$")
CENT = Decimal("0.01")
ZERO = Decimal(0)
INPUT_KINDS = ("earning", "deduction", "relief")
# (code, PayResult field, display name)
STATUTORY = (("NSSF", "nssf", "NSSF"), ("SHIF", "shif", "SHIF"),
             ("LEVY", "levy", "Housing Levy"), ("PAYE", "paye", "PAYE"))
EMPLOYER = (("NSSF_ER", "employer_nssf", "NSSF (employer)"),
            ("LEVY_ER", "employer_levy", "Housing Levy (employer)"))
LOAN_NAMES = {"loan": "Loan repayment", "advance": "Salary advance"}
_KIND_ORDER = {"earning": 0, "deduction": 1, "relief": 2, "statutory": 3, "employer": 4}
_SOURCE_ORDER = {"basic": 0, "recurring": 1, "loan": 2, "advance": 2, "manual": 3, "rounding": 4,
                 "statutory": 5}
WHOLE = Decimal(1)


def q(v) -> Decimal:
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


def net_rounding(net: Decimal) -> Decimal:
    """The one rounding rule for pay: every employee's net pay is paid in whole shillings,
    rounded half-up. Returns the adjustment (|x| <= 0.50) that the line's "Rounding" item
    carries: a non-taxable earning when positive, a deduction (not reducing taxable pay) when
    negative, so no statutory figure moves."""
    return q(net).quantize(WHOLE, rounding=ROUND_HALF_UP) - q(net)


def money(v) -> str:
    return f"{q(v):.2f}"


def destination_missing(snap: dict | None) -> bool:
    """True when a line's snapshot cannot be paid: M-Pesa without a valid number, or bank
    without a bank name and account number."""
    snap = snap or {}
    if snap.get("pay_method") == "mpesa":
        number = snap.get("mpesa_destination") or snap.get("mpesa_number") or snap.get("phone")
        return not _MPESA_NUMBER.match(str(number or ""))
    if snap.get("pay_method") == "bank":
        return not (snap.get("bank_name") and snap.get("bank_account_number"))
    return False


def missing_destinations(lines) -> list[dict]:
    return [{"line_id": l.id, "number": (l.snapshot or {}).get("number"),
             "name": (l.snapshot or {}).get("full_name")}
            for l in lines if l.net > 0 and not l.skipped and destination_missing(l.snapshot)]


def _audit(ctx, action: str, entity: str, entity_id: int, data: dict | None = None) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type=entity, entity_id=entity_id, data=data)


def _bounds(year: int, month: int) -> tuple[date, date, int]:
    days = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, days), days


def _days_worked(e: Employee, first: date, last: date) -> int:
    start, end = max(e.start_date, first), min(e.end_date or last, last)
    return max((end - start).days + 1, 0)


# --- loading and locking -----------------------------------------------------------------


def get_run(db: Session, run_id: int) -> PayrollRun:
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise DomainError(404, "run_not_found")
    return run


def lock_run(db: Session, run_id: int) -> PayrollRun:
    run = db.get(PayrollRun, run_id, with_for_update=True, populate_existing=True)
    if run is None:
        raise DomainError(404, "run_not_found")
    return run


def lock_draft(db: Session, run_id: int) -> PayrollRun:
    run = lock_run(db, run_id)
    if run.status != "draft":
        raise DomainError(409, "run_locked")
    return run


def _line_in_draft(db: Session, line_id: int) -> tuple[PayrollRun, PayrollLine]:
    line = db.get(PayrollLine, line_id)
    if line is None:
        raise DomainError(404, "line_not_found")
    run = lock_draft(db, line.run_id)
    db.refresh(line)
    return run, line


def _items(db: Session, line_id: int) -> list[PayrollLineItem]:
    return list(db.scalars(select(PayrollLineItem).where(PayrollLineItem.line_id == line_id)
                           .order_by(PayrollLineItem.id)))


def _rules(db: Session, run: PayrollRun) -> Rules:
    return rules_by_id(db, run.statutory_rate_id)


# --- calculation -------------------------------------------------------------------------


def _calc_item(li: PayrollLineItem) -> Item:
    return Item(kind=li.kind, code=li.code, name=li.name, amount=li.amount, taxable=li.taxable,
                reduces_taxable=li.reduces_taxable,
                relief_type="insurance" if li.kind == "relief" else None,
                source=li.source, loan_id=li.loan_id, recurring_item_id=li.recurring_item_id)


def prior_for(db: Session, run: PayrollRun, employee_id: int) -> Prior | None:
    """What the month's earlier (lower-sequence) approved runs already paid and deducted for
    this employee."""
    if run.kind == "regular":
        return None
    rows = db.scalars(
        select(PayrollLineItem)
        .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
              & (PayrollLine.company_id == PayrollLineItem.company_id))
        .join(PayrollRun, (PayrollRun.id == PayrollLine.run_id)
              & (PayrollRun.company_id == PayrollLine.company_id))
        .where(PayrollRun.year == run.year, PayrollRun.month == run.month,
               PayrollRun.sequence < run.sequence, PayrollRun.status != "draft",
               PayrollLine.employee_id == employee_id, PayrollLine.skipped.is_(False))
        .order_by(PayrollLineItem.id)).all()
    if not rows:
        return None
    stat = defaultdict(lambda: ZERO)
    for r in rows:
        if r.kind == "statutory":
            stat[r.code] += r.amount
    return Prior(
        items=tuple(_calc_item(r) for r in rows
                    if r.kind in INPUT_KINDS and r.source not in ("basic", "rounding")),
        basic=sum((r.amount for r in rows if r.source == "basic"), ZERO),
        paye=stat["PAYE"], nssf=stat["NSSF"], shif=stat["SHIF"], levy=stat["LEVY"])


def _compute(db: Session, run: PayrollRun, line: PayrollLine, items: list[PayrollLineItem],
             rules: Rules) -> PayResult:
    snap = line.snapshot or {}
    basic = sum((i.amount for i in items if i.source == "basic"), ZERO)
    inputs = tuple(_calc_item(i) for i in items if i.kind in INPUT_KINDS and i.source != "basic")
    return compute(PayInput(basic, inputs, bool(snap.get("disability_exempt")),
                            bool(snap.get("secondary_employment")),
                            prior_for(db, run, line.employee_id)), rules)


def _figures(res: PayResult) -> dict[str, Decimal]:
    return {"gross": q(res.gross), "taxable": q(max(res.taxable, ZERO)), "paye": q(res.paye),
            "net": q(res.net), **{code: q(getattr(res, f)) for code, f, _ in STATUTORY + EMPLOYER}}


def _stored_figures(line: PayrollLine, items: list[PayrollLineItem]) -> dict[str, Decimal]:
    by_code = {i.code: i.amount for i in items if i.kind in ("statutory", "employer")}
    return {"gross": line.gross, "taxable": line.taxable, "paye": line.paye, "net": line.net,
            **{code: by_code.get(code) for code, _, _ in STATUTORY + EMPLOYER}}


def recompute_line(db: Session, run: PayrollRun, line: PayrollLine, rules: Rules) -> None:
    """Replace the line's statutory/employer items, its "Rounding" item and its figures from
    its current input items."""
    db.execute(delete(PayrollLineItem).where(
        PayrollLineItem.line_id == line.id,
        PayrollLineItem.kind.in_(("statutory", "employer")) | (PayrollLineItem.source == "rounding")))
    items = _items(db, line.id)
    res = _compute(db, run, line, items, rules)
    adj = net_rounding(res.net)
    if adj:
        rounding = PayrollLineItem(
            company_id=line.company_id, line_id=line.id,
            kind="earning" if adj > 0 else "deduction", code="ROUNDING", name="Rounding",
            amount=abs(adj), taxable=False, reduces_taxable=False, source="rounding")
        db.add(rounding)
        items.append(rounding)
        res = _compute(db, run, line, items, rules)
    for kind, group in (("statutory", STATUTORY), ("employer", EMPLOYER)):
        for code, field, name in group:
            db.add(PayrollLineItem(company_id=line.company_id, line_id=line.id, kind=kind,
                                   code=code, name=name, amount=q(getattr(res, field)),
                                   source="statutory"))
    f = _figures(res)
    line.gross, line.taxable, line.paye, line.net = f["gross"], f["taxable"], f["paye"], f["net"]
    line.snapshot = {**(line.snapshot or {}),
                     "reliefs": {"personal": money(res.personal_relief),
                                 "insurance": money(res.insurance_relief)}}
    db.flush()


# --- building lines ----------------------------------------------------------------------


def _snapshot(db: Session, e: Employee, pay, first: date) -> dict:
    """What the line records about the employee for the month starting `first`. The disability
    exemption holds only while the certificate is valid on the first of the month; a flagged
    employee whose certificate has expired is taxed in full and warned about."""
    grade = db.get(PayGrade, pay.grade_id) if pay is not None and pay.grade_id else None
    prop = db.get(Property, e.property_id) if e.property_id else None
    cert_expired = (e.disability_exempt and e.disability_cert_expiry is not None
                    and e.disability_cert_expiry < first)
    return {
        "full_name": e.full_name, "number": e.number, "kra_pin": e.kra_pin,
        "nssf_number": e.nssf_number, "sha_number": e.sha_number, "id_number": e.id_number,
        "job_title": e.job_title, "email": e.email,
        "pay_method": e.pay_method, "mpesa_destination": mpesa_destination(e),
        "bank_name": e.bank_name, "bank_branch": e.bank_branch,
        "bank_account_number": e.bank_account_number, "bank_account_name": e.bank_account_name,
        "grade": grade.name if grade else None,
        "disability_exempt": e.disability_exempt and not cert_expired,
        "secondary_employment": e.secondary_employment,
        "property_id": e.property_id, "property": prop.name if prop else None,
        "pay_basis": pay.pay_basis if pay is not None else None,
        "warnings": ["disability_cert_expired"] if cert_expired else [],
    }


def _eligible(db: Session, year: int, month: int) -> list[Employee]:
    first, last, _ = _bounds(year, month)
    return list(db.scalars(select(Employee).where(
        Employee.start_date <= last,
        Employee.end_date.is_(None) | (Employee.end_date >= first)).order_by(Employee.id)))


def _new_line(db: Session, run: PayrollRun, e: Employee) -> PayrollLine:
    line = PayrollLine(company_id=run.company_id, run_id=run.id, employee_id=e.id, snapshot={})
    db.add(line)
    db.flush()
    return line


def _build_regular(db: Session, run: PayrollRun, e: Employee, rules: Rules,
                   line: PayrollLine | None) -> PayrollLine:
    """(Re)build a regular line: basic, recurring items, loans due; manual items are kept,
    loan amounts already on the line (overrides) are kept up to the loan's balance."""
    first, last, days = _bounds(run.year, run.month)
    if line is None:
        line = _new_line(db, run, e)
    old = _items(db, line.id)
    kept_loan = {i.loan_id: i.amount for i in old if i.loan_id is not None}
    db.execute(delete(PayrollLineItem).where(PayrollLineItem.line_id == line.id,
                                             PayrollLineItem.source != "manual"))
    pay = current_pay(db, e.id, run.year, run.month)
    worked = _days_worked(e, first, last)
    snap = _snapshot(db, e, pay, first)

    def add(**kw) -> PayrollLineItem:
        li = PayrollLineItem(company_id=run.company_id, line_id=line.id, **kw)
        db.add(li)
        return li

    recurring = []
    for r in items_for(db, e.id, run.year, run.month):
        recurring.append(add(kind=r.kind, code="RECURRING", name=r.name, amount=r.amount,
                             taxable=r.taxable, reduces_taxable=r.reduces_taxable,
                             source="recurring", recurring_item_id=r.id))
    for loan, due in hr_loans.due_for(db, e.id, run.year, run.month):
        amount = due
        if loan.id in kept_loan:
            amount = min(kept_loan[loan.id], loan.principal - hr_loans.recovered(db, loan))
        add(kind="deduction", code=loan.kind.upper(), name=LOAN_NAMES[loan.kind],
            amount=q(amount), taxable=False, source=loan.kind, loan_id=loan.id)

    if pay is None:
        basic = ZERO
        snap["warnings"] = ["no_pay_set", *snap["warnings"]]
    elif pay.pay_basis == "net":
        # The agreed take-home covers the recurring package; loans and one-off manual items
        # come on top of (or out of) it.
        target = prorate(pay.amount, worked, days)
        snap["agreed_net"] = money(target)
        try:
            basic = gross_up(target, tuple(_calc_item(r) for r in recurring),
                             snap["disability_exempt"], e.secondary_employment, rules)
        except ValueError:
            raise DomainError(422, "net_unreachable", employee_id=e.id) from None
    else:
        basic = prorate(pay.amount, worked, days)
    add(kind="earning", code="BASIC", name="Basic pay", amount=q(basic), taxable=True,
        source="basic")
    line.snapshot, line.days_in_month, line.days_worked = snap, days, worked
    db.flush()
    recompute_line(db, run, line, rules)
    return line


def _refresh_supplementary(db: Session, run: PayrollRun, line: PayrollLine, rules: Rules) -> None:
    e = get_employee(db, line.employee_id)
    first, last, days = _bounds(run.year, run.month)
    for li in _items(db, line.id):
        if li.loan_id is not None and db.get(EmployeeLoan, li.loan_id).status != "active":
            db.delete(li)
    line.snapshot = _snapshot(db, e, current_pay(db, e.id, run.year, run.month), first)
    line.days_in_month, line.days_worked = days, _days_worked(e, first, last)
    db.flush()
    recompute_line(db, run, line, rules)


# --- run operations ----------------------------------------------------------------------


def create_run(ctx, year: int, month: int, kind: str) -> PayrollRun:
    db = ctx.db
    if kind == "regular":
        if db.scalar(select(PayrollRun.id).where(PayrollRun.year == year, PayrollRun.month == month,
                                                 PayrollRun.kind == "regular")):
            raise DomainError(409, "run_exists")
        rules = rules_for(db, year, month)
        run = PayrollRun(company_id=ctx.company_id, year=year, month=month, kind="regular",
                         sequence=1, status="draft", statutory_rate_id=rules.id,
                         created_by=ctx.user.id)
        try:
            with db.begin_nested():
                db.add(run)
                db.flush()
        except IntegrityError:
            raise DomainError(409, "run_exists") from None
        for e in _eligible(db, year, month):
            _build_regular(db, run, e, rules, None)
    else:
        regular = db.scalars(select(PayrollRun).where(
            PayrollRun.year == year, PayrollRun.month == month, PayrollRun.kind == "regular")
            .with_for_update()).first()
        if regular is None or regular.status == "draft":
            raise DomainError(409, "regular_not_approved")
        # One open run at a time: a later run must never be approved before an earlier one,
        # or the earlier run's prior would rest on a run that can still be reopened.
        if db.scalar(select(exists().where(PayrollRun.year == year, PayrollRun.month == month,
                                           PayrollRun.status == "draft"))):
            raise DomainError(409, "draft_run_exists")
        seq = db.scalar(select(func.max(PayrollRun.sequence)).where(
            PayrollRun.year == year, PayrollRun.month == month)) + 1
        run = PayrollRun(company_id=ctx.company_id, year=year, month=month, kind="supplementary",
                         sequence=seq, status="draft",
                         statutory_rate_id=regular.statutory_rate_id, created_by=ctx.user.id)
        db.add(run)
        db.flush()
    db.refresh(run)
    _audit(ctx, "payroll.run.created", "payroll_run", run.id,
           {"year": year, "month": month, "kind": kind, "sequence": run.sequence})
    return run


def refresh_run(ctx, run_id: int) -> PayrollRun:
    db = ctx.db
    run = lock_draft(db, run_id)
    lines = {l.employee_id: l for l in db.scalars(
        select(PayrollLine).where(PayrollLine.run_id == run.id))}
    if run.kind == "regular":
        rules = rules_for(db, run.year, run.month)
        run.statutory_rate_id = rules.id
        for e in _eligible(db, run.year, run.month):
            _build_regular(db, run, e, rules, lines.pop(e.id, None))
        for gone in lines.values():  # no longer employed in the month
            db.execute(delete(PayrollLineItem).where(PayrollLineItem.line_id == gone.id))
            db.delete(gone)
    else:
        rules = _rules(db, run)
        for line in lines.values():
            _refresh_supplementary(db, run, line, rules)
    db.flush()
    _audit(ctx, "payroll.run.refreshed", "payroll_run", run.id)
    return run


def add_line(ctx, run_id: int, employee_id: int) -> PayrollLine:
    db = ctx.db
    run = lock_draft(db, run_id)
    if run.kind != "supplementary":
        raise DomainError(409, "not_supplementary")
    e = get_employee(db, employee_id)
    if db.scalar(select(PayrollLine.id).where(PayrollLine.run_id == run.id,
                                              PayrollLine.employee_id == e.id)):
        raise DomainError(409, "line_exists")
    line = _new_line(db, run, e)
    _refresh_supplementary(db, run, line, _rules(db, run))
    _audit(ctx, "payroll.line.added", "payroll_line", line.id,
           {"run_id": run.id, "employee_id": e.id})
    return line


def set_skipped(ctx, line_id: int, skipped: bool) -> PayrollLine:
    _, line = _line_in_draft(ctx.db, line_id)
    line.skipped = skipped
    ctx.db.flush()
    _audit(ctx, "payroll.line.skipped", "payroll_line", line.id,
           {"employee_id": line.employee_id, "skipped": skipped})
    return line


def add_item(ctx, line_id: int, data: dict) -> PayrollLine:
    db = ctx.db
    run, line = _line_in_draft(db, line_id)
    li = PayrollLineItem(company_id=line.company_id, line_id=line.id, kind=data["kind"],
                         code="MANUAL", name=data["name"], amount=q(data["amount"]),
                         taxable=data["taxable"] if data["kind"] == "earning" else False,
                         reduces_taxable=(data["reduces_taxable"]
                                          if data["kind"] == "deduction" else False),
                         source="manual")
    db.add(li)
    db.flush()
    recompute_line(db, run, line, _rules(db, run))
    _audit(ctx, "payroll.item.added", "payroll_line_item", li.id,
           {"line_id": line.id, "kind": li.kind, "name": li.name, "amount": money(li.amount)})
    return line


def _item_in_draft(db: Session, item_id: int):
    li = db.get(PayrollLineItem, item_id)
    if li is None:
        raise DomainError(404, "item_not_found")
    run, line = _line_in_draft(db, li.line_id)
    db.refresh(li)
    return run, line, li


def update_item(ctx, item_id: int, amount: Decimal) -> PayrollLine:
    db = ctx.db
    run, line, li = _item_in_draft(db, item_id)
    if li.source in ("loan", "advance"):
        if amount > hr_loans.balance(db, li.loan_id):
            raise DomainError(422, "amount_exceeds_balance")
    elif li.source == "manual":
        if amount <= 0:
            raise DomainError(422, "amount_must_be_positive")
    else:
        raise DomainError(409, "item_not_editable")
    old, li.amount = li.amount, q(amount)
    db.flush()
    recompute_line(db, run, line, _rules(db, run))
    _audit(ctx, "payroll.item.updated", "payroll_line_item", li.id,
           {"line_id": line.id, "from": money(old), "to": money(li.amount)})
    return line


def delete_item(ctx, item_id: int) -> PayrollLine:
    db = ctx.db
    run, line, li = _item_in_draft(db, item_id)
    if li.source != "manual":
        raise DomainError(409, "item_not_manual")
    data = {"line_id": line.id, "kind": li.kind, "name": li.name, "amount": money(li.amount)}
    db.delete(li)
    db.flush()
    recompute_line(db, run, line, _rules(db, run))
    _audit(ctx, "payroll.item.deleted", "payroll_line_item", item_id, data)
    return line


def totals(db: Session, run: PayrollRun) -> dict[str, object]:
    lines = db.execute(select(func.count(), func.coalesce(func.sum(PayrollLine.gross), 0),
                              func.coalesce(func.sum(PayrollLine.net), 0))
                       .where(PayrollLine.run_id == run.id, PayrollLine.skipped.is_(False))).one()
    sums = defaultdict(lambda: ZERO)
    for kind, code, amount in db.execute(
            select(PayrollLineItem.kind, PayrollLineItem.code, func.sum(PayrollLineItem.amount))
            .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
                  & (PayrollLine.company_id == PayrollLineItem.company_id))
            .where(PayrollLine.run_id == run.id, PayrollLine.skipped.is_(False))
            .group_by(PayrollLineItem.kind, PayrollLineItem.code)):
        sums["DEDUCTION" if kind == "deduction" else code] += amount
    return {"headcount": lines[0], "gross": money(lines[1]), "nssf": money(sums["NSSF"]),
            "shif": money(sums["SHIF"]), "levy": money(sums["LEVY"]),
            "paye": money(sums["PAYE"]), "other_deductions": money(sums["DEDUCTION"]),
            "net": money(lines[2]), "employer_nssf": money(sums["NSSF_ER"]),
            "employer_levy": money(sums["LEVY_ER"])}


def approve(ctx, run_id: int) -> PayrollRun:
    db = ctx.db
    run = lock_draft(db, run_id)
    if run.kind == "regular":
        # A rate row added since the draft was built (e.g. a corrected rate set for this
        # month) must be applied by a refresh before approval, never silently skipped.
        current = rules_for(db, run.year, run.month).id
        lock_rate(db, current)  # a platform edit of this rate row waits for us
        if current != run.statutory_rate_id:
            raise DomainError(409, "run_stale", reason="rates_changed")
    else:
        lock_rate(db, run.statutory_rate_id)
    rules = _rules(db, run)
    lines = list(db.scalars(select(PayrollLine).where(PayrollLine.run_id == run.id,
                                                      PayrollLine.skipped.is_(False))
                            .order_by(PayrollLine.id)))
    for line in lines:  # figures staff reviewed must still be what the rules give
        items = _items(db, line.id)
        if (_figures(_compute(db, run, line, items, rules)) != _stored_figures(line, items)
                or net_rounding(line.net)):  # a draft built before net-pay rounding
            raise DomainError(409, "run_stale", line_id=line.id, employee_id=line.employee_id)
    for line in lines:
        if line.net < 0:
            raise DomainError(409, "net_negative", line_id=line.id, employee_id=line.employee_id)
    missing = missing_destinations(lines)
    if missing:
        raise DomainError(409, "payment_destination_missing", employees=missing)
    for line in lines:
        for li in _items(db, line.id):
            if li.loan_id is None:
                continue
            loan = db.get(EmployeeLoan, li.loan_id, with_for_update=True, populate_existing=True)
            if loan.status != "active":
                raise DomainError(409, "loan_not_active", line_id=line.id,
                                  employee_id=line.employee_id, loan_id=loan.id)
            if li.amount > loan.principal - hr_loans.recovered(db, loan):
                raise DomainError(409, "loan_balance_exceeded", line_id=line.id,
                                  employee_id=line.employee_id, loan_id=loan.id)
    run.status = "approved"
    run.approved_by, run.approved_at = ctx.user.id, datetime.now(UTC)
    db.flush()
    run.totals = totals(db, run)
    db.flush()
    hr_loans.settle_after_approval(db, run.id)
    _audit(ctx, "payroll.run.approved", "payroll_run", run.id, {"totals": run.totals})
    return run


def reopen(ctx, run_id: int) -> PayrollRun:
    db = ctx.db
    run = lock_run(db, run_id)
    if db.scalar(select(exists().where(PayrollLine.run_id == run.id,
                                       PayrollLine.paid_at.is_not(None)))):
        raise DomainError(409, "run_has_payments")
    if run.status != "approved":
        raise DomainError(409, "run_not_approved")
    if db.scalar(select(exists().where(PayrollRun.year == run.year, PayrollRun.month == run.month,
                                       PayrollRun.sequence > run.sequence))):
        raise DomainError(409, "later_run_exists")
    run.status, run.approved_by, run.approved_at, run.totals = "draft", None, None, None
    db.flush()
    loan_ids = db.scalars(
        select(PayrollLineItem.loan_id).distinct()
        .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
              & (PayrollLine.company_id == PayrollLineItem.company_id))
        .where(PayrollLine.run_id == run.id, PayrollLineItem.loan_id.is_not(None))).all()
    for loan_id in loan_ids:
        loan = db.get(EmployeeLoan, loan_id, with_for_update=True, populate_existing=True)
        if loan.status == "cleared" and loan.principal - hr_loans.recovered(db, loan) > 0:
            loan.status = "active"
    db.flush()
    _audit(ctx, "payroll.run.reopened", "payroll_run", run.id)
    return run


# --- read side ---------------------------------------------------------------------------


def run_out(db: Session, run: PayrollRun) -> dict:
    return {"id": run.id, "year": run.year, "month": run.month, "kind": run.kind,
            "sequence": run.sequence, "status": run.status,
            "statutory_rate_id": run.statutory_rate_id,
            "totals": run.totals if run.status != "draft" else totals(db, run),
            "approved_at": run.approved_at, "created_at": run.created_at}


def line_out(line: PayrollLine, items: list[PayrollLineItem]) -> dict:
    items = sorted(items, key=lambda i: (_KIND_ORDER[i.kind], _SOURCE_ORDER[i.source], i.id))
    code = {i.code: i.amount for i in items if i.kind == "statutory"}
    basic = sum((i.amount for i in items if i.source == "basic"), ZERO)
    snap = line.snapshot or {}
    return {
        "id": line.id, "employee_id": line.employee_id, "snapshot": snap,
        "days_in_month": line.days_in_month, "days_worked": line.days_worked,
        "basic": q(basic), "gross": q(line.gross), "taxable": q(line.taxable),
        "nssf": q(code.get("NSSF", ZERO)), "shif": q(code.get("SHIF", ZERO)),
        "levy": q(code.get("LEVY", ZERO)), "paye": q(line.paye),
        "total_deductions": q(line.gross - line.net), "net": q(line.net),
        "skipped": line.skipped, "paid_at": line.paid_at,
        "low_net_warning": line.net < line.gross / 3,
        "warnings": list(snap.get("warnings", [])), "items": items,
    }


def line_detail(db: Session, line: PayrollLine) -> dict:
    db.refresh(line)
    return line_out(line, _items(db, line.id))


def run_detail(db: Session, run: PayrollRun) -> dict:
    lines = list(db.scalars(select(PayrollLine).where(PayrollLine.run_id == run.id)
                            .order_by(PayrollLine.id)))
    items: dict[int, list[PayrollLineItem]] = defaultdict(list)
    if lines:
        for li in db.scalars(select(PayrollLineItem).where(
                PayrollLineItem.line_id.in_([l.id for l in lines]))):
            items[li.line_id].append(li)
    return {**run_out(db, run), "lines": [line_out(l, items[l.id]) for l in lines]}


def list_runs(db: Session) -> list[dict]:
    runs = db.scalars(select(PayrollRun).order_by(PayrollRun.year.desc(), PayrollRun.month.desc(),
                                                  PayrollRun.sequence.desc())).all()
    return [run_out(db, r) for r in runs]
