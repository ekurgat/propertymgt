"""What TenMS charges each company (migration 0023).

Pricing: a one-off onboarding fee on the company's first invoice, then every month the
company's active units times one rate, the rate of the band its unit count falls in (1-10,
11-20, 21 and above). Every figure and the invoice day are set per company; a company without
a plan row is on DEFAULTS.

`run_platform_billing` (hourly job) raises this month's invoice for each active company once
its invoice day has come, and emails it to the company's admins. The company admin also reads
it in the app (the inbox, /api/inbox). The platform admin marks an invoice paid or voids it.
"""

import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext, get_company_context
from app.config import get_settings
from app.crypto import encrypt
from app.db import PlatformSession
from app.errors import DomainError
from app.platform.invoice_pdf import render_platform_invoice
from app.platform.router import Admin, PlatformDb
from app.reports import pdf
from app.tenants.schemas import MoneyOut

logger = logging.getLogger("app.jobs.platform_billing")  # app.jobs: shown by the job runner

DEFAULTS = {"onboarding_fee": Decimal(5000), "rate_1_10": Decimal(500),
            "rate_11_20": Decimal(400), "rate_21_plus": Decimal(300),
            "invoice_day": 10, "billing_enabled": True}
DUE_DAYS = 7  # an invoice is due this many days after it is raised
PLAN_FIELDS = tuple(DEFAULTS)

Money = Annotated[Decimal, Field(ge=0, le=Decimal("9999999.99"), decimal_places=2)]


# ---------------------------------------------------------------- pricing

def unit_rate(units: int, plan: dict) -> Decimal:
    """The monthly rate per unit: the one band `units` falls in sets it for every unit."""
    if units <= 0:
        return Decimal(0)
    if units <= 10:
        return Decimal(plan["rate_1_10"])
    if units <= 20:
        return Decimal(plan["rate_11_20"])
    return Decimal(plan["rate_21_plus"])


def monthly_charge(units: int, plan: dict) -> Decimal:
    return unit_rate(units, plan) * units


def _plan(db: Session, company_id: int) -> dict:
    row = db.execute(text(f"select {', '.join(PLAN_FIELDS)} from platform_plans "
                          "where company_id = :c"), {"c": company_id}).mappings().first()
    return dict(row) if row else dict(DEFAULTS)


def _units(db: Session, company_id: int) -> int:
    return db.execute(text(
        "select count(*) from units u join properties p on p.id = u.property_id "
        "where u.company_id = :c and u.is_active and p.is_active"), {"c": company_id}).scalar_one()


def _month(d: date) -> date:
    return d.replace(day=1)


# ---------------------------------------------------------------- raising invoices

def _email_subject(inv: dict) -> str:
    return f"TenMS invoice {inv['number']} for {inv['period']:%B %Y}"


def _email(row, company: str) -> dict:
    """The invoice row plus the email that carried it. The queued copy is wiped once sent
    (app/jobs/email_outbox.py), so the text is rebuilt from the invoice: same figures."""
    inv = dict(row)
    return {**inv, "email_subject": _email_subject(inv), "email_body": _email_body(company, inv)}


def _email_body(company: str, inv: dict) -> str:
    lines = [f"Hello {company},", "",
             f"Your TenMS invoice {inv['number']} for {inv['period']:%B %Y} is ready.", ""]
    if inv["subscription"]:
        lines.append(f"Subscription: {inv['unit_count']} units x KSh {inv['unit_rate']:,.2f} "
                     f"= KSh {inv['subscription']:,.2f}")
    if inv["onboarding_fee"]:
        lines.append(f"Onboarding fee (one-off): KSh {inv['onboarding_fee']:,.2f}")
    lines += [f"Total due: KSh {inv['total']:,.2f}",
              f"Due by: {inv['due_on'].day} {inv['due_on']:%B %Y}", "",
              "The invoice is attached as a PDF.",
              f"You can also read it in TenMS: {get_settings().frontend_base_url}/inbox", "",
              get_settings().platform_owner_name]
    return "\n".join(lines)


def invoice_file(db: Session, invoice_id: int, *, company_id: int | None = None,
                 include_void: bool = True, receipt: bool = False) -> tuple[str, bytes] | None:
    """(filename, PDF) of an invoice; None when there is none (for `company_id`, when given).
    `receipt`: its receipt instead; 409 invoice_not_paid unless the invoice is paid."""
    row = db.execute(text(
        "select i.*, c.name as company_name, c.email as company_email, c.phone as company_phone "
        "from platform_invoices i join companies c on c.id = i.company_id "
        "where i.id = :id and (cast(:c as bigint) is null or i.company_id = :c) "
        "and (:void or i.status <> 'void')"),
        {"id": invoice_id, "c": company_id, "void": include_void}).mappings().first()
    if row is None:
        return None
    company = {"name": row["company_name"], "email": row["company_email"],
               "phone": row["company_phone"]}
    if receipt:
        if row["status"] != "paid":
            raise DomainError(409, "invoice_not_paid")
        return (f"Receipt-{pdf.safe_name(row['number'])}.pdf",
                render_platform_invoice(dict(row), company, receipt=True))
    return (f"Invoice-{pdf.safe_name(row['number'])}.pdf",
            render_platform_invoice(dict(row), company))


def invoice_attachment(db: Session, invoice_id: int,
                       company_id: int | None) -> tuple[str, bytes] | None:
    """(filename, PDF) for an invoice email; None unless the invoice is `company_id`'s."""
    if company_id is None:
        return None
    return invoice_file(db, invoice_id, company_id=company_id)


def _pdf_response(found: tuple[str, bytes] | None) -> Response:
    if found is None:
        raise DomainError(404, "not_found")
    name, content = found
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{name}"'})


def raise_invoice(db: Session, company_id: int, today: date) -> dict | None:
    """Raise and send this month's invoice for one company; None when it already has one or
    there is nothing to charge. The caller commits."""
    period = _month(today)
    # one at a time per company (the hourly job and a manual run can overlap)
    db.execute(text("select pg_advisory_xact_lock(7351003, :c)"), {"c": company_id})
    if db.execute(text("select 1 from platform_invoices where company_id = :c and period = :p "
                       "and status <> 'void'"), {"c": company_id, "p": period}).first():
        return None
    plan = _plan(db, company_id)
    units = _units(db, company_id)
    first = db.execute(text("select 1 from platform_invoices where company_id = :c "
                            "and status <> 'void' limit 1"), {"c": company_id}).first() is None
    rate = unit_rate(units, plan)
    subscription = rate * units
    onboarding = Decimal(plan["onboarding_fee"]) if first else Decimal(0)
    total = subscription + onboarding
    if total <= 0:
        return None
    inv_id = db.execute(text(
        "select nextval(pg_get_serial_sequence('platform_invoices', 'id'))")).scalar_one()
    inv = {"id": inv_id, "company_id": company_id, "number": f"TMS{inv_id:05d}", "period": period,
           "unit_count": units, "unit_rate": rate, "subscription": subscription,
           "onboarding_fee": onboarding, "total": total, "issued_on": today,
           "due_on": today + timedelta(days=DUE_DAYS)}
    db.execute(text(
        "insert into platform_invoices (id, company_id, number, period, unit_count, unit_rate, "
        "subscription, onboarding_fee, total, issued_on, due_on) values (:id, :company_id, "
        ":number, :period, :unit_count, :unit_rate, :subscription, :onboarding_fee, :total, "
        ":issued_on, :due_on)"), inv)
    company = db.execute(text("select name from companies where id = :c"),
                         {"c": company_id}).scalar_one()
    admins = db.execute(text(
        "select distinct u.email from memberships m join users u on u.id = m.user_id "
        "where m.company_id = :c and m.role = 'company_admin' and m.is_active and u.is_active"),
        {"c": company_id}).scalars().all()
    body = _email_body(company, inv)
    for email in admins:
        db.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                        "platform_invoice_id) values (:c, :to, :s, :b, :i)"),
                   {"c": company_id, "to": email, "b": encrypt(body), "i": inv_id,
                    "s": _email_subject(inv)})
    write_audit(db, company_id=company_id, actor_user_id=None, action="platform.invoice.sent",
                entity_type="platform_invoice", entity_id=inv_id,
                data={"number": inv["number"], "total": str(total), "units": units,
                      "emailed": len(admins)})
    return inv


def run_platform_billing(today: date) -> int:
    """Raise this month's invoice for every active company whose invoice day has come and
    that has none yet. Each company is its own transaction. Returns how many were raised."""
    with PlatformSession() as db:
        due = db.execute(text("""
            select c.id from companies c left join platform_plans p on p.company_id = c.id
            where c.status = 'active' and coalesce(p.billing_enabled, true)
              and coalesce(p.invoice_day, :day) <= :today_day
              and not exists (select 1 from platform_invoices i where i.company_id = c.id
                              and i.period = :period and i.status <> 'void')
            order by c.id"""), {"day": DEFAULTS["invoice_day"], "today_day": today.day,
                                "period": _month(today)}).scalars().all()
    raised = 0
    for company_id in due:
        try:
            with PlatformSession() as db:
                raised += raise_invoice(db, company_id, today) is not None
                db.commit()
        except Exception:
            logger.exception("jobs: platform_billing failed for company %s", company_id)
    if raised:
        logger.info("jobs: platform_billing raised %d", raised)
    return raised


# ---------------------------------------------------------------- platform admin API

router = APIRouter(prefix="/api/platform/billing", tags=["platform"])


class PlanIn(BaseModel):
    onboarding_fee: Money
    rate_1_10: Money
    rate_11_20: Money
    rate_21_plus: Money
    invoice_day: Annotated[int, Field(ge=1, le=28)]
    billing_enabled: bool = True


class CompanyPlanOut(PlanIn):
    onboarding_fee: MoneyOut
    rate_1_10: MoneyOut
    rate_11_20: MoneyOut
    rate_21_plus: MoneyOut
    company_id: int
    company_name: str
    company_status: str
    units: int
    unit_rate: MoneyOut  # the band rate at the current unit count
    monthly: MoneyOut  # units x unit_rate
    custom: bool  # has its own plan row (otherwise the defaults)
    onboarding_billed: bool
    outstanding: MoneyOut  # total of sent, unpaid invoices


class PlatformInvoiceOut(BaseModel):
    id: int
    company_id: int
    company_name: str
    number: str
    period: date
    unit_count: int
    unit_rate: MoneyOut
    subscription: MoneyOut
    onboarding_fee: MoneyOut
    total: MoneyOut
    status: Literal["sent", "paid", "void"]
    issued_on: date
    due_on: date
    paid_on: date | None
    paid_method: str | None
    paid_reference: str | None
    void_reason: str | None
    read: bool
    email_subject: str
    email_body: str  # the text of the email that carried the invoice


class BillingOverview(BaseModel):
    as_at: date
    companies: list[CompanyPlanOut]
    invoices: list[PlatformInvoiceOut]  # newest first


INVOICE_SQL = """
    select i.id, i.company_id, c.name as company_name, i.number, i.period, i.unit_count,
           i.unit_rate, i.subscription, i.onboarding_fee, i.total, i.status, i.issued_on,
           i.due_on, i.paid_on, i.paid_method, i.paid_reference, i.void_reason,
           i.read_at is not null as read
    from platform_invoices i join companies c on c.id = i.company_id
"""


def _companies(db: Session) -> list[CompanyPlanOut]:
    rows = db.execute(text("""
        select c.id as company_id, c.name as company_name, c.status as company_status,
               p.company_id is not null as custom,
               p.onboarding_fee, p.rate_1_10, p.rate_11_20, p.rate_21_plus, p.invoice_day,
               p.billing_enabled,
               (select count(*) from units u join properties pr on pr.id = u.property_id
                 where u.company_id = c.id and u.is_active and pr.is_active) as units,
               exists (select 1 from platform_invoices i where i.company_id = c.id
                       and i.status <> 'void') as onboarding_billed,
               (select coalesce(sum(total), 0) from platform_invoices i
                 where i.company_id = c.id and i.status = 'sent') as outstanding
        from companies c left join platform_plans p on p.company_id = c.id
        order by c.name, c.id""")).mappings().all()
    out = []
    for r in rows:
        plan = {k: (r[k] if r["custom"] else DEFAULTS[k]) for k in PLAN_FIELDS}
        rate = unit_rate(r["units"], plan)
        out.append(CompanyPlanOut(
            **plan, company_id=r["company_id"], company_name=r["company_name"],
            company_status=r["company_status"], units=r["units"], unit_rate=rate,
            monthly=rate * r["units"], custom=r["custom"],
            onboarding_billed=r["onboarding_billed"], outstanding=r["outstanding"]))
    return out


@router.get("", response_model=BillingOverview)
def overview(admin: Admin, db: PlatformDb) -> BillingOverview:
    """Every company's plan and what it comes to, and every invoice raised."""
    invoices = db.execute(text(INVOICE_SQL + " order by i.issued_on desc, i.id desc")).mappings()
    return BillingOverview(as_at=clock.today(), companies=_companies(db),
                           invoices=[PlatformInvoiceOut(**_email(r, r["company_name"]))
                                     for r in invoices])


@router.put("/plans/{company_id}", response_model=CompanyPlanOut)
def set_plan(company_id: int, body: PlanIn, admin: Admin, db: PlatformDb) -> CompanyPlanOut:
    """Set a company's prices and invoice day. They apply from its next invoice."""
    if db.execute(text("select 1 from companies where id = :c"), {"c": company_id}).first() is None:
        raise DomainError(404, "not_found")
    values = body.model_dump()
    db.execute(text(
        "insert into platform_plans (company_id, onboarding_fee, rate_1_10, rate_11_20, "
        "rate_21_plus, invoice_day, billing_enabled) values (:c, :onboarding_fee, :rate_1_10, "
        ":rate_11_20, :rate_21_plus, :invoice_day, :billing_enabled) "
        "on conflict (company_id) do update set onboarding_fee = excluded.onboarding_fee, "
        "rate_1_10 = excluded.rate_1_10, rate_11_20 = excluded.rate_11_20, "
        "rate_21_plus = excluded.rate_21_plus, invoice_day = excluded.invoice_day, "
        "billing_enabled = excluded.billing_enabled, updated_at = now()"),
        {"c": company_id, **values})
    write_audit(db, company_id=company_id, actor_user_id=admin.id, action="platform.plan.set",
                entity_type="company", entity_id=company_id,
                data={k: str(v) for k, v in values.items()})
    return next(c for c in _companies(db) if c.company_id == company_id)


class RunOut(BaseModel):
    raised: int


@router.post("/run", response_model=RunOut)
def run_now(admin: Admin, db: PlatformDb) -> RunOut:
    """Run the monthly billing check now instead of waiting for the hourly job. It raises
    only the invoices that are due today and not yet raised."""
    raised = run_platform_billing(clock.today())
    write_audit(db, company_id=None, actor_user_id=admin.id, action="platform.billing.run",
                entity_type="platform_invoice", entity_id=None, data={"raised": raised})
    return RunOut(raised=raised)


class PayIn(BaseModel):
    paid_on: date
    method: Annotated[str, Field(min_length=1, max_length=40)]
    reference: Annotated[str, Field(max_length=80)] | None = None


class VoidIn(BaseModel):
    reason: Annotated[str, Field(min_length=1, max_length=300)]


def _one(db: Session, invoice_id: int) -> PlatformInvoiceOut:
    row = db.execute(text(INVOICE_SQL + " where i.id = :id"), {"id": invoice_id}).mappings().first()
    if row is None:
        raise DomainError(404, "not_found")
    return PlatformInvoiceOut(**_email(row, row["company_name"]))


@router.get("/invoices/{invoice_id}/pdf")
def platform_invoice_pdf(invoice_id: int, admin: Admin, db: PlatformDb) -> Response:
    """The invoice as the PDF that was emailed to the company (any status)."""
    return _pdf_response(invoice_file(db, invoice_id))


@router.get("/invoices/{invoice_id}/receipt")
def platform_invoice_receipt(invoice_id: int, admin: Admin, db: PlatformDb) -> Response:
    """The receipt for a paid invoice; 409 invoice_not_paid otherwise."""
    return _pdf_response(invoice_file(db, invoice_id, receipt=True))


@router.post("/invoices/{invoice_id}/pay", response_model=PlatformInvoiceOut)
def mark_paid(invoice_id: int, body: PayIn, admin: Admin, db: PlatformDb) -> PlatformInvoiceOut:
    """Record that the company paid this invoice. 409 invalid_status unless it is `sent`;
    422 paid_at_in_future."""
    inv = _one(db, invoice_id)
    if body.paid_on > clock.today():
        raise DomainError(422, "paid_at_in_future")
    done = db.execute(text(
        "update platform_invoices set status = 'paid', paid_on = :d, paid_method = :m, "
        "paid_reference = :r where id = :id and status = 'sent'"),
        {"id": invoice_id, "d": body.paid_on, "m": body.method.strip(),
         "r": (body.reference or "").strip() or None}).rowcount
    if done != 1:
        raise DomainError(409, "invalid_status")
    write_audit(db, company_id=inv.company_id, actor_user_id=admin.id,
                action="platform.invoice.paid", entity_type="platform_invoice",
                entity_id=invoice_id, data={"paid_on": str(body.paid_on), "method": body.method})
    return _one(db, invoice_id)


@router.post("/invoices/{invoice_id}/void", response_model=PlatformInvoiceOut)
def void_invoice(invoice_id: int, body: VoidIn, admin: Admin, db: PlatformDb) -> PlatformInvoiceOut:
    """Cancel a sent invoice (409 invalid_status once paid or void). The month can then be
    raised again by the next billing run."""
    inv = _one(db, invoice_id)
    done = db.execute(text("update platform_invoices set status = 'void', void_reason = :r "
                           "where id = :id and status = 'sent'"),
                      {"id": invoice_id, "r": body.reason.strip()}).rowcount
    if done != 1:
        raise DomainError(409, "invalid_status")
    write_audit(db, company_id=inv.company_id, actor_user_id=admin.id,
                action="platform.invoice.void", entity_type="platform_invoice",
                entity_id=invoice_id, data={"reason": body.reason.strip()})
    return _one(db, invoice_id)


# ---------------------------------------------------------------- company admin inbox

inbox_router = APIRouter(prefix="/api/inbox", tags=["inbox"])


def require_company_admin(
    ctx: Annotated[CompanyContext, Depends(get_company_context)],
) -> CompanyContext:
    if ctx.role != "company_admin":
        raise DomainError(403, "forbidden")
    return ctx


CompanyAdmin = Annotated[CompanyContext, Depends(require_company_admin)]


class InboxInvoice(BaseModel):
    id: int
    number: str
    period: date
    unit_count: int
    unit_rate: MoneyOut
    subscription: MoneyOut
    onboarding_fee: MoneyOut
    total: MoneyOut
    status: Literal["sent", "paid"]
    issued_on: date
    due_on: date
    paid_on: date | None
    read: bool
    email_subject: str
    email_body: str  # the text of the email that carried the invoice


class InboxOut(BaseModel):
    unread: int
    invoices: list[InboxInvoice]  # newest first; void invoices are left out


class ReadIn(BaseModel):
    invoice_id: int


@inbox_router.get("", response_model=InboxOut)
def inbox(ctx: CompanyAdmin, limit: int = Query(100, ge=1, le=500)) -> InboxOut:
    """The TenMS invoices sent to this company (row-level security limits it to its own)."""
    rows = ctx.db.execute(text(
        "select id, number, period, unit_count, unit_rate, subscription, onboarding_fee, total, "
        "status, issued_on, due_on, paid_on, read_at is not null as read "
        "from platform_invoices where status <> 'void' "
        "order by issued_on desc, id desc limit :n"), {"n": limit}).mappings().all()
    company = ctx.db.execute(text("select name from companies where id = :c"),
                             {"c": ctx.company_id}).scalar_one()
    invoices = [InboxInvoice(**_email(r, company)) for r in rows]
    return InboxOut(unread=sum(not i.read for i in invoices), invoices=invoices)


@inbox_router.post("/read", status_code=204)
def mark_read(body: ReadIn, ctx: CompanyAdmin) -> None:
    """Mark one of this company's invoices as read; 404 for any other id."""
    done = ctx.db.execute(text(
        "update platform_invoices set read_at = coalesce(read_at, now()) where id = :id"),
        {"id": body.invoice_id}).rowcount
    if done != 1:
        raise DomainError(404, "not_found")


@inbox_router.get("/invoice")
def inbox_invoice_pdf(ctx: CompanyAdmin, invoice_id: int = Query(ge=1)) -> Response:
    """One of this company's invoices as the PDF that was emailed; 404 for any other id."""
    return _pdf_response(invoice_file(ctx.db, invoice_id, company_id=ctx.company_id,
                                      include_void=False))


@inbox_router.get("/receipt")
def inbox_invoice_receipt(ctx: CompanyAdmin, invoice_id: int = Query(ge=1)) -> Response:
    """The receipt for one of this company's paid invoices; 404 for any other id, 409
    invoice_not_paid until it is paid."""
    return _pdf_response(invoice_file(ctx.db, invoice_id, company_id=ctx.company_id,
                                      include_void=False, receipt=True))
