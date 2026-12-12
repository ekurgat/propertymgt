"""Dashboard and report figures. Read-only; runs under the caller's RLS context.

Definitions (shared by the dashboard and the reports):
- billed in a month = lines of issued (open/closed) invoices whose `period` is that month,
  excluding deposit lines (new charges only, never B/F; void and draft invoices excluded),
  plus late-rent penalties not waived (a voided invoice's penalty is waived with it), each
  in the month of its charge entry (the invoice's due day + 1), whenever it was charged;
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
from app.models import (
    Invoice,
    InvoiceLine,
    LatePenalty,
    LedgerEntry,
    Payment,
    Property,
    Tenancy,
    TenancyCharge,
    Tenant,
    Unit,
)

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
    """(month, property_id) → billed (see module docstring) for the months of first..last:
    invoice lines by invoice period, plus unwaived late penalties by the month of their
    charge entry's entry_date."""
    first, last = first.replace(day=1), last.replace(day=1)
    stmt = (
        select(Invoice.period, Unit.property_id, func.sum(InvoiceLine.amount))
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .where(Invoice.status.in_(("open", "closed")), InvoiceLine.category != "deposit",
               Invoice.period >= first, Invoice.period <= last)
        .group_by(Invoice.period, Unit.property_id)
    )
    out = {(p.replace(day=1), pid): money(v) for p, pid, v in db.execute(stmt)}
    month = func.date_trunc("month", LedgerEntry.entry_date)
    pen = (
        select(month, Unit.property_id, func.sum(LatePenalty.amount))
        .join(LedgerEntry, LedgerEntry.id == LatePenalty.ledger_entry_id)
        .join(Tenancy, Tenancy.id == LatePenalty.tenancy_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .where(LatePenalty.waived_at.is_(None), LedgerEntry.entry_date >= first,
               LedgerEntry.entry_date < add_months(last, 1))
        .group_by(month, Unit.property_id)
    )
    for m, pid, v in db.execute(pen):
        key = (m.date() if isinstance(m, datetime) else m, pid)
        out[key] = out.get(key, ZERO) + money(v)
    return out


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


def _sum_month(data: dict[tuple[date, int], Decimal], m: date,
               property_id: int | None = None) -> Decimal:
    """The month's figure across properties, or for one property."""
    return sum((v for (mm, pid), v in data.items()
                if mm == m and (property_id is None or pid == property_id)), ZERO)


def _in_property(property_id: int):
    """Subquery: ids of the tenancies (active or ended) in a property's units."""
    return (select(Tenancy.id).join(Unit, Unit.id == Tenancy.unit_id)
            .where(Unit.property_id == property_id))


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


def _collected_between(db: Session, first: date, last: date,
                       property_id: int | None = None) -> Decimal:
    """Matched payments with paid_at on Nairobi dates first..last inclusive."""
    stmt = (select(func.coalesce(func.sum(Payment.amount), 0))
            .where(Payment.status == "matched", Payment.paid_at >= _local(first),
                   Payment.paid_at < _local(last + timedelta(days=1))))
    if property_id is not None:
        stmt = stmt.where(Payment.tenancy_id.in_(_in_property(property_id)))
    return money(db.scalar(stmt))


def collected_trend(db: Session, today: date, property_id: int | None = None) -> dict:
    """This month to date vs the previous month up to the same day-of-month (clamped)."""
    this_first = today.replace(day=1)
    prev_first = add_months(this_first, -1)
    prev_day = min(today.day, calendar.monthrange(prev_first.year, prev_first.month)[1])
    this = _collected_between(db, this_first, today, property_id)
    last = _collected_between(db, prev_first, prev_first.replace(day=prev_day), property_id)
    pct = None
    if last:
        pct = int(((this - last) * 100 / last).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {"this_month_to_date": this, "last_month_same_period": last, "change_pct": pct}


def dashboard(db: Session, *, billing_day: int, months_back: int = 6,
              property_id: int | None = None) -> dict:
    """Dashboard figures, for the whole company or (with `property_id`) one property.
    Suspense payments belong to no property and the billing day is the company's, so
    unmatched_payments and next_billing_date are company-wide in both views.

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
    occ = [p for p in occupancy(db) if property_id is None or p["property_id"] == property_id]
    unmatched = db.execute(
        select(func.count(), func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.status == "unmatched")
    ).one()
    return {
        "collected_this_month": _sum_month(collected, this_month, property_id),
        "billed_this_month": _sum_month(billed, this_month, property_id),
        "arrears_total": arrears_total(db, property_id),
        "occupancy": {"occupied": sum(p["occupied"] for p in occ),
                      "total": sum(p["total_units"] for p in occ)},
        "unmatched_payments": {"count": unmatched[0], "amount": money(unmatched[1])},
        "next_billing_date": next_billing_date(today, billing_day),
        "collected_trend": collected_trend(db, today, property_id),
        "collections_by_month": [
            {"month": m, "billed": _sum_month(billed, m, property_id),
             "collected": _sum_month(collected, m, property_id)}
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


def arrears_total(db: Session, property_id: int | None = None) -> Decimal:
    """Non-deposit arrears of active tenancies (the arrears report's buckets, summed),
    company-wide or for one property."""
    conds = [Tenancy.status == "active"]
    if property_id is not None:
        conds.append(Tenancy.id.in_(_in_property(property_id)))
    return sum((sum(a.buckets.values(), ZERO) for _, a in aging(db, *conds).values()), ZERO)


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


# ------------------------------------------------------------------ more reports (R1.x)

def percent(part, whole) -> Decimal | None:
    return money(Decimal(part) * 100 / whole) if whole else None


def tenant_register(db: Session, status: str = "active") -> list[dict]:
    """One row per tenancy, plus one row (tenancy fields null, status "none") per tenant with
    no tenancy at all (only when status is "all"). `status`: active | ended | all.
    balance = the tenancy's ledger balance (0.00 without a tenancy). Sorted by property name,
    unit label, tenant name (rows without a tenancy last)."""
    stmt = (
        select(Tenant, Tenancy, Unit, Property)
        .outerjoin(Tenancy, Tenancy.tenant_id == Tenant.id)
        .outerjoin(Unit, Unit.id == Tenancy.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
    )
    if status in ("active", "ended"):
        stmt = stmt.where(Tenancy.status == status)
    bal = balances(db)
    out = []
    for tn, ty, u, p in db.execute(stmt):
        out.append({
            "tenant_id": tn.id, "tenant_name": tn.full_name, "phone": tn.phone,
            "email": tn.email, "id_number": tn.id_number,
            "vehicles": "; ".join(f"{v['reg_number']} ({v['color']})" for v in (tn.vehicles or [])),
            "tenancy_id": ty and ty.id, "account_number": ty and ty.account_number,
            "property_id": p and p.id, "property_name": p and p.name,
            "unit_id": u and u.id, "unit_label": u and u.label,
            "start_date": ty and ty.start_date, "end_date": ty and ty.end_date,
            "monthly_rent": ty and ty.monthly_rent, "deposit_amount": ty and ty.deposit_amount,
            "status": ty.status if ty else "none",
            "balance": bal.get(ty.id, ZERO) if ty else ZERO,
        })
    out.sort(key=lambda r: (r["property_name"] is None, (r["property_name"] or "").lower(),
                            (r["unit_label"] or "").lower(), r["tenant_name"].lower(),
                            r["tenancy_id"] or 0))
    return out


def rent_roll(db: Session, property_id: int | None = None) -> list[dict]:
    """One row per active unit of an active property (vacant included), with the active
    tenancy's rent, recurring charges (`tenancy_charges`), expected_monthly = rent + charges
    and balance; a vacant unit has zeros there and its default_rent as the asking rent."""
    stmt = (
        select(Unit, Property, Tenancy, Tenant)
        .join(Property, Property.id == Unit.property_id)
        .outerjoin(Tenancy, and_(Tenancy.unit_id == Unit.id, Tenancy.status == "active"))
        .outerjoin(Tenant, Tenant.id == Tenancy.tenant_id)
        .where(Unit.is_active, Property.is_active)
    )
    if property_id is not None:
        stmt = stmt.where(Property.id == property_id)
    rows = db.execute(stmt).all()
    tids = [ty.id for _, _, ty, _ in rows if ty is not None]
    charges: dict[int, Decimal] = {}
    if tids:
        charges = {t: money(v) for t, v in db.execute(
            select(TenancyCharge.tenancy_id, func.sum(TenancyCharge.amount))
            .where(TenancyCharge.tenancy_id.in_(tids)).group_by(TenancyCharge.tenancy_id))}
    bal = balances(db, Tenancy.id.in_(tids)) if tids else {}
    out = []
    for u, p, ty, tn in rows:
        rent = ty.monthly_rent if ty else ZERO
        extra = charges.get(ty.id, ZERO) if ty else ZERO
        out.append({
            "property_id": p.id, "property_name": p.name, "unit_id": u.id,
            "unit_label": u.label, "unit_type": u.unit_type, "occupied": ty is not None,
            "tenant_id": tn and tn.id, "tenant_name": tn and tn.full_name,
            "account_number": ty and ty.account_number, "start_date": ty and ty.start_date,
            "monthly_rent": rent, "recurring_charges": extra, "expected_monthly": rent + extra,
            "default_rent": u.default_rent,
            "balance": bal.get(ty.id, ZERO) if ty else ZERO,
        })
    out.sort(key=lambda r: (r["property_name"].lower(), r["property_id"],
                            r["unit_label"].lower(), r["unit_id"]))
    return out


DEPOSIT_TOTALS = ("deposit_required", "deposit_paid", "deposit_outstanding", "deposit_applied",
                  "deposit_refunded", "deposit_held")


def deposits(db: Session, status: str = "all") -> list[dict]:
    """Security deposits: one row per tenancy with deposit_amount > 0 or any deposit ledger
    activity ('deposit' / 'deposit_applied' entries or imported `deposit_held` entries).
    `status`: active | ended | all.

    Derivation (entries of void invoices are ignored throughout):
    - deposit_required = tenancy.deposit_amount;
    - deposit_outstanding = the unpaid deposit exactly as the arrears report shows it
      (`age_entries`: payments cover the oldest debits first, a deposit before the same day's
      rent; deposit applications then cover unpaid deposit first);
    - deposit_paid = max(0, deposit charged − deposit unpaid by payments alone) + imported,
      where "unpaid by payments alone" is the same allocation without the deposit
      applications (applying a deposit is not paying it), deposit charged = positive
      'deposit' charges, imported = the +X of `deposit_held` entries (a deposit paid before
      TenMS). Normally deposit_paid + deposit_outstanding = deposit_required; they differ
      only when a deposit that was never fully paid is applied at move-out;
    - refunds R = all `refund` entries, applications A = −('deposit_applied' adjustments +
      negative 'deposit' lines of final invoices) — the same inputs as
      `billing.service.deposit_held`, so held agrees with the tenant page whenever payments
      cover the deposit;
    - deposit_refunded = min(R, deposit_paid);
    - deposit_applied = min(A, deposit_paid − deposit_refunded): at move-out the whole deposit
      held is applied and any excess credit refunded, so the refunded part is reported as
      refunded and only the rest as applied against the final bill;
    - deposit_held = deposit_paid − deposit_applied − deposit_refunded (never negative).
    """
    deposit_rows = select(LedgerEntry.tenancy_id).where(or_(
        LedgerEntry.category.in_(("deposit", "deposit_applied")),
        LedgerEntry.entry_type == "deposit_held"))
    stmt = (
        select(Tenancy, Tenant, Unit, Property)
        .join(Tenant, Tenant.id == Tenancy.tenant_id).join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .where(or_(Tenancy.deposit_amount > 0, Tenancy.id.in_(deposit_rows)))
    )
    if status in ("active", "ended"):
        stmt = stmt.where(Tenancy.status == status)
    rows = db.execute(stmt).all()
    if not rows:
        return []
    tids = [ty.id for ty, *_ in rows]
    void_ids = select(Invoice.id).where(Invoice.status == "void")
    sums: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for tid, etype, cat, amount in db.execute(
        select(LedgerEntry.tenancy_id, LedgerEntry.entry_type, LedgerEntry.category,
               LedgerEntry.amount)
        .where(LedgerEntry.tenancy_id.in_(tids),
               or_(LedgerEntry.invoice_id.is_(None), LedgerEntry.invoice_id.not_in(void_ids)))
    ):
        s = sums[tid]
        if etype == "charge" and cat == "deposit" and amount > 0:
            s["charged"] += amount
        elif etype == "deposit_held" and amount > 0:
            s["imported"] += amount
        elif etype == "refund":
            s["refunded"] += amount
        if _is_deposit_application(cat, amount) and etype in ("adjustment", "charge"):
            s["applied"] -= amount
    today = clock.today()
    entries = _aging_entries(db, tids)
    out = []
    for ty, tn, u, p in rows:
        s = sums[ty.id]
        mine = entries[ty.id]
        outstanding = age_entries(mine, today).deposit_outstanding
        by_payments = age_entries([e for e in mine if not _is_deposit_application(e[1], e[2])],
                                  today).deposit_outstanding
        paid = max(ZERO, s["charged"] - by_payments) + s["imported"]
        refunded = min(s["refunded"], paid)
        applied = min(s["applied"], paid - refunded)
        out.append({
            "tenancy_id": ty.id, "tenant_id": tn.id, "tenant_name": tn.full_name,
            "account_number": ty.account_number, "property_id": p.id,
            "property_name": p.name, "unit_label": u.label, "status": ty.status,
            "deposit_required": money(ty.deposit_amount), "deposit_paid": money(paid),
            "deposit_outstanding": money(outstanding), "deposit_applied": money(applied),
            "deposit_refunded": money(refunded),
            "deposit_held": money(max(ZERO, paid - applied - refunded)),
        })
    out.sort(key=lambda r: (r["property_name"].lower(), r["unit_label"].lower(),
                            r["tenant_name"].lower(), r["tenancy_id"]))
    return out


def executive(db: Session, *, open_maintenance: int, urgent_maintenance: int,
              property_id: int | None = None) -> dict:
    """Executive summary as at today, for the company or (with `property_id`) one property;
    the caller passes maintenance counts for the same scope. Portfolio figures reuse the other reports: occupancy
    (active units of active properties), rent roll (expected_monthly), dashboard month figures
    (billed/collected this month; collection_rate = collected / billed %, null when nothing
    was billed), arrears of active tenancies (`aging`, deposit excluded; arrears_90_plus = its
    90+ bucket), deposits_held = the deposits report's held total (active and ended
    tenancies). Per property: the same figures for that property."""
    today = clock.today()
    this_month = today.replace(day=1)
    first = add_months(this_month, -5)
    billed = billed_by_month(db, first, this_month)
    collected = collected_by_month(db, first, this_month)
    occ = [p for p in occupancy(db) if property_id in (None, p["property_id"])]
    roll = rent_roll(db, property_id)
    scope = [] if property_id is None else [Tenancy.id.in_(_in_property(property_id))]
    aged = aging(db, Tenancy.status == "active", *scope)
    arrears_by_tenancy = {t: sum(a.buckets.values(), ZERO) for t, (_, a) in aged.items()}
    prop_of = dict(db.execute(select(Tenancy.id, Unit.property_id)
                              .join(Unit, Unit.id == Tenancy.unit_id)
                              .where(Tenancy.id.in_(list(aged)))).all()) if aged else {}
    arrears_by_prop: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for t, v in arrears_by_tenancy.items():
        arrears_by_prop[prop_of[t]] += v
    expected_by_prop: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for r in roll:
        expected_by_prop[r["property_id"]] += r["expected_monthly"]
    properties = [{
        "property_id": p["property_id"], "property_name": p["property_name"],
        "units": p["total_units"], "occupied": p["occupied"],
        "occupancy_rate": p["occupancy_rate"],
        "expected_monthly": expected_by_prop[p["property_id"]],
        "billed_this_month": billed.get((this_month, p["property_id"]), ZERO),
        "collected_this_month": collected.get((this_month, p["property_id"]), ZERO),
        "arrears": arrears_by_prop[p["property_id"]],
    } for p in occ]
    units = sum(p["total_units"] for p in occ)
    occupied = sum(p["occupied"] for p in occ)
    billed_now = _sum_month(billed, this_month, property_id)
    collected_now = _sum_month(collected, this_month, property_id)
    return {
        "as_at": today,
        "portfolio": {
            "properties": len(occ), "units": units, "occupied": occupied,
            "vacant": units - occupied, "occupancy_rate": percent(occupied, units) or ZERO,
            "expected_monthly": sum((r["expected_monthly"] for r in roll), ZERO),
            "billed_this_month": billed_now, "collected_this_month": collected_now,
            "collection_rate": percent(collected_now, billed_now),
            "arrears_total": sum(arrears_by_tenancy.values(), ZERO),
            "arrears_90_plus": sum((a.buckets["days_90_plus"] for _, a in aged.values()), ZERO),
            "deposits_held": sum((d["deposit_held"] for d in deposits(db)
                                  if property_id in (None, d["property_id"])), ZERO),
            "open_maintenance": open_maintenance, "urgent_maintenance": urgent_maintenance,
        },
        "properties": properties,
        "collections_by_month": [
            {"month": m, "billed": _sum_month(billed, m, property_id),
             "collected": _sum_month(collected, m, property_id)}
            for m in months(first, this_month)],
    }
