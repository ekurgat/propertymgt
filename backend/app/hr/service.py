"""Employees, salary scale, pay history and recurring items."""

import re
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.errors import DomainError
from app.models import (
    Employee,
    EmployeePayHistory,
    EmployeeRecurringItem,
    PayGrade,
    PayrollLine,
    PayrollLineItem,
    PayrollRun,
    Property,
)

_PIN = re.compile(r"^[AP]\d{9}[A-Z]$")


def normalise_msisdn(v: str) -> str:
    """07XXXXXXXX / 01XXXXXXXX / +2547… / 2547… / 7XXXXXXXX -> 2547XXXXXXXX / 2541XXXXXXXX."""
    d = re.sub(r"[\s\-]", "", v or "")
    d = d.removeprefix("+")
    if d.startswith("254"):
        d = d[3:]
    elif d.startswith("0"):
        d = d[1:]
    if not re.fullmatch(r"[71]\d{8}", d):
        raise DomainError(422, "invalid_phone")
    return "254" + d


def normalise_pin(v: str) -> str:
    pin = re.sub(r"\s", "", v or "").upper()
    if not _PIN.fullmatch(pin):
        raise DomainError(422, "invalid_kra_pin")
    return pin


def _month_start(d: date, code: str) -> None:
    if d.day != 1:
        raise DomainError(422, code)


def _audit(ctx, action: str, entity: str, entity_id: int, data: dict | None = None) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type=entity, entity_id=entity_id, data=data)


def _money(v: Decimal) -> str:
    return f"{v:.2f}"


# --- grades -------------------------------------------------------------------------------


def create_grade(ctx, data: dict) -> PayGrade:
    db = ctx.db
    if data.get("steps") is not None:
        data["steps"] = [_money(s) for s in data["steps"]]
    _check_grade_code(db, data["code"], None)
    g = PayGrade(company_id=ctx.company_id, **data)
    db.add(g)
    db.flush()
    _audit(ctx, "hr.grade.created", "pay_grade", g.id, {"code": g.code, "name": g.name})
    return g


def _check_grade_code(db: Session, code: str, exclude_id: int | None) -> None:
    q = select(PayGrade.id).where(func.lower(PayGrade.code) == code.lower())
    if exclude_id is not None:
        q = q.where(PayGrade.id != exclude_id)
    if db.scalar(q) is not None:
        raise DomainError(409, "grade_code_taken")


def update_grade(ctx, grade_id: int, data: dict) -> PayGrade:
    db = ctx.db
    g = db.get(PayGrade, grade_id, with_for_update=True)
    if g is None:
        raise DomainError(404, "grade_not_found")
    if data.get("steps") is not None:
        data["steps"] = [_money(s) for s in data["steps"]]
    if "code" in data and data["code"] is not None:
        _check_grade_code(db, data["code"], g.id)
    for k, v in data.items():
        if v is None and k in ("name", "code", "min_basic", "max_basic", "sort_order"):
            continue
        setattr(g, k, v)
    if g.min_basic > g.max_basic:
        raise DomainError(422, "min_exceeds_max")
    db.flush()
    _audit(ctx, "hr.grade.updated", "pay_grade", g.id, {"changed": sorted(data)})
    return g


def delete_grade(ctx, grade_id: int) -> None:
    db = ctx.db
    g = db.get(PayGrade, grade_id, with_for_update=True)
    if g is None:
        raise DomainError(404, "grade_not_found")
    if db.scalar(select(func.count()).select_from(EmployeePayHistory)
                 .where(EmployeePayHistory.grade_id == g.id)):
        raise DomainError(409, "grade_in_use")
    db.delete(g)
    db.flush()
    _audit(ctx, "hr.grade.deleted", "pay_grade", grade_id, {"code": g.code})


# --- employees ----------------------------------------------------------------------------


def _allocate_number(db: Session) -> str:
    """Next free employee number, e.g. 'EMP1001'; the UPDATE row-locks the company."""
    while True:
        fmt, n = db.execute(text(
            "UPDATE companies SET next_employee_number = next_employee_number + 1 "
            "WHERE id = app_company_id() "
            "RETURNING employee_number_format, next_employee_number - 1")).one()
        candidate = fmt.replace("{n}", str(n)).strip()
        if not db.scalar(select(func.count()).select_from(Employee)
                         .where(func.upper(Employee.number) == candidate.upper())):
            return candidate


def normalise_employee(db: Session, d: dict, exclude_id: int | None) -> None:
    """Clean and validate the identity / payment fields of a (merged) employee dict."""
    if d.get("kra_pin"):
        d["kra_pin"] = normalise_pin(d["kra_pin"])
    if d.get("mpesa_number"):
        d["mpesa_number"] = normalise_msisdn(d["mpesa_number"])
    if d.get("phone"):
        d["phone"] = normalise_msisdn(d["phone"])
    for field, code in (("kra_pin", "kra_pin_taken"), ("id_number", "id_number_taken")):
        if d.get(field):
            q = select(Employee.id).where(getattr(Employee, field) == d[field])
            if exclude_id is not None:
                q = q.where(Employee.id != exclude_id)
            if db.scalar(q) is not None:
                raise DomainError(409, code)
    if d.get("property_id") is not None and db.get(Property, d["property_id"]) is None:
        raise DomainError(404, "property_not_found")
    method = d.get("pay_method")
    if method == "mpesa" and not (d.get("mpesa_number") or d.get("phone")):
        raise DomainError(422, "mpesa_number_required")
    if method == "bank" and not (d.get("bank_name") and d.get("bank_account_number")):
        raise DomainError(422, "bank_details_required")


def mpesa_destination(e: Employee) -> str | None:
    """Where an M-Pesa payout goes: the normalised mpesa_number, else the phone (never copied)."""
    if e.pay_method != "mpesa":
        return None
    v = e.mpesa_number or e.phone
    return normalise_msisdn(v) if v else None


def create_employee(ctx, data: dict) -> Employee:
    db = ctx.db
    normalise_employee(db, data, None)
    e = Employee(company_id=ctx.company_id, number=_allocate_number(db), created_by=ctx.user.id, **data)
    db.add(e)
    db.flush()
    _audit(ctx, "hr.employee.created", "employee", e.id, {"number": e.number, "full_name": e.full_name})
    return e


def get_employee(db: Session, employee_id: int, *, lock: bool = False) -> Employee:
    e = db.get(Employee, employee_id, with_for_update=lock)
    if e is None:
        raise DomainError(404, "employee_not_found")
    return e


def update_employee(ctx, employee_id: int, changes: dict) -> Employee:
    db = ctx.db
    e = get_employee(db, employee_id, lock=True)
    if e.status == "exited":
        raise DomainError(409, "employee_exited")
    for k in ("full_name", "employment_type", "start_date", "pay_method",
              "disability_exempt", "secondary_employment"):
        if k in changes and changes[k] is None:
            del changes[k]
    merged = {c.name: getattr(e, c.name) for c in Employee.__table__.columns}
    merged.update(changes)
    normalise_employee(db, merged, e.id)
    for k in changes:
        setattr(e, k, merged[k])
    db.flush()
    _audit(ctx, "hr.employee.updated", "employee", e.id, {"changed": sorted(changes)})
    return e


def exit_employee(ctx, employee_id: int, end_date: date, reason: str | None) -> Employee:
    db = ctx.db
    e = get_employee(db, employee_id, lock=True)
    if e.status == "exited":
        raise DomainError(409, "employee_exited")
    if end_date < e.start_date:
        raise DomainError(422, "end_before_start")
    e.status, e.end_date, e.exit_reason = "exited", end_date, reason
    db.flush()
    _audit(ctx, "hr.employee.exited", "employee", e.id,
           {"end_date": end_date.isoformat(), "reason": reason})
    return e


# --- pay history --------------------------------------------------------------------------


def current_pay(db: Session, employee_id: int, year: int, month: int) -> EmployeePayHistory | None:
    """The latest pay row effective on or before the first of the month."""
    return db.scalar(
        select(EmployeePayHistory)
        .where(EmployeePayHistory.employee_id == employee_id,
               EmployeePayHistory.effective_from <= date(year, month, 1))
        .order_by(EmployeePayHistory.effective_from.desc()).limit(1))


def latest_pay_by_employee(db: Session, on: date) -> dict[int, EmployeePayHistory]:
    rows = db.scalars(
        select(EmployeePayHistory).where(EmployeePayHistory.effective_from <= on)
        .order_by(EmployeePayHistory.employee_id, EmployeePayHistory.effective_from)).all()
    return {r.employee_id: r for r in rows}  # later rows overwrite earlier ones


def add_pay(ctx, employee_id: int, data: dict) -> EmployeePayHistory:
    db = ctx.db
    e = get_employee(db, employee_id, lock=True)
    _month_start(data["effective_from"], "effective_from_not_month_start")
    grade = None
    if data.get("grade_id") is not None:
        grade = db.get(PayGrade, data["grade_id"])
        if grade is None:
            raise DomainError(404, "grade_not_found")
    if data.get("step") is not None:
        steps = grade.steps if grade else None
        if steps and (data["step"] > len(steps) or Decimal(steps[data["step"] - 1]) != data["amount"]):
            raise DomainError(422, "step_mismatch")
    if (grade is not None and data["pay_basis"] == "gross" and grade.max_basic > 0
            and not grade.min_basic <= data["amount"] <= grade.max_basic):
        raise DomainError(422, "amount_outside_grade")
    # One entry per month: a second change for the same month corrects (replaces) the first.
    # Approved payrolls are unaffected, they keep their own snapshot of the pay.
    row = db.scalar(select(EmployeePayHistory).where(
        EmployeePayHistory.employee_id == e.id,
        EmployeePayHistory.effective_from == data["effective_from"]))
    details = {"effective_from": data["effective_from"].isoformat(), "pay_basis": data["pay_basis"],
               "amount": _money(data["amount"]), "grade_id": data.get("grade_id"), "step": data.get("step")}
    if row is not None:
        details["previous"] = {"pay_basis": row.pay_basis, "amount": _money(row.amount),
                               "grade_id": row.grade_id, "step": row.step}
        for k in ("pay_basis", "amount", "grade_id", "step", "reason"):
            setattr(row, k, data.get(k))
        action = "hr.pay.replaced"
    else:
        row = EmployeePayHistory(company_id=ctx.company_id, employee_id=e.id, created_by=ctx.user.id, **data)
        db.add(row)
        action = "hr.pay.added"
    db.flush()
    _audit(ctx, action, "employee", e.id, details)
    return row


def pay_rows(db: Session, employee_id: int) -> list[EmployeePayHistory]:
    get_employee(db, employee_id)
    return list(db.scalars(select(EmployeePayHistory).where(EmployeePayHistory.employee_id == employee_id)
                           .order_by(EmployeePayHistory.effective_from.desc())))


# --- recurring items ----------------------------------------------------------------------


def _check_item(d: dict) -> None:
    _month_start(d["from_month"], "month_not_month_start")
    if d.get("to_month") is not None:
        _month_start(d["to_month"], "month_not_month_start")
        if d["to_month"] < d["from_month"]:
            raise DomainError(422, "to_before_from")
    if d["kind"] == "relief" and d.get("relief_type") != "insurance":
        raise DomainError(422, "relief_type_required")


def items_for(db: Session, employee_id: int, year: int, month: int) -> list[EmployeeRecurringItem]:
    m = date(year, month, 1)
    return list(db.scalars(
        select(EmployeeRecurringItem)
        .where(EmployeeRecurringItem.employee_id == employee_id,
               EmployeeRecurringItem.from_month <= m,
               (EmployeeRecurringItem.to_month.is_(None)) | (EmployeeRecurringItem.to_month >= m))
        .order_by(EmployeeRecurringItem.id)))


def list_items(db: Session, employee_id: int) -> list[EmployeeRecurringItem]:
    get_employee(db, employee_id)
    return list(db.scalars(select(EmployeeRecurringItem)
                           .where(EmployeeRecurringItem.employee_id == employee_id)
                           .order_by(EmployeeRecurringItem.id)))


def create_item(ctx, employee_id: int, data: dict) -> EmployeeRecurringItem:
    e = get_employee(ctx.db, employee_id)
    _check_item(data)
    item = EmployeeRecurringItem(company_id=ctx.company_id, employee_id=e.id, created_by=ctx.user.id, **data)
    ctx.db.add(item)
    ctx.db.flush()
    _audit(ctx, "hr.item.created", "employee_recurring_item", item.id,
           {"employee_id": e.id, "kind": item.kind, "name": item.name, "amount": _money(item.amount)})
    return item


def _get_item(db: Session, item_id: int) -> EmployeeRecurringItem:
    item = db.get(EmployeeRecurringItem, item_id, with_for_update=True)
    if item is None:
        raise DomainError(404, "item_not_found")
    return item


def update_item(ctx, item_id: int, changes: dict) -> EmployeeRecurringItem:
    item = _get_item(ctx.db, item_id)
    for k in ("name", "amount", "taxable", "reduces_taxable", "from_month"):
        if k in changes and changes[k] is None:
            del changes[k]
    merged = {"kind": item.kind, "relief_type": item.relief_type, "from_month": item.from_month,
              "to_month": item.to_month, **changes}
    _check_item(merged)
    for k, v in changes.items():
        setattr(item, k, v)
    ctx.db.flush()
    _audit(ctx, "hr.item.updated", "employee_recurring_item", item.id, {"changed": sorted(changes)})
    return item


def delete_item(ctx, item_id: int) -> None:
    """Remove a recurring item. Once an approved (or paid) payroll used it, it is history:
    409 `item_in_use`, and the way to stop it is ending it from a month (`to_month`). Draft
    lines that carry it lose it now and are recalculated, as a refresh would do."""
    from app.payroll import runs as payroll_runs  # payroll.runs imports this module

    db = ctx.db
    item = _get_item(db, item_id)
    used = db.execute(
        select(PayrollLineItem.line_id, PayrollRun.id, PayrollRun.status)
        .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
              & (PayrollLine.company_id == PayrollLineItem.company_id))
        .join(PayrollRun, (PayrollRun.id == PayrollLine.run_id)
              & (PayrollRun.company_id == PayrollLine.company_id))
        .where(PayrollLineItem.recurring_item_id == item.id)).all()
    if any(status != "draft" for _, _, status in used):
        raise DomainError(409, "item_in_use")
    if used:
        drafts = {}
        for run_id in sorted({run_id for _, run_id, _ in used}):
            try:
                drafts[run_id] = payroll_runs.lock_draft(db, run_id)
            except DomainError as e:  # approved since we looked
                if e.code == "run_locked":
                    raise DomainError(409, "item_in_use") from None
                raise
        db.execute(delete(PayrollLineItem).where(PayrollLineItem.recurring_item_id == item.id))
        for line_id, run_id, _ in used:
            run = drafts[run_id]
            payroll_runs.recompute_line(db, run, db.get(PayrollLine, line_id),
                                        payroll_runs.rules_by_id(db, run.statutory_rate_id))
    db.delete(item)
    db.flush()
    _audit(ctx, "hr.item.deleted", "employee_recurring_item", item_id,
           {"employee_id": item.employee_id, "name": item.name})
