"""Suggested matches for suspense payments: the typed account reference, folded for common
look-alike typos (O/0, I/L/1, S/5, B/8, Z/2), against active tenancies' account numbers."""

import re
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceLine, Payment, Tenancy, Tenant, Unit
from app.payments.schemas import PaymentRow, SuggestedMatch

_SEPARATORS = re.compile(r"[\s\-.]+")
_CONFUSABLE = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})


def clean(s: str) -> str:
    return _SEPARATORS.sub("", s).upper()


def fold(s: str) -> str:
    return clean(s).translate(_CONFUSABLE)


def reason(typed: str, actual: str) -> str:
    """'Typed O for 0, I for 1' from the position-wise differences of the cleaned strings."""
    if len(typed) != len(actual):
        return "Similar account number"
    pairs: list[str] = []
    for t, a in zip(typed, actual, strict=True):
        if t != a and f"{t} for {a}" not in pairs:
            pairs.append(f"{t} for {a}")
    return "Typed " + ", ".join(pairs) if pairs else "Similar account number"


def attach_suggestions(db: Session, rows: list[PaymentRow]) -> list[PaymentRow]:
    """Set `suggested_match` on unmatched rows (one tenancy query + one invoice query)."""
    targets = [r for r in rows if r.status == "unmatched" and r.tenancy_id is None
               and r.account_ref and fold(r.account_ref)]
    if not targets:
        return rows
    by_fold: dict[str, list] = defaultdict(list)
    for ty, tn in db.execute(
        select(Tenancy, Tenant).join(Tenant, Tenant.id == Tenancy.tenant_id)
        .where(Tenancy.status == "active")
    ):
        by_fold[fold(ty.account_number)].append((ty, tn))
    found = {}
    for r in targets:
        cands = by_fold.get(fold(r.account_ref), [])
        if len(cands) == 1 and clean(r.account_ref) != clean(cands[0][0].account_number):
            found[r.id] = cands[0]
    if not found:
        return rows
    unit_labels = _unit_labels(db, [ty.unit_id for ty, _ in found.values()])
    invoices = _oldest_open_invoices(db, [ty.id for ty, _ in found.values()])
    for r in targets:
        hit = found.get(r.id)
        if hit is None:
            continue
        ty, tn = hit
        inv = invoices.get(ty.id)
        r.suggested_match = SuggestedMatch(
            tenant_id=tn.id, tenant_name=tn.full_name, account_number=ty.account_number,
            unit_label=unit_labels.get(ty.unit_id, ""),
            invoice_id=inv[0] if inv else None, invoice_number=inv[1] if inv else None,
            reason=reason(clean(r.account_ref), clean(ty.account_number)))
    return rows


def _unit_labels(db: Session, unit_ids: list[int]) -> dict[int, str]:
    return dict(db.execute(select(Unit.id, Unit.label).where(Unit.id.in_(unit_ids))).all())


def _oldest_open_invoices(db: Session, tenancy_ids: list[int]) -> dict[int, tuple[int, str]]:
    """tenancy_id → (id, number) of its oldest issued invoice with an amount still due."""
    charges = (select(InvoiceLine.invoice_id, func.sum(InvoiceLine.amount).label("v"))
               .group_by(InvoiceLine.invoice_id).subquery())
    paid = (select(Payment.invoice_id, func.sum(Payment.amount).label("v"))
            .where(Payment.status == "matched").group_by(Payment.invoice_id).subquery())
    stmt = (
        select(Invoice.tenancy_id, Invoice.id, Invoice.number,
               func.coalesce(Invoice.balance_bf, 0) + func.coalesce(charges.c.v, 0)
               - func.coalesce(paid.c.v, 0))
        .outerjoin(charges, charges.c.invoice_id == Invoice.id)
        .outerjoin(paid, paid.c.invoice_id == Invoice.id)
        .where(Invoice.tenancy_id.in_(tenancy_ids), Invoice.status == "open")
        .order_by(Invoice.period, Invoice.id)
    )
    out: dict[int, tuple[int, str]] = {}
    for tid, iid, number, due in db.execute(stmt):
        if Decimal(due) > 0 and tid not in out:
            out[tid] = (iid, number)
    return out
