"""Shared money logic (spec §8). Routers in Tasks 2–4 call these; keep the rules here only.

Every function runs inside the caller's request transaction with the RLS context already set
(`set_context`), so all reads/writes are scoped to the current company. Nothing here commits.

Lock order (avoid deadlocks): tenancy rows (ascending id) → invoice row → company row. The
company row is locked by the number allocators, so take tenancy locks *before* allocating any
number. Batch callers (billing runs) call `lock_tenancies(db, ids)` once up front.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.errors import DomainError
from app.models import Invoice, InvoiceLine, LedgerEntry, Payment, Tenancy

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(v: Decimal | int | str) -> Decimal:
    """Round to 2dp, half up (the only rounding rule for money)."""
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class LineSpec:
    """One invoice line to create. `category` must be an invoice_lines category."""

    category: str
    description: str
    amount: Decimal
    quantity: Decimal | None = None
    rate: Decimal | None = None
    meta: dict[str, Any] | None = None


@dataclass
class InvoiceTotals:
    charges: Decimal  # sum of this invoice's lines ("total invoiced" counts only this)
    balance_bf: Decimal  # snapshot at issue (0 while draft)
    total: Decimal  # balance_bf + charges
    paid: Decimal  # matched payments linked to this invoice
    balance_due: Decimal  # total - paid


def _format_number(fmt: str, n: int) -> str:
    return fmt.replace("{n}", str(n))


def allocate_invoice_number(db: Session) -> str:
    """Next invoice number of the current company, e.g. 'INV1001KE'.

    The UPDATE row-locks the company until commit, so concurrent issuers never get duplicates.
    """
    fmt, n = db.execute(
        text(
            "UPDATE companies SET next_invoice_number = next_invoice_number + 1 "
            "WHERE id = app_company_id() RETURNING invoice_number_format, next_invoice_number - 1"
        )
    ).one()
    return _format_number(fmt, n)


def allocate_account_number(db: Session) -> str:
    """Next free account number of the current company, e.g. 'A1001' (upper-cased).

    Skips numbers already taken by a manually entered account number.
    """
    while True:
        fmt, n = db.execute(
            text(
                "UPDATE companies SET next_account_number = next_account_number + 1 "
                "WHERE id = app_company_id() "
                "RETURNING account_number_format, next_account_number - 1"
            )
        ).one()
        candidate = _format_number(fmt, n).strip().upper()
        taken = db.scalar(
            select(func.count())
            .select_from(Tenancy)
            .where(func.upper(Tenancy.account_number) == candidate)
        )
        if not taken:
            return candidate


def lock_tenancies(db: Session, tenancy_ids: list[int]) -> None:
    """Row-lock tenancies in ascending id order (the documented lock order for batches)."""
    if tenancy_ids:
        db.execute(
            select(Tenancy.id).where(Tenancy.id.in_(tenancy_ids)).order_by(Tenancy.id)
            .with_for_update()
        ).all()


def tenancy_balance(db: Session, tenancy_id: int) -> Decimal:
    """What the tenant owes on this tenancy: sum of its ledger entries (negative = credit)."""
    return _ledger_sum(db, tenancy_id)


def _ledger_sum(db: Session, tenancy_id: int, *conds) -> Decimal:
    return money(
        db.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
                LedgerEntry.tenancy_id == tenancy_id, *conds
            )
        )
    )


def deposit_held(db: Session, tenancy_id: int) -> Decimal:
    """Deposit the company currently holds for this tenancy (never negative).

    The exact rule is "deposit charged and covered by payments − applied − refunded". R1 does
    not allocate payments to individual charges, so we use the approximation from the spec:

        min(deposit charged, total matched payments) − deposit applied − refunds

    where deposit charged = `charge` ledger entries with category 'deposit' (except those of
    void invoices), deposit applied =
    −(adjustment entries with category 'deposit_applied'), refunds = `refund` entries. Refunds
    of plain overpayments therefore also reduce it; the result is clamped at 0.
    """
    not_void = or_(LedgerEntry.invoice_id.is_(None),
                   LedgerEntry.invoice_id.in_(select(Invoice.id).where(Invoice.status != "void")))
    charged = _ledger_sum(db, tenancy_id, LedgerEntry.entry_type == "charge",
                          LedgerEntry.category == "deposit", not_void)
    paid = money(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.tenancy_id == tenancy_id, Payment.status == "matched"
            )
        )
    )
    applied = -_ledger_sum(db, tenancy_id, LedgerEntry.entry_type == "adjustment",
                           LedgerEntry.category == "deposit_applied")
    refunded = _ledger_sum(db, tenancy_id, LedgerEntry.entry_type == "refund")
    return max(ZERO, min(charged, paid) - applied - refunded)


def invoice_totals(db: Session, invoice: Invoice) -> InvoiceTotals:
    """Figures shown on an invoice (spec §8.2)."""
    charges = db.scalar(
        select(func.coalesce(func.sum(InvoiceLine.amount), 0)).where(
            InvoiceLine.invoice_id == invoice.id
        )
    )
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.invoice_id == invoice.id, Payment.status == "matched"
        )
    )
    charges, paid = money(charges), money(paid)
    bf = money(invoice.balance_bf or 0)
    total = bf + charges
    return InvoiceTotals(charges=charges, balance_bf=bf, total=total, paid=paid,
                         balance_due=total - paid)


def create_invoice(
    db: Session,
    tenancy: Tenancy,
    *,
    kind: str,
    period: date,
    lines: list[LineSpec],
    billed_on: date | None = None,
    due_on: date | None = None,
    billing_run_id: int | None = None,
) -> Invoice:
    """Create a draft invoice (no number, no ledger entries) with its lines.

    kind: 'move_in' | 'monthly' | 'final'; period: 1st of the billed month.
    Amounts are rounded to 2dp half-up.
    """
    inv = Invoice(
        company_id=tenancy.company_id,
        tenancy_id=tenancy.id,
        billing_run_id=billing_run_id,
        kind=kind,
        period=period,
        billed_on=billed_on,
        due_on=due_on,
        status="draft",
    )
    db.add(inv)
    db.flush()
    for ln in lines:
        db.add(
            InvoiceLine(
                company_id=tenancy.company_id,
                invoice_id=inv.id,
                category=ln.category,
                description=ln.description,
                quantity=ln.quantity,
                rate=ln.rate,
                amount=money(ln.amount),
                meta=ln.meta,
            )
        )
    db.flush()
    return inv


def issue_invoice(db: Session, invoice: Invoice, *, actor_user_id: int | None) -> Invoice:
    """Issue a draft invoice (spec §8 "Issuing an invoice").

    1. lock the tenancy, then the invoice row, and re-check it is still a draft (so two
       concurrent issuers cannot post it twice);
    2. balance_bf = tenancy balance *before* posting this invoice;
    3. assign the next invoice number;
    4. post one `charge` ledger entry per line (category = line category, invoice_id set);
    5. status 'open' (billed_on defaults to today), previous 'open' invoice(s) → 'closed';
    6. audit `invoice.issued` (data includes `closed_invoice_ids`, used by void to re-open).

    Raises DomainError(409, 'invoice_not_draft') if the invoice is not a draft.
    """
    lock_tenancies(db, [invoice.tenancy_id])
    db.refresh(invoice, with_for_update=True)
    if invoice.status != "draft":
        raise DomainError(409, "invoice_not_draft")
    invoice.balance_bf = tenancy_balance(db, invoice.tenancy_id)
    invoice.number = allocate_invoice_number(db)
    if invoice.billed_on is None:
        invoice.billed_on = clock.today()
    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.id)
    ).all()
    for ln in lines:
        db.add(
            LedgerEntry(
                company_id=invoice.company_id,
                tenancy_id=invoice.tenancy_id,
                entry_date=invoice.billed_on,
                entry_type="charge",
                category=ln.category,
                amount=ln.amount,
                description=f"{invoice.number}: {ln.description}",
                invoice_id=invoice.id,
                created_by=actor_user_id,
            )
        )
    closed_ids = list(
        db.scalars(
            update(Invoice)
            .where(Invoice.tenancy_id == invoice.tenancy_id, Invoice.status == "open",
                   Invoice.id != invoice.id)
            .values(status="closed")
            .returning(Invoice.id)
        )
    )
    invoice.status = "open"
    invoice.issued_at = datetime.now(UTC)
    db.flush()
    charges = sum((ln.amount for ln in lines), ZERO)
    write_audit(
        db,
        company_id=invoice.company_id,
        actor_user_id=actor_user_id,
        action="invoice.issued",
        entity_type="invoice",
        entity_id=invoice.id,
        data={
            "number": invoice.number,
            "kind": invoice.kind,
            "tenancy_id": invoice.tenancy_id,
            "balance_bf": str(invoice.balance_bf),
            "charges": str(money(charges)),
            "closed_invoice_ids": closed_ids,
        },
    )
    return invoice
