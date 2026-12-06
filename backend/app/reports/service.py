"""Dashboard and report figures. Read-only; runs under the caller's RLS context.

Definitions (shared by the dashboard and the reports):
- billed in a month = lines of issued (open/closed) invoices whose `period` is that month,
  excluding deposit lines (new charges only, never B/F; void and draft invoices excluded);
- collected in a month = matched payments whose paid_at falls in that Nairobi month
  (unmatched and reversed payments excluded);
- arrears = unpaid non-deposit charges by oldest-debit-first allocation (`age_entries`).
"""

import calendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import clock
from app.billing.service import ZERO, money
from app.models import Invoice, InvoiceLine, LedgerEntry, Payment, Property, Tenancy, Tenant, Unit

BUCKETS = ("days_0_30", "days_31_60", "days_61_90", "days_90_plus")


def add_months(d: date, n: int) -> date:
    """1st of the month n months after d's month."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def months(first: date, last: date) -> list[date]:
    out, m = [], first.replace(day=1)
    while m <= last:
        out.append(m)
        m = add_months(m, 1)
    return out


def _local(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=clock.TZ)


def billed_by_month(db: Session, first: date, last: date) -> dict[tuple[date, int], Decimal]:
    """(month, property_id) → billed (see module docstring) for months first..last."""
    stmt = (
        select(Invoice.period, Unit.property_id, func.sum(InvoiceLine.amount))
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .where(Invoice.status.in_(("open", "closed")), InvoiceLine.category != "deposit",
               Invoice.period >= first, Invoice.period <= last)
        .group_by(Invoice.period, Unit.property_id)
    )
    return {(p.replace(day=1), pid): money(v) for p, pid, v in db.execute(stmt)}


def collected_by_month(db: Session, first: date, last: date) -> dict[tuple[date, int], Decimal]:
    """(month, property_id) → matched payments received in that Nairobi month."""
    month = func.date_trunc("month", func.timezone(clock.TZ.key, Payment.paid_at))
    stmt = (
        select(month, Unit.property_id, func.sum(Payment.amount))
        .join(Tenancy, Tenancy.id == Payment.tenancy_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .where(Payment.status == "matched", Payment.paid_at >= _local(first),
               Payment.paid_at < _local(add_months(last, 1)))
        .group_by(month, Unit.property_id)
    )
    return {(m.date(), pid): money(v) for m, pid, v in db.execute(stmt)}


def _sum_month(data: dict[tuple[date, int], Decimal], m: date) -> Decimal:
    return sum((v for (mm, _), v in data.items() if mm == m), ZERO)


def balances(db: Session, *conds) -> dict[int, Decimal]:
    """tenancy_id → ledger balance, for tenancies matching `conds`."""
    stmt = (select(LedgerEntry.tenancy_id, func.sum(LedgerEntry.amount))
            .join(Tenancy, Tenancy.id == LedgerEntry.tenancy_id).where(*conds)
            .group_by(LedgerEntry.tenancy_id))
    return {t: money(v) for t, v in db.execute(stmt)}


def occupancy(db: Session) -> list[dict]:
    """Per active property: active units, occupied (active tenancy), vacant, rate (%)."""
    occupied = (select(Tenancy.unit_id).where(Tenancy.status == "active")).subquery()
    stmt = (
        select(Property.id, Property.name, func.count(Unit.id),
               func.count(occupied.c.unit_id))
        .outerjoin(Unit, and_(Unit.property_id == Property.id, Unit.is_active))
        .outerjoin(occupied, occupied.c.unit_id == Unit.id)
        .where(Property.is_active)
        .group_by(Property.id, Property.name).order_by(func.lower(Property.name), Property.id)
    )
    out = []
    for pid, name, total, occ in db.execute(stmt):
        rate = money(Decimal(occ) * 100 / total) if total else ZERO
        out.append({"property_id": pid, "property_name": name, "total_units": total,
                    "occupied": occ, "vacant": total - occ, "occupancy_rate": rate})
    return out


def next_billing_date(today: date, billing_day: int) -> date:
    """The next billing day on or after today (clamped to the month's length)."""
    for m in (today.replace(day=1), add_months(today, 1)):
        d = m.replace(day=min(billing_day, calendar.monthrange(m.year, m.month)[1]))
        if d >= today:
            return d
    raise AssertionError("unreachable")


def _collected_between(db: Session, first: date, last: date) -> Decimal:
    """Matched payments with paid_at on Nairobi dates first..last inclusive."""
    total = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == "matched", Payment.paid_at >= _local(first),
               Payment.paid_at < _local(last + timedelta(days=1))))
    return money(total)


def collected_trend(db: Session, today: date) -> dict:
    """This month to date vs the previous month up to the same day-of-month (clamped)."""
    this_first = today.replace(day=1)
    prev_first = add_months(this_first, -1)
    prev_day = min(today.day, calendar.monthrange(prev_first.year, prev_first.month)[1])
    this = _collected_between(db, this_first, today)
    last = _collected_between(db, prev_first, prev_first.replace(day=prev_day))
    pct = None
    if last:
        pct = int(((this - last) * 100 / last).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {"this_month_to_date": this, "last_month_same_period": last, "change_pct": pct}


def dashboard(db: Session, *, billing_day: int, months_back: int = 6) -> dict:
    """Dashboard figures.

    - billed_this_month / collections_by_month.billed: new charges (lines, deposits excluded)
      of issued (open/closed) invoices grouped by invoice `period` — the Dec run issued on
      27 Nov counts in December;
    - collected_this_month / collections_by_month.collected: all matched payments whose
      paid_at falls in that Nairobi month (unmatched and reversed excluded);
    - arrears_total: non-deposit arrears of active tenancies by the same allocation as the
      arrears report (`age_entries`), so the two agree;
    - unmatched_payments: count and amount of suspense payments;
    - next_billing_date: the next company billing day on or after today.
    """
    today = clock.today()
    this_month = today.replace(day=1)
    first = add_months(this_month, -(months_back - 1))
    billed = billed_by_month(db, first, this_month)
    collected = collected_by_month(db, first, this_month)
    occ = occupancy(db)
    unmatched = db.execute(
        select(func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == "unmatched")
    ).one()
    return {
        "collected_this_month": _sum_month(collected, this_month),
        "billed_this_month": _sum_month(billed, this_month),
        "arrears_total": arrears_total(db),
        "occupancy": {"occupied": sum(p["occupied"] for p in occ),
                      "total": sum(p["total_units"] for p in occ)},
        "unmatched_payments": {"count": unmatched[0], "amount": money(unmatched[1])},
        "next_billing_date": next_billing_date(today, billing_day),
        "collected_trend": collected_trend(db, today),
        "collections_by_month": [
            {"month": m, "billed": _sum_month(billed, m), "collected": _sum_month(collected, m)}
            for m in months(first, this_month)],
    }


def collections(db: Session, first: date, last: date) -> list[dict]:
    """Month × property grid (months first..last, every property that is active or has
    figures in the range): billed and collected."""
    first, last = first.replace(day=1), last.replace(day=1)
    billed = billed_by_month(db, first, last)
    collected = collected_by_month(db, first, last)
    with_data = {pid for _, pid in (*billed, *collected)}
    props = db.execute(
        select(Property.id, Property.name).where(or_(Property.is_active,
                                                     Property.id.in_(with_data)))
        .order_by(func.lower(Property.name), Property.id)
    ).all()
    return [{"month": m, "property_id": pid, "property_name": name,
             "billed": billed.get((m, pid), ZERO), "collected": collected.get((m, pid), ZERO)}
            for m in months(first, last) for pid, name in props]


@dataclass
class Aging:
    deposit_outstanding: Decimal = ZERO
    buckets: dict[str, Decimal] = field(default_factory=lambda: dict.fromkeys(BUCKETS, ZERO))


def _bucket(age_days: int) -> str:
    return ("days_0_30" if age_days <= 30 else "days_31_60" if age_days <= 60 else
            "days_61_90" if age_days <= 90 else "days_90_plus")


def _is_deposit_application(category: str, amount: Decimal) -> bool:
    """The apply-deposit adjustment, or a final invoice's negative "Deposit applied" line."""
    return amount < 0 and category in ("deposit_applied", "deposit")


def age_entries(entries: list[tuple[date, str, Decimal]], today: date) -> Aging:
    """Age one tenancy's balance by oldest-debit-first (FIFO) allocation.

    `entries` are the tenancy's ledger entries as (entry_date, category, amount), ordered by
    (entry_date, id), already without (see `_aging_entries`):
    - the entries of void invoices (its charges and their reversing adjustments cancel out);
    - the entries of reversed payments: the payment and its `payment_reversal` adjustment
      cancel out, so a bounced cheque leaves the original charge unpaid at its original age
      instead of creating new debt dated on the reversal.
    - `deposit_held` entries (a deposit held before TenMS, imported: +X and −X that cancel
      out); otherwise their −X would count as a credit against rent arrears.

    1. Debits are the positive entries (charges incl. deposit charges, refunds, opening
       balances); credits are the negative ones.
    2. The total of the ordinary credits (payments, credit lines, other adjustments) is
       applied to the debits oldest first by entry_date, whatever the date of each credit.
       Debits of the same date: deposit charges first, so a payment covers the deposit before
       that date's rent — the same assumption as `billing.service.deposit_held`.
    3. Deposit applications (the 'deposit_applied' adjustment and negative 'deposit' lines
       of final invoices) then cover the deposit still unpaid first; any remainder covers the
       other debits, oldest first.
    4. What remains unpaid of each non-deposit debit goes in the bucket of its age, measured
       from its entry_date to `today`: 0–30, 31–60, 61–90, 90+ days. The deposit not yet
       covered is `deposit_outstanding`, reported separately (not arrears).

    With a non-negative balance, sum(buckets) + deposit_outstanding = balance. A tenancy in
    credit has nothing outstanding.
    """
    # [entry_date, is_deposit, unpaid]; stable sort keeps the id order within a date
    debits = sorted(([on, c == "deposit", a] for on, c, a in entries if a > 0),
                    key=lambda d: (d[0], not d[1]))
    applications = -sum((a for _, c, a in entries if _is_deposit_application(c, a)), ZERO)
    credit = -sum((a for _, c, a in entries
                   if a < 0 and not _is_deposit_application(c, a)), ZERO)

    def cover(pool: Decimal, deposit: bool | None) -> Decimal:
        for d in debits:
            if pool <= 0:
                break
            if deposit is None or d[1] == deposit:
                take = min(pool, d[2])
                d[2] -= take
                pool -= take
        return pool

    cover(credit, None)
    cover(cover(applications, True), False)
    out = Aging()
    for on, is_deposit, unpaid in debits:
        if is_deposit:
            out.deposit_outstanding += unpaid
        elif unpaid > 0:
            out.buckets[_bucket((today - on).days)] += unpaid
    return out


def _aging_entries(db: Session, tenancy_ids) -> dict[int, list]:
    """tenancy_id → ledger entries for `age_entries` (void invoices, reversed payments and
    imported deposit-held pairs dropped; each cancels out, so the balance is unchanged)."""
    void_ids = select(Invoice.id).where(Invoice.status == "void")
    reversed_ids = select(Payment.id).where(Payment.status == "reversed")
    entries: dict[int, list] = defaultdict(list)
    for tid, on, cat, amount in db.execute(
        select(LedgerEntry.tenancy_id, LedgerEntry.entry_date, LedgerEntry.category,
               LedgerEntry.amount)
        .where(LedgerEntry.tenancy_id.in_(tenancy_ids), LedgerEntry.entry_type != "deposit_held",
               or_(LedgerEntry.invoice_id.is_(None), LedgerEntry.invoice_id.not_in(void_ids)),
               or_(LedgerEntry.payment_id.is_(None),
                   LedgerEntry.payment_id.not_in(reversed_ids)))
        .order_by(LedgerEntry.tenancy_id, LedgerEntry.entry_date, LedgerEntry.id)
    ):
        entries[tid].append((on, cat, amount))
    return entries


def aging(db: Session, *conds) -> dict[int, tuple[Decimal, Aging]]:
    """tenancy_id → (balance, Aging) for tenancies matching `conds` that owe money."""
    owing = {t: b for t, b in balances(db, *conds).items() if b > 0}
    if not owing:
        return {}
    today = clock.today()
    entries = _aging_entries(db, list(owing))
    return {t: (b, age_entries(entries[t], today)) for t, b in owing.items()}


def arrears_total(db: Session) -> Decimal:
    """Non-deposit arrears of active tenancies (the arrears report's buckets, summed)."""
    return sum((sum(a.buckets.values(), ZERO)
                for _, a in aging(db, Tenancy.status == "active").values()), ZERO)


def arrears(db: Session) -> list[dict]:
    """Tenancies (active or ended) with a positive balance, highest first, with aging."""
    aged = aging(db)
    if not aged:
        return []
    rows = db.execute(
        select(Tenancy, Tenant, Unit, Property)
        .join(Tenant, Tenant.id == Tenancy.tenant_id).join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id).where(Tenancy.id.in_(list(aged)))
    ).all()
    out = []
    for ty, tn, u, p in rows:
        balance, ag = aged[ty.id]
        out.append({
            "tenancy_id": ty.id, "tenant_id": tn.id, "tenant_name": tn.full_name,
            "account_number": ty.account_number, "tenancy_status": ty.status,
            "unit_id": u.id, "unit_label": u.label, "property_id": p.id,
            "property_name": p.name, "balance": balance, **ag.buckets,
            "deposit_outstanding": ag.deposit_outstanding,
        })
    out.sort(key=lambda r: (-r["balance"], r["tenant_name"].lower(), r["tenancy_id"]))
    return out
