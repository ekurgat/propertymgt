"""Invoice data assembly shared by the staff API, the tenant portal (Task 5) and the PDF.

Runs under the caller's RLS context: for a portal request (tenant context set) another
tenant's invoice is simply not found.
"""

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.billing import service
from app.config import get_settings
from app.models import (
    Company,
    Invoice,
    InvoiceLine,
    Payment,
    Property,
    Tenancy,
    Tenant,
    Unit,
)


def line_flags(meta: dict | None) -> list[str]:
    return list((meta or {}).get("flags") or [])


def invoice_detail(db: Session, invoice_id: int) -> dict[str, Any] | None:
    """Everything shown on an invoice (screen and PDF), or None if not visible.

    Money values are Decimals, dates are dates. Keys: invoice fields, `tenancy_id`,
    `account_number`, `tenant` {id, title, full_name, email, phone}, `unit` {id, label},
    `property` {id, name}, `company` {name, email, phone, po_box, address, paybill,
    token_paybill, logo_file (absolute path or None)}, `lines`, `payments`, totals (`charges`,
    `balance_bf`, `total`, `paid`, `balance_due`), `bf_provisional` (drafts: B/F is the current
    tenancy balance, fixed at issue) and `flags` (union of the lines' flags).
    """
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        return None
    tenancy = db.get(Tenancy, inv.tenancy_id)
    tenant = db.get(Tenant, tenancy.tenant_id)
    unit = db.get(Unit, tenancy.unit_id)
    prop = db.get(Property, unit.property_id)
    company = db.get(Company, inv.company_id)
    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == inv.id).order_by(InvoiceLine.id)
    ).all()
    payments = db.scalars(
        select(Payment).where(Payment.invoice_id == inv.id)
        .order_by(Payment.paid_at, Payment.id)
    ).all()
    tot = service.invoice_totals(db, inv)
    provisional = inv.status == "draft"
    if provisional:  # B/F is fixed at issue; until then show the current tenancy balance
        bf = service.tenancy_balance(db, tenancy.id)
        tot.balance_bf, tot.total = bf, bf + tot.charges
        tot.balance_due = tot.total - tot.paid
    logo_file = None
    if company.logo_path:
        p = Path(get_settings().storage_dir) / company.logo_path
        logo_file = str(p) if p.is_file() else None
    flags: list[str] = []
    for ln in lines:
        flags += [f for f in line_flags(ln.meta) if f not in flags]
    return {
        "id": inv.id, "number": inv.number, "kind": inv.kind, "period": inv.period,
        "billed_on": inv.billed_on, "due_on": inv.due_on, "status": inv.status,
        "void_reason": inv.void_reason, "issued_at": inv.issued_at,
        "billing_run_id": inv.billing_run_id,
        "tenancy_id": tenancy.id, "account_number": tenancy.account_number,
        "tenant": {"id": tenant.id, "title": tenant.title, "full_name": tenant.full_name,
                   "email": tenant.email, "phone": tenant.phone},
        "unit": {"id": unit.id, "label": unit.label},
        "property": {"id": prop.id, "name": prop.name},
        "company": {"name": company.name, "email": company.email, "phone": company.phone,
                    "po_box": company.po_box, "address": company.address,
                    "paybill": company.paybill, "token_paybill": company.token_paybill,
                    "logo_file": logo_file},
        "lines": [{"id": ln.id, "category": ln.category, "description": ln.description,
                   "quantity": ln.quantity, "rate": ln.rate, "amount": ln.amount,
                   "meta": ln.meta, "flags": line_flags(ln.meta)} for ln in lines],
        "payments": [{"id": p.id, "amount": p.amount, "paid_at": p.paid_at,
                      "method": p.method, "reference": p.reference, "status": p.status}
                     for p in payments],
        "charges": tot.charges, "balance_bf": tot.balance_bf, "bf_provisional": provisional,
        "total": tot.total,
        "paid": tot.paid, "balance_due": tot.balance_due, "flags": flags,
    }
