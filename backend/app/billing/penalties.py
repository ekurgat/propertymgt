"""Late-rent penalty (spec: docs/superpowers/specs/2026-12-06-late-rent-penalty-design.md).

A monthly invoice whose rent is still unpaid at the end of its due day is charged a penalty of
`rate`% of the unpaid rent, once, dated the day after it fell due. The charge waits the
company's grace days, so payments dated by the due day but recorded later still count. Within the tenancy, older
arrears are paid first and, within the month, rent before the other charges (water etc.), so

    unpaid rent = min(rent, max(0, balance at the due day - the invoice's other charges))

Like `service`, nothing here commits: the caller owns the transaction and has set the RLS
context of the company. Lock order is the one documented in `service` (tenancies ascending).
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app import clock
from app.audit import write_audit
from app.billing import service
from app.billing.service import ZERO, money
from app.errors import DomainError
from app.models import (
    Company,
    Invoice,
    InvoiceLine,
    LatePenalty,
    LedgerEntry,
    Payment,
    Tenancy,
)


def unpaid_rent(rent: Decimal, other_charges: Decimal, balance_at_deadline: Decimal) -> Decimal:
    """Rent still unpaid at the deadline: what is owed beyond the invoice's other charges,
    never more than the rent and never negative."""
    return min(rent, max(ZERO, balance_at_deadline - other_charges))


def penalty_amount(unpaid: Decimal, rate: Decimal) -> Decimal:
    """`rate`% of the unpaid rent, rounded to cents (half up)."""
    return money(unpaid * rate / 100)


def _rate_text(rate: Decimal) -> str:
    """10.00 → '10', 7.50 → '7.5'."""
    return format(Decimal(rate).normalize(), "f")


# Invoices due longer ago than this are never charged (bounds every run's work; a run that
# has been down this long needs a human decision anyway).
LOOKBACK = timedelta(days=90)


def _eligible(company: Company, today: date, invoice_id: int | None = None):
    """Monthly invoices of the company that are late and not penalised yet (see the global
    constraints of the design), oldest due first."""
    final = aliased(Invoice)
    q = (
        select(Invoice)
        .join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .where(
            Invoice.company_id == company.id,
            Invoice.kind == "monthly",
            Invoice.status.in_(("open", "closed")),
            Invoice.number.is_not(None),
            # wait the grace days before charging; the deadline stays the due day
            Invoice.due_on < today - timedelta(days=company.late_penalty_grace_days),
            Invoice.due_on >= company.late_penalty_since,
            Invoice.due_on >= today - LOOKBACK,
            ~exists().where(LatePenalty.invoice_id == Invoice.id),
            ~exists().where(final.tenancy_id == Invoice.tenancy_id, final.kind == "final",
                            final.status.in_(("open", "closed"))),
            or_(Tenancy.end_date.is_(None), Tenancy.end_date > Invoice.due_on),
        )
        .order_by(Invoice.due_on, Invoice.id)
    )
    if invoice_id is not None:
        q = q.where(Invoice.id == invoice_id)
    return q.execution_options(populate_existing=True)


def _line_sums(db: Session, invoice_id: int) -> tuple[Decimal, Decimal]:
    """(rent, other charges) of an invoice."""
    is_rent = InvoiceLine.category == "rent"
    rent, other = db.execute(
        select(func.coalesce(func.sum(InvoiceLine.amount).filter(is_rent), 0),
               func.coalesce(func.sum(InvoiceLine.amount).filter(~is_rent), 0))
        .where(InvoiceLine.invoice_id == invoice_id)
    ).one()
    return money(rent), money(other)


def _compute(db: Session, invoice: Invoice, rate: Decimal) -> tuple[Decimal, Decimal]:
    """(base, amount) of the invoice's penalty. The balance at the deadline leaves out the
    entries of payments no longer matched (a reversed payment and its reversal), so a payment
    that bounced after the due day does not count as paid on time."""
    rent, other = _line_sums(db, invoice.id)
    not_matched = select(Payment.id).where(Payment.status != "matched")
    balance = service._ledger_sum(
        db, invoice.tenancy_id, LedgerEntry.entry_date <= invoice.due_on,
        or_(LedgerEntry.payment_id.is_(None), LedgerEntry.payment_id.not_in(not_matched)))
    base = unpaid_rent(rent, other, balance)
    return base, penalty_amount(base, rate)


def apply_late_penalties(db: Session, company_id: int, today: date) -> list[LatePenalty]:
    """Charge the penalty of every late monthly invoice of the company not charged yet
    (catching up on missed days: each is dated its own due_on + 1). Returns the new rows.

    The caller has set the RLS context of `company_id` and commits. Only invoices due in the
    last LOOKBACK days are considered. Tenancies with a penalty to charge are locked
    (ascending id, one call) before each invoice is re-checked and recomputed, so concurrent
    runs, voids and move-outs cannot charge twice or charge a voided invoice.
    """
    company = db.get(Company, company_id, populate_existing=True)
    if (company is None or company.status != "active" or company.late_penalty_rate is None
            or company.late_penalty_since is None):
        return []
    rate = company.late_penalty_rate
    candidates = db.scalars(_eligible(company, today)).all()
    # Lock only tenancies with something to charge, so on-time payers are never blocked.
    # Every candidate of a locked tenancy is then recomputed under the lock (an earlier
    # month's penalty, inserted below, counts in a later month's balance).
    late = {inv.tenancy_id for inv in candidates if _compute(db, inv, rate)[1] > 0}
    if not late:
        return []
    service.lock_tenancies(db, sorted(late))
    created: list[LatePenalty] = []
    for candidate in candidates:
        if candidate.tenancy_id not in late:
            continue
        invoice = db.scalars(_eligible(company, today, candidate.id)).first()
        if invoice is None:  # charged, voided or moved out while we waited for the lock
            continue
        base, amount = _compute(db, invoice, rate)
        if amount <= 0:
            continue
        entry = LedgerEntry(
            company_id=invoice.company_id, tenancy_id=invoice.tenancy_id,
            entry_date=invoice.due_on + timedelta(days=1), entry_type="charge",
            category="late_penalty", amount=amount,
            description=(f"Late payment penalty — {invoice.number} "
                         f"({_rate_text(rate)}% of KES {base:,.2f})"),
            invoice_id=invoice.id, created_by=None,
        )
        db.add(entry)
        db.flush()
        penalty = LatePenalty(company_id=invoice.company_id, tenancy_id=invoice.tenancy_id,
                              invoice_id=invoice.id, rate=rate, base_amount=base,
                              amount=amount, ledger_entry_id=entry.id)
        db.add(penalty)
        db.flush()
        write_audit(
            db, company_id=invoice.company_id, actor_user_id=None,
            action="late_penalty.charged", entity_type="late_penalty", entity_id=penalty.id,
            data={"invoice_id": invoice.id, "number": invoice.number,
                  "tenancy_id": invoice.tenancy_id, "rate": str(rate), "base": str(base),
                  "amount": str(amount), "entry_date": entry.entry_date.isoformat()},
        )
        created.append(penalty)
    return created


def waive_penalty(db: Session, penalty: LatePenalty, *, reason: str,
                  actor_user_id: int | None) -> LatePenalty:
    """Reverse a penalty: ledger `adjustment` of −amount (category 'late_penalty', dated
    today, linked to the late invoice) and the row's waived_* fields. Locks the tenancy, then
    the penalty row. 409 penalty_already_waived. Audits `late_penalty.waived`."""
    service.lock_tenancies(db, [penalty.tenancy_id])
    db.refresh(penalty, with_for_update=True)
    if penalty.waived_at is not None:
        raise DomainError(409, "penalty_already_waived")
    number = db.scalar(select(Invoice.number).where(Invoice.id == penalty.invoice_id))
    entry = LedgerEntry(
        company_id=penalty.company_id, tenancy_id=penalty.tenancy_id,
        entry_date=clock.today(), entry_type="adjustment", category="late_penalty",
        amount=-penalty.amount,
        description=f"Late payment penalty waived — {number}: {reason}",
        invoice_id=penalty.invoice_id, created_by=actor_user_id,
    )
    db.add(entry)
    db.flush()
    penalty.waived_at = datetime.now(UTC)
    penalty.waived_by = actor_user_id
    penalty.waive_reason = reason
    penalty.waive_entry_id = entry.id
    db.flush()
    write_audit(
        db, company_id=penalty.company_id, actor_user_id=actor_user_id,
        action="late_penalty.waived", entity_type="late_penalty", entity_id=penalty.id,
        data={"invoice_id": penalty.invoice_id, "number": number,
              "tenancy_id": penalty.tenancy_id, "amount": str(penalty.amount),
              "reason": reason},
    )
    return penalty
