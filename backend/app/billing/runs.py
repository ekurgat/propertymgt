"""Monthly billing runs (spec §8.1): generate draft invoices for a period, then issue them.

Kept out of the router so a scheduled billing-day job can call the same functions.
"""

import calendar
from datetime import UTC, date, datetime

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.billing import service
from app.billing.service import LineSpec, money
from app.config import get_settings
from app.emailer import EmailSender
from app.errors import DomainError
from app.models import (
    BillingRun,
    Company,
    Invoice,
    MeterReading,
    Property,
    Tenancy,
    TenancyCharge,
    Tenant,
    Unit,
)
from app.readings.service import fmt_reading, last_billed_reading


def default_period(today: date) -> date:
    """First day of the month after `today`."""
    return date(today.year + (today.month == 12), today.month % 12 + 1, 1)


def due_date(period: date, due_day: int) -> date:
    """`due_day` of the period's month (clamped to the month's last day)."""
    dim = calendar.monthrange(period.year, period.month)[1]
    return period.replace(day=min(due_day, dim))


def water_line(db: Session, tenancy: Tenancy, *, rate, today: date) -> LineSpec | None:
    """The water line of a monthly invoice, or None when the unit has no meter readings.

    current  = the unit's latest reading dated on or before `today`;
    previous = where this tenancy was last billed up to (latest non-void water line's
               `curr_*`), else its opening reading, else the unit's reading before current.
    Water = (current − previous) × rate. Flags (in `meta.flags`, amount 0):
    - no_reading: no reading newer than the previous one;
    - no_previous_reading: nothing to measure from (current becomes the baseline);
    - lower_than_previous: current < previous (e.g. replaced meter; staff adjust the line).
    `meta.reading_id` references current, which marks it billed.
    """
    has_readings = db.scalar(
        select(exists().where(MeterReading.unit_id == tenancy.unit_id))
    )
    if not has_readings:
        return None
    curr = db.scalars(
        select(MeterReading)
        .where(MeterReading.unit_id == tenancy.unit_id, MeterReading.reading_date <= today)
        .order_by(MeterReading.reading_date.desc())
    ).first()
    base = last_billed_reading(db, tenancy)
    if curr is None or (base is not None and curr.reading_date <= base.on):
        meta = {"flags": ["no_reading"]}
        if base is not None:
            meta |= {"prev_value": str(base.value), "prev_date": base.on.isoformat()}
        return LineSpec("water", "Water (no new meter reading)", money(0), quantity=money(0),
                        rate=rate, meta=meta)
    if base is None:
        prior = db.scalars(
            select(MeterReading)
            .where(MeterReading.unit_id == tenancy.unit_id,
                   MeterReading.reading_date < curr.reading_date)
            .order_by(MeterReading.reading_date.desc())
        ).first()
        if prior is not None:
            base_value, base_on = prior.value, prior.reading_date
        else:
            base_value, base_on = None, None
    else:
        base_value, base_on = base.value, base.on
    meta = {
        "prev_value": None if base_value is None else str(base_value),
        "prev_date": None if base_on is None else base_on.isoformat(),
        "curr_value": str(curr.value), "curr_date": curr.reading_date.isoformat(),
        "reading_id": curr.id,
    }
    if base_value is None:
        meta["flags"] = ["no_previous_reading"]
        return LineSpec("water", f"Water (first reading: {fmt_reading(curr.value)})", money(0),
                        quantity=money(0), rate=rate, meta=meta)
    qty = curr.value - base_value
    if qty < 0:
        meta["flags"] = ["lower_than_previous"]
        return LineSpec(
            "water",
            f"Water (Prev: {fmt_reading(base_value)}, Curr: {fmt_reading(curr.value)}) "
            "reading lower than previous", money(0), quantity=money(0), rate=rate, meta=meta)
    return LineSpec(
        "water",
        f"Water (Prev: {fmt_reading(base_value)}, Curr: {fmt_reading(curr.value)}) "
        f"{fmt_reading(qty)} m³ @ {rate:.2f} KSh/m³",
        money(qty * rate), quantity=qty, rate=rate, meta=meta)


def create_run(db: Session, *, company_id: int, period: date,
               actor_user_id: int | None) -> BillingRun:
    """Create a draft run for `period` (1st of a month) with one draft monthly invoice per
    active tenancy that started before the period and has no (non-void) invoice for it yet.
    Lines: rent, each recurring charge, water. 409 run_exists."""
    if period.day != 1:
        raise DomainError(422, "invalid_period")
    if db.scalar(select(BillingRun.id).where(BillingRun.period == period)) is not None:
        raise DomainError(409, "run_exists")
    run = BillingRun(company_id=company_id, period=period, status="draft",
                     created_by=actor_user_id)
    db.add(run)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as e:  # concurrent creation of the same period
        raise DomainError(409, "run_exists") from e

    company = db.get(Company, company_id)
    today = clock.today()
    label = period.strftime("%B %Y")
    has_invoice = exists().where(Invoice.tenancy_id == Tenancy.id, Invoice.period == period,
                                 Invoice.status != "void")
    rows = db.execute(
        select(Tenancy, Property)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .where(Tenancy.status == "active", Tenancy.start_date < period, ~has_invoice)
        .order_by(Tenancy.id)
    ).all()
    for tenancy, prop in rows:
        rate = (prop.water_rate_override if prop.water_rate_override is not None
                else company.water_rate)
        lines = [LineSpec("rent", f"Rent {label}", tenancy.monthly_rent)]
        water = water_line(db, tenancy, rate=rate, today=today)
        if water is not None:
            lines.append(water)
        for c in db.scalars(select(TenancyCharge).where(TenancyCharge.tenancy_id == tenancy.id)
                            .order_by(TenancyCharge.id)):
            lines.append(LineSpec(c.category, f"{c.name} {label}", c.amount))
        service.create_invoice(db, tenancy, kind="monthly", period=period, lines=lines,
                               due_on=due_date(period, company.due_day),
                               billing_run_id=run.id)
    write_audit(db, company_id=company_id, actor_user_id=actor_user_id,
                action="billing_run.created", entity_type="billing_run", entity_id=run.id,
                data={"period": period.isoformat(), "invoices": len(rows)})
    return run


def issue_run(db: Session, run: BillingRun, *, actor_user_id: int | None,
              sender: EmailSender) -> list[Invoice]:
    """Issue every draft invoice of the run (service.issue_invoice), mark the run issued, and
    email each tenant that has an email. Locks the run, then all its tenancies in id order
    (the service's lock order), before issuing anything. 409 run_issued."""
    db.refresh(run, with_for_update=True)
    if run.status != "draft":
        raise DomainError(409, "run_issued")
    drafts = db.scalars(
        select(Invoice).where(Invoice.billing_run_id == run.id, Invoice.status == "draft")
        .order_by(Invoice.tenancy_id, Invoice.id)
    ).all()
    service.lock_tenancies(db, sorted({i.tenancy_id for i in drafts}))
    for inv in drafts:
        service.issue_invoice(db, inv, actor_user_id=actor_user_id)
    run.status, run.issued_at, run.issued_by = "issued", datetime.now(UTC), actor_user_id
    db.flush()
    write_audit(db, company_id=run.company_id, actor_user_id=actor_user_id,
                action="billing_run.issued", entity_type="billing_run", entity_id=run.id,
                data={"period": run.period.isoformat(), "invoice_ids": [i.id for i in drafts]})
    _notify(db, run, drafts, sender)
    return list(drafts)


def _notify(db: Session, run: BillingRun, invoices: list[Invoice], sender: EmailSender) -> None:
    company = db.get(Company, run.company_id)
    link = f"{get_settings().frontend_base_url}/portal/invoices"
    for inv in invoices:
        tenant = db.scalar(select(Tenant).join(Tenancy, Tenancy.tenant_id == Tenant.id)
                           .where(Tenancy.id == inv.tenancy_id))
        if tenant is None or not tenant.email:
            continue
        tot = service.invoice_totals(db, inv)
        due = f"{inv.due_on:%d %b %Y}" if inv.due_on else "-"
        sender.send(
            tenant.email,
            f"Invoice {inv.number} issued",
            f"Dear {tenant.full_name},\n\n"
            f"{company.name} has issued invoice {inv.number} for {run.period:%B %Y}.\n"
            f"Amount due: KSh {tot.balance_due:,.2f} (due {due}).\n\n"
            f"View and download it in your tenant portal: {link}\n",
        )
