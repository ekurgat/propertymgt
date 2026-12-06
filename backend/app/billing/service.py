"""Shared money logic (spec §8). Routers in Tasks 2–4 call these; keep the rules here only.

Every function runs inside the caller's request transaction with the RLS context already set
(`set_context`), so all reads/writes are scoped to the current company. Nothing here commits.

Lock order (avoid deadlocks): tenancy rows (ascending id) → invoice row → company row. The
company row is locked by the number allocators, so take tenancy locks *before* allocating any
number. Batch callers (billing runs) call `lock_tenancies(db, ids)` once up front.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.errors import DomainError
from app.models import Invoice, InvoiceLine, LatePenalty, LedgerEntry, Payment, Tenancy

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


def allocate_account_number(db: Session, reserved: frozenset[str] = frozenset()) -> str:
    """Next free account number of the current company, e.g. 'A1001' (upper-cased).

    Skips numbers already taken by a manually entered account number, and those in `reserved`
    (upper-cased; e.g. kept account numbers of an import not inserted yet).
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
        if not taken and candidate not in reserved:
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


def tenancy_balances(db: Session, tenancy_ids: list[int]) -> dict[int, Decimal]:
    """`tenancy_balance` for several tenancies in one grouped query (0 for one with no entries)."""
    sums = dict(db.execute(
        select(LedgerEntry.tenancy_id, func.sum(LedgerEntry.amount))
        .where(LedgerEntry.tenancy_id.in_(tenancy_ids)).group_by(LedgerEntry.tenancy_id)
    ).all()) if tenancy_ids else {}
    return {tid: money(sums.get(tid) or 0) for tid in tenancy_ids}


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

    where deposit charged = positive `charge` ledger entries with category 'deposit' (except
    those of void invoices), deposit applied = −(adjustment entries with category
    'deposit_applied' + negative 'deposit' charges of non-void invoices, i.e. the "Deposit
    applied" line of a final invoice), refunds = `refund` entries. Refunds
    of plain overpayments therefore also reduce it; the result is clamped at 0.

    A deposit held before TenMS (portfolio import, spec §8.6) is a pair of `deposit_held`
    entries, +X 'deposit' and −X 'deposit_paid' (charged and paid outside TenMS, so the
    balance is unchanged and there is no charge or payment). Its +X is added in full:

        imported + min(deposit charged, total matched payments) − applied − refunds
    """
    not_void = or_(LedgerEntry.invoice_id.is_(None),
                   LedgerEntry.invoice_id.in_(select(Invoice.id).where(Invoice.status != "void")))
    deposit_charge = (LedgerEntry.entry_type == "charge", LedgerEntry.category == "deposit",
                      not_void)
    charged = _ledger_sum(db, tenancy_id, *deposit_charge, LedgerEntry.amount > 0)
    paid = money(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.tenancy_id == tenancy_id, Payment.status == "matched"
            )
        )
    )
    applied = -_ledger_sum(db, tenancy_id, LedgerEntry.entry_type == "adjustment",
                           LedgerEntry.category == "deposit_applied")
    # a final invoice's negative "Deposit applied" line (move-out) is an application too
    applied -= _ledger_sum(db, tenancy_id, *deposit_charge, LedgerEntry.amount < 0)
    refunded = _ledger_sum(db, tenancy_id, LedgerEntry.entry_type == "refund")
    imported = _ledger_sum(db, tenancy_id, LedgerEntry.entry_type == "deposit_held",
                           LedgerEntry.amount > 0)
    return max(ZERO, imported + min(charged, paid) - applied - refunded)


def post_deposit_application(db: Session, tenancy: Tenancy, amount: Decimal, *,
                             actor_user_id: int | None) -> LedgerEntry:
    """Credit `amount` of the deposit held to the balance: ledger `adjustment` −amount,
    category 'deposit_applied', dated today. The caller checks the amount against
    `deposit_held` (under the tenancy lock) and audits."""
    e = LedgerEntry(company_id=tenancy.company_id, tenancy_id=tenancy.id,
                    entry_date=clock.today(), entry_type="adjustment",
                    category="deposit_applied", amount=-money(amount),
                    description="Deposit applied to balance", created_by=actor_user_id)
    db.add(e)
    db.flush()
    return e


def _matched_paid_sq():
    """Correlated: matched payments of the Invoice row in the enclosing statement."""
    return (select(func.coalesce(func.sum(Payment.amount), 0))
            .where(Payment.invoice_id == Invoice.id, Payment.status == "matched")
            .scalar_subquery())


def invoice_totals(db: Session, invoice: Invoice) -> InvoiceTotals:
    """Figures shown on an invoice (spec §8.2). A closed invoice's paid amount is the snapshot
    taken when it was closed (`amount_paid_at_close`), so its figures never change."""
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
    if invoice.status == "closed" and invoice.amount_paid_at_close is not None:
        paid = invoice.amount_paid_at_close  # snapshot: closed figures never change
    charges, paid = money(charges), money(paid)
    bf = money(invoice.balance_bf or 0)
    total = bf + charges
    return InvoiceTotals(charges=charges, balance_bf=bf, total=total, paid=paid,
                         balance_due=total - paid)


def invoice_totals_many(db: Session, invoices: list[Invoice]) -> dict[int, InvoiceTotals]:
    """`invoice_totals` for several invoices using two grouped queries."""
    ids = [i.id for i in invoices]
    if not ids:
        return {}
    charges = dict(db.execute(
        select(InvoiceLine.invoice_id, func.sum(InvoiceLine.amount))
        .where(InvoiceLine.invoice_id.in_(ids)).group_by(InvoiceLine.invoice_id)).all())
    paid = dict(db.execute(
        select(Payment.invoice_id, func.sum(Payment.amount))
        .where(Payment.invoice_id.in_(ids), Payment.status == "matched")
        .group_by(Payment.invoice_id)).all())
    out = {}
    for inv in invoices:
        p = paid.get(inv.id) or 0
        if inv.status == "closed" and inv.amount_paid_at_close is not None:
            p = inv.amount_paid_at_close
        c, p, bf = money(charges.get(inv.id) or 0), money(p), money(inv.balance_bf or 0)
        out[inv.id] = InvoiceTotals(charges=c, balance_bf=bf, total=bf + c, paid=p,
                                    balance_due=bf + c - p)
    return out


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
    covers_through: date | None = None,
) -> Invoice:
    """Create a draft invoice (no number, no ledger entries) with its lines.

    kind: 'move_in' | 'monthly' | 'final'; period: 1st of the billed month;
    covers_through: 1st of the last month whose rent/recurring charges it bills (runs skip
    tenancies billed through their period).
    Amounts are rounded to 2dp half-up.
    """
    inv = Invoice(
        company_id=tenancy.company_id,
        tenancy_id=tenancy.id,
        billing_run_id=billing_run_id,
        covers_through=covers_through,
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


# A monthly invoice is never due sooner than this after it is issued. Its normal due date
# comes from the period (company due_day), but a run issued late (e.g. a backdated period)
# would otherwise be overdue on the day the tenant receives it.
ISSUE_GRACE = timedelta(days=7)


def monthly_due_on(period_due: date | None, billed_on: date) -> date:
    """Due date of a monthly invoice issued on `billed_on`: the period's due date, or
    `billed_on` + ISSUE_GRACE when that is later."""
    grace = billed_on + ISSUE_GRACE
    return grace if period_due is None or period_due < grace else period_due


def issue_invoice(db: Session, invoice: Invoice, *, actor_user_id: int | None) -> Invoice:
    """Issue a draft invoice (spec §8 "Issuing an invoice").

    1. lock the tenancy, then the invoice row, and re-check it is still a draft (so two
       concurrent issuers cannot post it twice);
    2. balance_bf = tenancy balance *before* posting this invoice;
    3. assign the next invoice number;
    4. post one `charge` ledger entry per line (category = line category, invoice_id set);
    5. status 'open' (billed_on defaults to today; a monthly invoice's due_on becomes at least
       billed_on + ISSUE_GRACE, see `monthly_due_on`), previous 'open' invoice(s) → 'closed' with
       `closed_by_invoice_id` = this invoice (void re-opens them) and `amount_paid_at_close`
       = their matched payments (closed figures never change, even after a reversal);
    6. audit `invoice.issued` (data includes `closed_invoice_ids`).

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
    if invoice.kind == "monthly":
        invoice.due_on = monthly_due_on(invoice.due_on, invoice.billed_on)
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
            .values(status="closed", closed_by_invoice_id=invoice.id,
                    amount_paid_at_close=_matched_paid_sq())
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


def _lock_tenancy(db: Session, tenancy_id: int) -> Tenancy:
    tenancy = db.scalars(
        select(Tenancy).where(Tenancy.id == tenancy_id).with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if tenancy is None:
        raise DomainError(404, "not_found")
    return tenancy


def _lock_payment(db: Session, payment_id: int) -> Payment:
    payment = db.scalars(
        select(Payment).where(Payment.id == payment_id).with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if payment is None:
        raise DomainError(404, "not_found")
    return payment


def reference_exists(db: Session, reference: str) -> bool:
    """A payment with this reference exists in the company (any source or status, any case)."""
    return db.scalar(
        select(Payment.id).where(func.upper(Payment.reference) == reference.strip().upper())
        .limit(1)
    ) is not None


def _new_payment(db: Session, *, status: str, tenancy_id: int | None, amount, paid_at, method,
                 reference, account_ref, payer_name, payer_phone, source, statement_import_id,
                 actor_user_id) -> Payment:
    """Validate and INSERT a payment row with the duplicate guard: a reference already used in
    the company (`uq_payments_company_reference`, case-insensitive, any source) → 409
    duplicate_reference. The INSERT runs in a savepoint, so the caller's transaction stays
    usable (statement commits skip such rows and carry on)."""
    amount = money(amount)
    if amount <= 0:
        raise DomainError(422, "invalid_amount")
    payment = Payment(
        company_id=db.scalar(text("SELECT app_company_id()")), tenancy_id=tenancy_id,
        amount=amount, paid_at=paid_at, method=method,
        reference=(reference or "").strip() or None, account_ref=account_ref,
        payer_name=payer_name, payer_phone=payer_phone, source=source, status=status,
        entered_by=actor_user_id, statement_import_id=statement_import_id,
    )
    try:
        with db.begin_nested():
            db.add(payment)
            db.flush()
    except IntegrityError as e:
        name = getattr(getattr(e.orig, "diag", None), "constraint_name", None)
        if name != "uq_payments_company_reference":
            raise
        raise DomainError(409, "duplicate_reference") from e
    return payment


def _post_payment(db: Session, payment: Payment, tenancy: Tenancy,
                  actor_user_id: int | None) -> None:
    """Match a stored payment to a locked tenancy: link the tenancy's current `open` invoice
    (null if none), status 'matched', and post the ledger `payment` entry of −amount dated on
    the Nairobi date of `paid_at`."""
    payment.tenancy_id = tenancy.id
    payment.invoice_id = db.scalar(
        select(Invoice.id).where(Invoice.tenancy_id == tenancy.id, Invoice.status == "open")
        .order_by(Invoice.issued_at.desc(), Invoice.id.desc()).limit(1)
    )
    payment.status = "matched"
    db.flush()
    paid_at = payment.paid_at
    entry_date = paid_at.astimezone(clock.TZ).date() if paid_at.tzinfo else paid_at.date()
    db.add(LedgerEntry(
        company_id=tenancy.company_id, tenancy_id=tenancy.id, entry_date=entry_date,
        entry_type="payment", category="payment", amount=-payment.amount,
        description=f"Payment {payment.reference}" if payment.reference else "Payment",
        payment_id=payment.id, created_by=actor_user_id,
    ))
    db.flush()


def _payment_audit(db: Session, payment: Payment, action: str, actor_user_id: int | None,
                   **extra) -> None:
    write_audit(
        db, company_id=payment.company_id, actor_user_id=actor_user_id, action=action,
        entity_type="payment", entity_id=payment.id,
        data={"tenancy_id": payment.tenancy_id, "invoice_id": payment.invoice_id,
              "amount": str(payment.amount), "method": payment.method,
              "reference": payment.reference, "source": payment.source, **extra},
    )


def record_payment(
    db: Session,
    *,
    tenancy_id: int,
    amount: Decimal,
    paid_at: datetime,
    method: str,
    reference: str | None = None,
    payer_name: str | None = None,
    payer_phone: str | None = None,
    source: str = "manual",
    account_ref: str | None = None,
    statement_import_id: int | None = None,
    actor_user_id: int | None,
) -> Payment:
    """Record a matched payment (spec §8.2).

    Locks the tenancy (lock order), links the payment to the tenancy's current `open` invoice
    (null if none), posts a `payment` ledger entry of −amount dated on the Nairobi date of
    `paid_at`, and audits `payment.recorded`. A reference already used in the company (any
    source, case-insensitive) → 409 duplicate_reference. 404 not_found if the tenancy is not
    visible; 422 invalid_amount unless amount > 0.
    """
    tenancy = _lock_tenancy(db, tenancy_id)
    payment = _new_payment(
        db, status="matched", tenancy_id=tenancy.id, amount=amount, paid_at=paid_at,
        method=method, reference=reference, account_ref=account_ref, payer_name=payer_name,
        payer_phone=payer_phone, source=source, statement_import_id=statement_import_id,
        actor_user_id=actor_user_id)
    _post_payment(db, payment, tenancy, actor_user_id)
    _payment_audit(db, payment, "payment.recorded", actor_user_id)
    return payment


def record_unmatched_payment(
    db: Session,
    *,
    amount: Decimal,
    paid_at: datetime,
    method: str,
    reference: str | None = None,
    account_ref: str | None = None,
    payer_name: str | None = None,
    payer_phone: str | None = None,
    source: str = "statement",
    statement_import_id: int | None = None,
    actor_user_id: int | None,
) -> Payment:
    """Money received that matches no tenancy (suspense): status 'unmatched', no tenancy, no
    ledger entry until `assign_payment`. Same duplicate guard and amount check as
    record_payment. Audits `payment.unmatched`."""
    payment = _new_payment(
        db, status="unmatched", tenancy_id=None, amount=amount, paid_at=paid_at, method=method,
        reference=reference, account_ref=account_ref, payer_name=payer_name,
        payer_phone=payer_phone, source=source, statement_import_id=statement_import_id,
        actor_user_id=actor_user_id)
    _payment_audit(db, payment, "payment.unmatched", actor_user_id, account_ref=account_ref)
    return payment


def assign_payment(db: Session, payment_id: int, *, tenancy_id: int,
                   actor_user_id: int | None) -> Payment:
    """Match an unmatched (suspense) payment to a tenancy. The invoice is the tenancy's open
    invoice at assignment time; the ledger entry is dated on the payment's paid_at date.
    Locks the tenancy, then the payment row. 404 not_found, 409 payment_not_unmatched.
    Audits `payment.assigned`."""
    if db.get(Payment, payment_id) is None:
        raise DomainError(404, "not_found")
    tenancy = _lock_tenancy(db, tenancy_id)
    payment = _lock_payment(db, payment_id)
    if payment.status != "unmatched":
        raise DomainError(409, "payment_not_unmatched")
    _post_payment(db, payment, tenancy, actor_user_id)
    _payment_audit(db, payment, "payment.assigned", actor_user_id)
    return payment


def reverse_payment(db: Session, payment_id: int, *, reason: str,
                    actor_user_id: int | None) -> Payment:
    """Reverse a payment (spec §8): status 'reversed' + reason; payments are never deleted.

    A matched payment gets a ledger `adjustment` of +amount, category 'payment_reversal',
    dated today, so it reaches the tenant's next invoice B/F. Accepted as built (Task 4 fix
    round 1): reversing a payment of a closed invoice changes neither that invoice nor the
    current open one, so until the next invoice the open invoice's balance_due is lower than
    the tenancy balance by the reversed amount. The payment keeps its
    invoice_id. An invoice's paid amount counts matched payments only, so an open invoice's
    paid drops, while a closed invoice keeps its snapshot (`amount_paid_at_close`). An
    unmatched payment has no ledger entry and is only marked reversed. Locks the tenancy (if
    any), then the payment row. 409 payment_already_reversed. Audits `payment.reversed`.
    """
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise DomainError(404, "not_found")
    tenancy_id = payment.tenancy_id
    if tenancy_id is not None:
        _lock_tenancy(db, tenancy_id)
    payment = _lock_payment(db, payment_id)
    if payment.status == "reversed":
        raise DomainError(409, "payment_already_reversed")
    if payment.tenancy_id != tenancy_id:  # assigned while we waited: lock order not kept
        raise DomainError(409, "payment_changed")
    was = payment.status
    if was == "matched":
        db.add(LedgerEntry(
            company_id=payment.company_id, tenancy_id=payment.tenancy_id,
            entry_date=clock.today(), entry_type="adjustment", category="payment_reversal",
            amount=payment.amount,
            description=f"Reversal of payment {payment.reference or payment.id}: {reason}",
            payment_id=payment.id, created_by=actor_user_id,
        ))
    payment.status, payment.reversal_reason = "reversed", reason
    db.flush()
    _payment_audit(db, payment, "payment.reversed", actor_user_id, previous_status=was,
                   reason=reason)
    return payment


def void_invoice(db: Session, invoice: Invoice, *, reason: str,
                 actor_user_id: int | None) -> Invoice:
    """Void an open invoice that has no matched payments (spec §8 "Void").

    Posts one reversing `adjustment` entry per line (−amount, category 'void', invoice_id set),
    sets status 'void' + reason, and re-opens the invoice(s) this one closed
    (`closed_by_invoice_id`) if they are still closed. Audits `invoice.voided`. An unwaived
    late penalty charged on the invoice is waived (reason "Invoice voided").
    409 invoice_not_open / invoice_has_payments / tenancy_has_draft (a draft of the same
    tenancy may already bill from this invoice's water reading; void or issue it first).
    """
    lock_tenancies(db, [invoice.tenancy_id])
    db.refresh(invoice, with_for_update=True)
    if invoice.status != "open":
        raise DomainError(409, "invoice_not_open")
    has_payments = db.scalar(
        select(Payment.id).where(Payment.invoice_id == invoice.id, Payment.status == "matched")
        .limit(1)
    )
    if has_payments is not None:
        raise DomainError(409, "invoice_has_payments")
    has_draft = db.scalar(
        select(Invoice.id).where(Invoice.tenancy_id == invoice.tenancy_id,
                                 Invoice.status == "draft").limit(1)
    )
    if has_draft is not None:
        raise DomainError(409, "tenancy_has_draft")
    today = clock.today()
    lines = db.scalars(
        select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.id)
    ).all()
    for ln in lines:
        db.add(LedgerEntry(
            company_id=invoice.company_id, tenancy_id=invoice.tenancy_id, entry_date=today,
            entry_type="adjustment", category="void", amount=-ln.amount,
            description=f"Void {invoice.number}: {ln.description}", invoice_id=invoice.id,
            created_by=actor_user_id,
        ))
    reopened = list(db.scalars(
        update(Invoice)
        .where(Invoice.closed_by_invoice_id == invoice.id, Invoice.status == "closed")
        .values(status="open", closed_by_invoice_id=None, amount_paid_at_close=None)
        .returning(Invoice.id)
    ))
    invoice.status, invoice.void_reason = "void", reason
    db.flush()
    write_audit(
        db, company_id=invoice.company_id, actor_user_id=actor_user_id,
        action="invoice.voided", entity_type="invoice", entity_id=invoice.id,
        data={"number": invoice.number, "reason": reason, "reopened_invoice_ids": reopened,
              "reversed": str(money(sum((ln.amount for ln in lines), ZERO)))},
    )
    # a late penalty charged on this invoice goes with it
    from app.billing import penalties  # penalties imports this module

    penalty = db.scalars(
        select(LatePenalty).where(LatePenalty.invoice_id == invoice.id,
                                  LatePenalty.waived_at.is_(None))
    ).first()
    if penalty is not None:
        penalties.waive_penalty(db, penalty, reason="Invoice voided",
                                actor_user_id=actor_user_id)
    return invoice


def void_draft(db: Session, invoice: Invoice, *, reason: str, actor_user_id: int | None) -> None:
    """Void a draft (never posted, so no ledger entries); e.g. its tenancy has ended."""
    db.refresh(invoice, with_for_update=True)
    if invoice.status != "draft":
        raise DomainError(409, "invoice_not_draft")
    invoice.status, invoice.void_reason = "void", reason
    db.flush()
    write_audit(
        db, company_id=invoice.company_id, actor_user_id=actor_user_id,
        action="invoice.voided", entity_type="invoice", entity_id=invoice.id,
        data={"number": None, "reason": reason, "draft": True},
    )
