"""Expenses: record, edit, mark paid, void, list with totals, receipts."""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import UploadFile
from sqlalchemy import func, select

from app import clock, storage
from app.audit import write_audit
from app.auth.deps import CompanyContext
from app.db import on_commit, on_rollback
from app.errors import DomainError
from app.expenses.schemas import CATEGORIES, CASH_ONLY, CategoryOut, ExpenseList, ExpenseOut
from app.models import Company, Expense, MaintenanceRequest, Property, Unit
from app.tenants.documents import clean_name, sniff

MAX_RECEIPT_BYTES = 4 * 1024 * 1024
RECEIPT_PATH_PATTERN = r"/api/expenses/\d+/receipt"  # upload route, for the body limit (app.main)
PAID_FIELDS = ("paid_on", "pay_method", "reference")
_REQUIRED = ("expense_date", "category", "description", "amount", "status")


def _audit(ctx: CompanyContext, action: str, e: Expense, data: dict | None = None) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type="expense", entity_id=e.id, data=data)


def hr_enabled(ctx: CompanyContext) -> bool:
    return bool(ctx.db.scalar(select(Company.hr_enabled).where(Company.id == ctx.company_id)))


def categories(ctx: CompanyContext) -> list[CategoryOut]:
    hr = hr_enabled(ctx)
    return [CategoryOut(code=c, label=label, cash_only=c in CASH_ONLY)
            for c, label in CATEGORIES if not (hr and c == "staff_costs")]


def _out(e: Expense, prop: str | None, unit: str | None, title: str | None) -> ExpenseOut:
    out = ExpenseOut.model_validate(e)
    out.property_name, out.unit_label, out.request_title = prop, unit, title
    out.has_receipt = e.receipt_key is not None
    out.voided = e.voided_at is not None
    return out


def _select():
    return (select(Expense, Property.name, Unit.label, MaintenanceRequest.title)
            .outerjoin(Property, Property.id == Expense.property_id)
            .outerjoin(Unit, Unit.id == Expense.unit_id)
            .outerjoin(MaintenanceRequest, MaintenanceRequest.id == Expense.maintenance_request_id))


def one(ctx: CompanyContext, expense_id: int) -> ExpenseOut:
    row = ctx.db.execute(_select().where(Expense.id == expense_id)).first()
    if row is None:
        raise DomainError(404, "expense_not_found")
    return _out(*row)


def _load(ctx: CompanyContext, expense_id: int, *, writable: bool = True) -> Expense:
    """The expense, locked; a voided one refuses writes (409 expense_voided)."""
    e = ctx.db.get(Expense, expense_id, with_for_update=writable)
    if e is None:
        raise DomainError(404, "expense_not_found")
    if writable and e.voided_at is not None:
        raise DomainError(409, "expense_voided")
    return e


def rows(ctx: CompanyContext, *, date_from: date | None, date_to: date | None,
         property_id: int | None, category: str | None, state: str,
         maintenance_request_id: int | None) -> ExpenseList:
    conds = []
    if date_from is not None:
        conds.append(Expense.expense_date >= date_from)
    if date_to is not None:
        conds.append(Expense.expense_date <= date_to)
    if property_id is not None:
        conds.append(Expense.property_id == property_id)
    if category is not None:
        conds.append(Expense.category == category)
    if maintenance_request_id is not None:
        conds.append(Expense.maintenance_request_id == maintenance_request_id)
    if state == "voided":
        conds.append(Expense.voided_at.is_not(None))
    else:
        conds.append(Expense.voided_at.is_(None))
        if state in ("paid", "unpaid"):
            conds.append(Expense.status == state)
    stmt = _select().where(*conds).order_by(Expense.expense_date.desc(), Expense.id.desc())
    out = [_out(*r) for r in ctx.db.execute(stmt)]
    live = [r for r in out if not r.voided]
    paid = sum((r.amount for r in live if r.status == "paid"), Decimal(0))
    unpaid = sum((r.amount for r in live if r.status == "unpaid"), Decimal(0))
    return ExpenseList(rows=out, total=paid + unpaid, paid_total=paid, unpaid_total=unpaid)


def _check_paid(f: dict) -> None:
    """f holds the resulting status and paid fields."""
    if f["status"] == "paid":
        if f.get("paid_on") is None:
            raise DomainError(422, "paid_on_required")
        if f["paid_on"] > clock.today():
            raise DomainError(422, "paid_on_in_future")
        if f.get("pay_method") is None:
            raise DomainError(422, "pay_method_required")
    elif any(f.get(k) is not None for k in PAID_FIELDS):
        raise DomainError(422, "paid_fields_when_unpaid")


def _check_links(ctx: CompanyContext, f: dict) -> None:
    """Property, unit and request exist in the company and the unit is in the property."""
    db = ctx.db
    if f.get("property_id") is not None and db.get(Property, f["property_id"]) is None:
        raise DomainError(404, "property_not_found")
    if f.get("maintenance_request_id") is not None \
            and db.get(MaintenanceRequest, f["maintenance_request_id"]) is None:
        raise DomainError(404, "request_not_found")
    if f.get("unit_id") is not None:
        unit = db.get(Unit, f["unit_id"])
        if unit is None:
            raise DomainError(404, "unit_not_found")
        if unit.property_id != f.get("property_id"):
            raise DomainError(422, "unit_not_in_property")


def _check_category(ctx: CompanyContext, category: str) -> None:
    if category == "staff_costs" and hr_enabled(ctx):
        raise DomainError(422, "category_not_available")


def _copy_from_request(ctx: CompanyContext, f: dict, given: set[str]) -> None:
    """A request but no property given: property (and unit, if none given) come from it."""
    rid = f.get("maintenance_request_id")
    if rid is None or "property_id" in given:
        return
    req = ctx.db.get(MaintenanceRequest, rid)
    if req is None:
        raise DomainError(404, "request_not_found")
    f["property_id"] = req.property_id
    if "unit_id" not in given:
        f["unit_id"] = req.unit_id


def create(ctx: CompanyContext, data: dict) -> ExpenseOut:
    f = dict(data)
    _check_category(ctx, f["category"])
    _copy_from_request(ctx, f, {k for k, v in data.items() if v is not None})
    _check_links(ctx, f)
    _check_paid(f)
    e = Expense(company_id=ctx.company_id, created_by=ctx.user.id, **f)
    ctx.db.add(e)
    ctx.db.flush()
    _audit(ctx, "expense.created", e, {"amount": str(e.amount), "category": e.category})
    return one(ctx, e.id)


def update(ctx: CompanyContext, expense_id: int, patch: dict) -> ExpenseOut:
    e = _load(ctx, expense_id)
    patch = {k: v for k, v in patch.items() if not (v is None and k in _REQUIRED)}
    if "category" in patch and patch["category"] != e.category:
        _check_category(ctx, patch["category"])
    f = {k: getattr(e, k) for k in ("status", "property_id", "unit_id",
                                    "maintenance_request_id", *PAID_FIELDS)}
    f.update(patch)
    if patch.get("status") == "unpaid":  # marking unpaid clears the paid fields
        for k in PAID_FIELDS:
            if k not in patch:
                f[k] = None
    links = {"property_id", "unit_id", "maintenance_request_id"}
    if (patch.get("maintenance_request_id") not in (None, e.maintenance_request_id)
            and f["property_id"] is None):  # a property already chosen stays
        _copy_from_request(ctx, f, set(patch))
    if links & set(patch):
        _check_links(ctx, f)
    _check_paid(f)
    for k, v in {**patch, **{k: f[k] for k in ("status", *links, *PAID_FIELDS)}}.items():
        setattr(e, k, v)
    ctx.db.flush()
    _audit(ctx, "expense.updated", e, {"fields": sorted(patch)})
    return one(ctx, e.id)


def pay(ctx: CompanyContext, expense_id: int, paid_on: date, pay_method: str,
        reference: str | None) -> ExpenseOut:
    e = _load(ctx, expense_id)
    if e.status == "paid":
        raise DomainError(409, "already_paid")
    _check_paid({"status": "paid", "paid_on": paid_on, "pay_method": pay_method})
    e.status, e.paid_on, e.pay_method, e.reference = "paid", paid_on, pay_method, reference
    ctx.db.flush()
    _audit(ctx, "expense.paid", e, {"paid_on": paid_on.isoformat(), "pay_method": pay_method})
    return one(ctx, e.id)


def void(ctx: CompanyContext, expense_id: int, reason: str) -> ExpenseOut:
    e = _load(ctx, expense_id)
    e.voided_at, e.void_reason = func.now(), reason
    ctx.db.flush()
    ctx.db.refresh(e)
    _audit(ctx, "expense.voided", e, {"reason": reason})
    return one(ctx, e.id)


# --- receipts ---

def _remove(key: str) -> None:
    storage.delete(key)


def set_receipt(ctx: CompanyContext, expense_id: int, file: UploadFile) -> ExpenseOut:
    e = _load(ctx, expense_id)
    data = file.file.read(MAX_RECEIPT_BYTES + 1)
    if len(data) > MAX_RECEIPT_BYTES:
        raise DomainError(413, "receipt_too_large")
    sniffed = sniff(data)
    if sniffed is None:
        raise DomainError(415, "receipt_type")
    _, ext = sniffed
    key = f"expenses/{ctx.company_id}/{uuid.uuid4().hex}.{ext}"
    on_rollback(ctx.db, lambda: _remove(key))
    storage.write(key, data)
    old = e.receipt_key
    if old:
        on_commit(ctx.db, lambda: _remove(old))
    e.receipt_key, e.receipt_name = key, clean_name(file.filename, ext, "receipt")
    ctx.db.flush()
    _audit(ctx, "expense.receipt_added", e, {"filename": e.receipt_name, "size": len(data)})
    return one(ctx, e.id)


def get_receipt(ctx: CompanyContext, expense_id: int) -> tuple[bytes, str, str]:
    """(bytes, content type, file name); voided expenses keep their receipt."""
    e = _load(ctx, expense_id, writable=False)
    if e.receipt_key is None:
        raise DomainError(404, "no_receipt")
    data = storage.read(e.receipt_key)
    if data is None:
        raise DomainError(404, "file_missing")
    content_type = (sniff(data) or ("application/octet-stream",))[0]
    return data, content_type, e.receipt_name or "receipt"


def remove_receipt(ctx: CompanyContext, expense_id: int) -> ExpenseOut:
    e = _load(ctx, expense_id)
    if e.receipt_key is None:
        raise DomainError(404, "no_receipt")
    key, name = e.receipt_key, e.receipt_name
    e.receipt_key = e.receipt_name = None
    ctx.db.flush()
    on_commit(ctx.db, lambda: _remove(key))
    _audit(ctx, "expense.receipt_removed", e, {"filename": name})
    return one(ctx, e.id)
