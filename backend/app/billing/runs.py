"""Monthly billing runs (spec §8.1): generate draft invoices for a period, then issue them.

Kept out of the router so a scheduled billing-day job can call the same functions.
"""

import calendar
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import exists, func, or_, select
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
    InvoiceLine,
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


def water_rate(db: Session, tenancy: Tenancy) -> Decimal:
    """Property override, else the company default."""
    prop = db.scalar(select(Property).join(Unit, Unit.property_id == Property.id)
                     .where(Unit.id == tenancy.unit_id))
    if prop.water_rate_override is not None:
        return prop.water_rate_override
    return db.get(Company, tenancy.company_id).water_rate


def water_line(db: Session, tenancy: Tenancy, *, rate, today: date,
               exclude_invoice_id: int | None = None) -> LineSpec | None:
    """The water line of a monthly invoice, or None when the unit has no meter readings.

    current  = the unit's latest reading dated on or before `today`;
    previous = where this tenancy was last billed up to (latest non-void water line's
               `curr_*`), else its opening reading, else the unit's reading before current.
    Water = (current − previous) × rate. Flags (in `meta.flags`, amount 0):
    - no_reading: no reading newer than the previous one;
    - no_previous_reading: nothing to measure from (current becomes the baseline);
    - lower_than_previous: current < previous (e.g. replaced meter; staff adjust the line).
    `meta.reading_id` references current, which marks it billed once issued.
    `exclude_invoice_id`: the draft being recomputed (its own line is not "last billed").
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
    base = last_billed_reading(db, tenancy, exclude_invoice_id)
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


def _unbilled_conds(period: date) -> tuple:
    """Conditions on Tenancy: active, started before `period`, and not billed through it —
    no non-void invoice (draft included) covers it (`covers_through >= period`: its monthly
    invoice, or a backdated move-in that included it), and an imported tenancy's opening
    balance does not already cover it (`billed_through >= period`)."""
    has_invoice = exists().where(Invoice.tenancy_id == Tenancy.id, Invoice.status != "void",
                                 Invoice.covers_through >= period)
    not_billed = or_(Tenancy.billed_through.is_(None), Tenancy.billed_through < period)
    return (Tenancy.status == "active", Tenancy.start_date < period, ~has_invoice, not_billed)


def _unbilled_ids(db: Session, period: date) -> list[int]:
    """Ids of the tenancies a run for `period` must bill but has no invoice for yet."""
    return list(db.scalars(
        select(Tenancy.id).where(*_unbilled_conds(period)).order_by(Tenancy.id)))


def is_latest(db: Session, run: BillingRun) -> bool:
    return run.period == db.scalar(select(func.max(BillingRun.period)))


def missing_count(db: Session, run: BillingRun) -> int:
    """Tenancies the run should bill but that have no invoice in it yet (enrolled or imported
    after it was generated, or whose draft was voided): what a refresh would add. An issued
    run reports 0. A draft run that is not the latest cannot be refreshed, but still reports
    its missing tenancies: `issue_run` refuses it while any are missing."""
    if run.status != "draft":
        return 0
    return len(_unbilled_ids(db, run.period))


def _add_drafts(db: Session, run: BillingRun) -> int:
    """One draft monthly invoice per active tenancy that started before the run period and has
    no non-void invoice covering it (`covers_through >= period`) and was not billed through it
    before TenMS (`Tenancy.billed_through >= period`, imported tenancies). Lines: rent, water, each recurring charge. Locks those
    tenancies first (ascending id) so concurrent reading saves serialise with this."""
    period = run.period
    company = db.get(Company, run.company_id)
    today = clock.today()
    label = period.strftime("%B %Y")
    ids = _unbilled_ids(db, period)
    service.lock_tenancies(db, list(ids))
    # re-check under the locks (a tenancy may have ended or been invoiced meanwhile)
    tenancies = db.scalars(
        select(Tenancy).where(Tenancy.id.in_(ids), *_unbilled_conds(period))
        .order_by(Tenancy.id).execution_options(populate_existing=True)
    ).all() if ids else []
    for tenancy in tenancies:
        lines = [LineSpec("rent", f"Rent {label}", tenancy.monthly_rent)]
        water = water_line(db, tenancy, rate=water_rate(db, tenancy), today=today)
        if water is not None:
            lines.append(water)
        for c in db.scalars(select(TenancyCharge).where(TenancyCharge.tenancy_id == tenancy.id)
                            .order_by(TenancyCharge.id)):
            lines.append(LineSpec(c.category, f"{c.name} {label}", c.amount))
        service.create_invoice(db, tenancy, kind="monthly", period=period, lines=lines,
                               due_on=due_date(period, company.due_day),
                               billing_run_id=run.id, covers_through=period)
    return len(tenancies)


def create_run(db: Session, *, company_id: int, period: date,
               actor_user_id: int | None) -> BillingRun:
    """Create a draft run for `period` (1st of a month, after every existing run's period)
    with its draft invoices (`_add_drafts`). 422 invalid_period / period_not_after_last_run,
    409 run_exists."""
    if period.day != 1:
        raise DomainError(422, "invalid_period")
    if db.scalar(select(BillingRun.id).where(BillingRun.period == period)) is not None:
        raise DomainError(409, "run_exists")
    last = db.scalar(select(func.max(BillingRun.period)))
    if last is not None and period <= last:
        raise DomainError(422, "period_not_after_last_run")
    run = BillingRun(company_id=company_id, period=period, status="draft",
                     created_by=actor_user_id)
    db.add(run)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as e:  # concurrent creation of the same period
        raise DomainError(409, "run_exists") from e
    n = _add_drafts(db, run)
    write_audit(db, company_id=company_id, actor_user_id=actor_user_id,
                action="billing_run.created", entity_type="billing_run", entity_id=run.id,
                data={"period": period.isoformat(), "invoices": n})
    return run


def refresh_run(db: Session, run: BillingRun, *, actor_user_id: int | None) -> int:
    """Add drafts for tenancies that now lack a (non-void) invoice for the run period: tenants
    enrolled after generation, or whose invoice was voided. An issued run that gains drafts
    goes back to 'draft' until they are issued. Only the latest run (by period) can be
    refreshed: 409 run_not_latest. Returns the number of drafts added."""
    db.refresh(run, with_for_update=True)
    if not is_latest(db, run):  # an earlier-period invoice issued now would close newer ones
        raise DomainError(409, "run_not_latest")
    n = _add_drafts(db, run)
    if n and run.status == "issued":
        run.status = "draft"
    db.flush()
    write_audit(db, company_id=run.company_id, actor_user_id=actor_user_id,
                action="billing_run.refreshed", entity_type="billing_run", entity_id=run.id,
                data={"period": run.period.isoformat(), "invoices_added": n})
    return n


def refresh_draft_water(db: Session, unit_id: int) -> None:
    """Recompute the water line of draft invoices of the unit's active tenancy (after a reading
    was saved). Lines staff edited (`meta.manual`) are left alone."""
    rows = db.execute(
        select(InvoiceLine.id, Invoice.id, Tenancy)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .where(Tenancy.unit_id == unit_id, Tenancy.status == "active",
               Invoice.status == "draft", InvoiceLine.category == "water")
        .order_by(Invoice.id, InvoiceLine.id)
    ).all()
    today = clock.today()
    for line_id, invoice_id, tenancy in rows:
        # Lock order: tenancy (held by the caller) → invoice. Line edits lock the invoice too,
        # so a concurrent manual PATCH is either seen here (manual) or waits for us.
        inv = db.scalars(select(Invoice).where(Invoice.id == invoice_id).with_for_update()
                         .execution_options(populate_existing=True)).first()
        ln = db.scalars(select(InvoiceLine).where(InvoiceLine.id == line_id)
                        .execution_options(populate_existing=True)).first()
        if inv is None or inv.status != "draft" or ln is None or (ln.meta or {}).get("manual"):
            continue
        spec = water_line(db, tenancy, rate=water_rate(db, tenancy), today=today,
                          exclude_invoice_id=inv.id)
        if spec is None:
            continue
        ln.description, ln.quantity, ln.rate = spec.description, spec.quantity, spec.rate
        ln.amount, ln.meta = money(spec.amount), spec.meta
    db.flush()


def issue_run(db: Session, run: BillingRun, *, actor_user_id: int | None,
              sender: EmailSender, invoice_ids: list[int] | None = None) -> list[Invoice]:
    """Issue the run's draft invoices (service.issue_invoice) and email each tenant that has
    an email. `invoice_ids` limits it to those drafts (422 nothing_selected when empty, 422
    invoice_not_in_run for an id that is not a draft of this run); the others stay drafts and
    the run stays a draft until none is left, so nobody is dropped from the month. Without
    `invoice_ids` every draft is issued and the run is marked issued. Locks the run, then all its tenancies in id order
    (the service's lock order), before issuing anything. Drafts whose tenancy is no longer
    active are voided ('tenancy ended') instead. 409 run_issued; 409 run_needs_refresh when
    a tenancy the run must bill has no draft in it (enrolled or imported after generation:
    `missing_count`, re-checked under the tenancy locks; also for a draft run that is not the
    latest, which cannot be refreshed) — so nobody silently goes unbilled for the month."""
    db.refresh(run, with_for_update=True)
    if run.status != "draft":
        raise DomainError(409, "run_issued")
    if missing_count(db, run):
        raise DomainError(409, "run_needs_refresh")
    drafts = db.scalars(
        select(Invoice).where(Invoice.billing_run_id == run.id, Invoice.status == "draft")
        .order_by(Invoice.tenancy_id, Invoice.id)
    ).all()
    service.lock_tenancies(db, sorted({i.tenancy_id for i in drafts}))
    # a tenancy enrolled/imported, or a draft voided, between the check above and the locks
    if missing_count(db, run):
        raise DomainError(409, "run_needs_refresh")
    held: list[int] = []
    if invoice_ids is not None:
        chosen = set(invoice_ids)
        if not chosen:
            raise DomainError(422, "nothing_selected")
        if chosen - {i.id for i in drafts}:
            raise DomainError(422, "invoice_not_in_run")
        held = [i.id for i in drafts if i.id not in chosen]
        drafts = [i for i in drafts if i.id in chosen]
    issued, voided = [], []
    for inv in drafts:
        tenancy = db.get(Tenancy, inv.tenancy_id, populate_existing=True)
        if tenancy.status != "active":
            service.void_draft(db, inv, reason="tenancy ended", actor_user_id=actor_user_id)
            voided.append(inv.id)
            continue
        service.issue_invoice(db, inv, actor_user_id=actor_user_id)
        issued.append(inv)
    if not held:
        run.status, run.issued_at, run.issued_by = "issued", datetime.now(UTC), actor_user_id
    db.flush()
    write_audit(db, company_id=run.company_id, actor_user_id=actor_user_id,
                action="billing_run.issued", entity_type="billing_run", entity_id=run.id,
                data={"period": run.period.isoformat(), "invoice_ids": [i.id for i in issued],
                      "voided_invoice_ids": voided, "held_invoice_ids": held})
    _notify(db, run, issued, sender)
    return issued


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
