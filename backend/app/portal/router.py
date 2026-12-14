"""Tenant portal (read-only, except reporting a maintenance issue). Every route runs with the RLS tenant context set
(`set_context(..., tenant_id=...)`), so only the signed-in tenant's rows are visible even if a
query here forgets a filter. Drafts and voided invoices are never shown."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import CompanyContext, get_company_context
from app.billing import service
from app.billing.invoice_view import invoice_detail
from app.billing.pdf import pdf_filename, render_invoice_pdf
from app.billing.service import ZERO, money
from app.company.router import find_logo, logo_response
from app.db import set_context
from app.errors import DomainError
from app.maintenance import service as maintenance
from app.maintenance.schemas import MaintenanceOut, PortalMaintenanceIn
from app.models import (
    Company,
    Invoice,
    InvoiceLine,
    MaintenanceRequest,
    Membership,
    MeterReading,
    Payment,
    Property,
    Tenancy,
    Tenant,
    Unit,
)
from app.portal.schemas import (
    PortalCompany,
    PortalInvoiceDetail,
    PortalInvoiceRow,
    PortalInvoices,
    PortalOverview,
    PortalPayment,
    PortalPayments,
    PortalReading,
    PortalTenancy,
    PortalTenant,
    PortalWater,
    PortalWaterTenancy,
)
from app.readings import service as readings
from app.reports import pdf as report_pdf
from app.reports.statement import statement_pdf, statement_rows
from app.tenants.schemas import LedgerEntryOut

router = APIRouter(prefix="/api/portal", tags=["portal"])

VISIBLE = ("open", "closed")  # tenants never see draft or void invoices
COLUMNS = {"rent": "rent", "water": "water", "internet": "internet",
           "service_charge": "service_charge"}  # every other category -> "other"
RECENT_PAYMENTS = 5


@dataclass
class TenantContext:
    db: Session
    company_id: int
    user_id: int
    tenant: Tenant


def get_tenant_context(
    ctx: Annotated[CompanyContext, Depends(get_company_context)],
) -> TenantContext:
    """Active company + an active `tenant` membership + the tenant record linked to this user;
    then narrows RLS to that tenant for the rest of the request."""
    db = ctx.db
    is_tenant = db.scalar(select(Membership.id).where(
        Membership.company_id == ctx.company_id, Membership.user_id == ctx.user.id,
        Membership.role == "tenant", Membership.is_active))
    if is_tenant is None:
        raise DomainError(403, "forbidden")
    tenant = db.scalars(
        select(Tenant).where(Tenant.company_id == ctx.company_id, Tenant.user_id == ctx.user.id)
        .order_by(Tenant.id)
    ).first()
    if tenant is None:
        raise DomainError(403, "tenant_not_linked")
    set_context(db, company_id=ctx.company_id, user_id=ctx.user.id, tenant_id=tenant.id)
    return TenantContext(db=db, company_id=ctx.company_id, user_id=ctx.user.id, tenant=tenant)


Ctx = Annotated[TenantContext, Depends(get_tenant_context)]


# ---------------------------------------------------------------- helpers

def _tenancies(ctx: TenantContext) -> list[tuple[Tenancy, Unit, Property]]:
    """The tenant's tenancies (active first, newest first)."""
    return [tuple(r) for r in ctx.db.execute(
        select(Tenancy, Unit, Property)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .where(Tenancy.tenant_id == ctx.tenant.id)
        .order_by(Tenancy.status, Tenancy.start_date.desc(), Tenancy.id.desc())
    )]


def _invoice_rows(ctx: TenantContext, *conds) -> list[PortalInvoiceRow]:
    rows = ctx.db.execute(
        select(Invoice, Tenancy, Unit, Property)
        .join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .where(Tenancy.tenant_id == ctx.tenant.id, Invoice.status.in_(VISIBLE), *conds)
        .order_by(Invoice.period.desc(), Invoice.id.desc())
    ).all()
    cols: dict[int, dict[str, Decimal]] = {}
    if rows:
        for ln in ctx.db.scalars(select(InvoiceLine).where(
                InvoiceLine.invoice_id.in_([r[0].id for r in rows]))):
            c = cols.setdefault(ln.invoice_id, {})
            key = COLUMNS.get(ln.category, "other")
            c[key] = c.get(key, ZERO) + ln.amount
    totals = service.invoice_totals_many(ctx.db, [r[0] for r in rows])
    out = []
    for inv, ty, u, p in rows:
        tot = totals[inv.id]
        c = cols.get(inv.id, {})
        out.append(PortalInvoiceRow(
            id=inv.id, number=inv.number, kind=inv.kind, status=inv.status, period=inv.period,
            billed_on=inv.billed_on, due_on=inv.due_on, tenancy_id=ty.id,
            account_number=ty.account_number, property_name=p.name, unit_label=u.label,
            rent=c.get("rent", ZERO), water=c.get("water", ZERO),
            internet=c.get("internet", ZERO), service_charge=c.get("service_charge", ZERO),
            other=c.get("other", ZERO), charges=tot.charges, balance_bf=tot.balance_bf,
            total=tot.total, paid=tot.paid, balance_due=tot.balance_due,
        ))
    return out


def _payments(ctx: TenantContext, limit: int | None = None) -> list[PortalPayment]:
    """Matched payments of the tenant, newest first (reversed ones are cancelled)."""
    stmt = (
        select(Payment, Tenancy, Unit, Property, Invoice)
        .join(Tenancy, Tenancy.id == Payment.tenancy_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .outerjoin(Invoice, (Invoice.id == Payment.invoice_id) & Invoice.status.in_(VISIBLE))
        .where(Tenancy.tenant_id == ctx.tenant.id, Payment.status == "matched")
        .order_by(Payment.paid_at.desc(), Payment.id.desc())
        .limit(limit)
    )
    return [PortalPayment(
        id=pay.id, paid_at=pay.paid_at, amount=pay.amount, method=pay.method,
        reference=pay.reference, tenancy_id=ty.id, property_name=p.name, unit_label=u.label,
        invoice_id=inv and inv.id, invoice_number=inv and inv.number,
        for_month=inv and inv.period,
    ) for pay, ty, u, p, inv in ctx.db.execute(stmt)]


def _balance(ctx: TenantContext, tenancies) -> Decimal:
    return sum(service.tenancy_balances(ctx.db, [t.id for t, _, _ in tenancies]).values(), ZERO)


def _visible_detail(ctx: TenantContext, invoice_id: int) -> dict:
    data = invoice_detail(ctx.db, invoice_id)
    if data is None or data["status"] not in VISIBLE:
        raise DomainError(404, "not_found")
    return data


# ---------------------------------------------------------------- routes

@router.get("/overview", response_model=PortalOverview)
def overview(ctx: Ctx) -> PortalOverview:
    company = ctx.db.get(Company, ctx.company_id)
    t = ctx.tenant
    tenancies = _tenancies(ctx)
    balances = service.tenancy_balances(ctx.db, [ty.id for ty, _, _ in tenancies])
    return PortalOverview(
        tenant=PortalTenant(id=t.id, title=t.title, full_name=t.full_name, email=t.email,
                            phone=t.phone, id_number=t.id_number,
                            emergency_name=t.emergency_name,
                            emergency_phone=t.emergency_phone),
        company=PortalCompany(name=company.name, email=company.email, phone=company.phone,
                              paybill=company.paybill, token_paybill=company.token_paybill,
                              has_logo=find_logo(company.id) is not None),
        tenancies=[PortalTenancy(
            id=ty.id, property_id=p.id, property_name=p.name, unit_id=u.id,
            unit_label=u.label, monthly_rent=ty.monthly_rent, start_date=ty.start_date,
            end_date=ty.end_date, status=ty.status, account_number=ty.account_number,
            paybill=company.paybill, balance=balances[ty.id],
        ) for ty, u, p in tenancies],
        balance=sum(balances.values(), ZERO),
        open_invoices=_invoice_rows(ctx, Invoice.status == "open"),
        recent_payments=_payments(ctx, RECENT_PAYMENTS),
    )


@router.get("/company/logo")
def company_logo(ctx: Ctx) -> FileResponse:
    """The active company's logo for the portal masthead; 404 when none was uploaded."""
    return logo_response(ctx.company_id)


@router.get("/invoices", response_model=PortalInvoices)
def list_invoices(ctx: Ctx) -> PortalInvoices:
    rows = _invoice_rows(ctx)
    return PortalInvoices(
        total_invoiced=sum((r.charges for r in rows), ZERO),
        total_paid=sum((p.amount for p in _payments(ctx)), ZERO),
        outstanding=_balance(ctx, _tenancies(ctx)),
        invoices=rows,
    )


@router.get("/invoices/{invoice_id}", response_model=PortalInvoiceDetail)
def get_invoice(invoice_id: int, ctx: Ctx) -> PortalInvoiceDetail:
    d = _visible_detail(ctx, invoice_id)
    return PortalInvoiceDetail.model_validate({
        **d, "tenant_name": d["tenant"]["full_name"], "property_name": d["property"]["name"],
        "unit_label": d["unit"]["label"], "paybill": d["company"]["paybill"],
        "token_paybill": d["company"]["token_paybill"],
        "payments": [p for p in d["payments"] if p["status"] == "matched"],
    })


@router.get("/invoices/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, ctx: Ctx) -> Response:
    data = _visible_detail(ctx, invoice_id)
    return Response(render_invoice_pdf(data), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{pdf_filename(data)}"'})


@router.get("/invoices/{invoice_id}/receipt")
def invoice_receipt(invoice_id: int, ctx: Ctx) -> Response:
    """The receipt of one of the tenant's paid invoices; 409 invoice_not_paid."""
    from app.billing.router import receipt_response

    return receipt_response(_visible_detail(ctx, invoice_id))


@router.get("/payments", response_model=PortalPayments)
def list_payments(ctx: Ctx) -> PortalPayments:
    rows = _payments(ctx)
    return PortalPayments(total=sum((p.amount for p in rows), ZERO), count=len(rows),
                          payments=rows)


@router.get("/water", response_model=PortalWater)
def water(ctx: Ctx) -> PortalWater:
    """Per tenancy: the unit's readings from the tenancy's opening reading to its end (RLS
    enforces the same window; filtered here too), with consumption against the previous
    reading. Totals count only positive consumption (a lower reading means a replaced meter,
    not negative use)."""
    out, grand = [], ZERO
    for ty, u, p in _tenancies(ctx):
        opening = readings.opening_reading(ctx.db, ty)
        since = opening.reading_date if opening is not None else ty.start_date
        stmt = select(MeterReading).where(MeterReading.unit_id == ty.unit_id,
                                          MeterReading.reading_date >= since)
        if ty.end_date is not None:
            stmt = stmt.where(MeterReading.reading_date <= ty.end_date)
        rows = ctx.db.scalars(stmt.order_by(MeterReading.reading_date)).all()
        points, total = [], ZERO
        for i, r in enumerate(rows):
            used = None if i == 0 else money(r.value - rows[i - 1].value)
            if used is not None and used > 0:
                total += used
            points.append(PortalReading(reading_date=r.reading_date, value=r.value,
                                        consumption=used))
        grand += total
        out.append(PortalWaterTenancy(
            tenancy_id=ty.id, property_name=p.name, unit_label=u.label,
            start_date=ty.start_date, end_date=ty.end_date, readings=points,
            total_consumption=total))
    return PortalWater(tenancies=out, total_consumption=grand)


@router.get("/statement", response_model=list[LedgerEntryOut])
def statement(ctx: Ctx, from_: Annotated[date | None, Query(alias="from")] = None,
              to: date | None = None, format: Literal["json", "pdf"] = "json"):
    """Statement of account of the tenant's current tenancy (the active one, else the most
    recent): ledger rows from..to after an opening-balance row. 409 no_tenancy."""
    tenancies = _tenancies(ctx)
    if not tenancies:
        raise DomainError(409, "no_tenancy")
    t = tenancies[0][0]
    rows = statement_rows(ctx.db, t, from_, to)
    if format == "pdf":
        return report_pdf.pdf_response(statement_pdf(ctx.db, t, rows, from_, to),
                                       f"statement-{report_pdf.safe_name(t.account_number)}")
    return rows


def _for_tenant(row: dict) -> dict:
    """A request as its tenant sees it: without the responsible person's email address."""
    return {**row, "assigned_email": None, "assignee_notified_at": None}


@router.get("/maintenance", response_model=list[MaintenanceOut])
def list_maintenance(ctx: Ctx) -> list[dict]:
    """The tenant's requests: those of their tenancies (RLS allows no others)."""
    own = select(Tenancy.id).where(Tenancy.tenant_id == ctx.tenant.id)
    return [_for_tenant(r) for r in maintenance.rows(ctx.db, MaintenanceRequest.tenancy_id.in_(own))]


@router.post("/maintenance/seen", status_code=204)
def mark_maintenance_seen(ctx: Ctx) -> None:
    """The tenant has opened their requests: clears the unseen-update count."""
    own = select(Tenancy.id).where(Tenancy.tenant_id == ctx.tenant.id)
    maintenance.mark_seen(ctx.db, own)


@router.post("/maintenance", response_model=MaintenanceOut, status_code=201)
def create_maintenance(body: PortalMaintenanceIn, ctx: Ctx) -> dict:
    """Report an issue on the tenant's active tenancy's unit (priority normal, reported via
    the portal). 409 no_active_tenancy."""
    active = [ty for ty, _, _ in _tenancies(ctx) if ty.status == "active"]
    if not active:
        raise DomainError(409, "no_active_tenancy")
    ty = active[0]
    unit = ctx.db.get(Unit, ty.unit_id)
    m = maintenance.create(
        ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user_id,
        property_id=unit.property_id, unit_id=unit.id, tenancy_id=ty.id, kind=body.kind,
        category=body.category, priority="normal", title=body.title,
        description=body.description, reported_via="portal")
    # audit_log is staff-only under RLS (0012): write it outside the tenant context, then
    # narrow back to the tenant for the rest of the request.
    set_context(ctx.db, company_id=ctx.company_id, user_id=ctx.user_id)
    maintenance.audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user_id,
                      action="maintenance.created", request_id=m.id,
                      data={"kind": m.kind, "category": m.category, "priority": m.priority,
                            "title": m.title, "property_id": m.property_id,
                            "unit_id": m.unit_id, "tenancy_id": m.tenancy_id,
                            "reported_via": "portal"})
    set_context(ctx.db, company_id=ctx.company_id, user_id=ctx.user_id,
                tenant_id=ctx.tenant.id)
    return _for_tenant(maintenance.one(ctx.db, m.id))
