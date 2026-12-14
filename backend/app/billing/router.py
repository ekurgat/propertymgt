from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm.attributes import flag_modified

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.billing import runs, service
from app.billing.invoice_view import invoice_detail, line_flags
from app.billing.pdf import (
    is_paid,
    pdf_filename,
    receipt_filename,
    render_invoice_pdf,
    render_receipt_pdf,
)
from app.billing.schemas import (
    InvoiceDetail,
    InvoiceRow,
    LineIn,
    LineOut,
    LinePatch,
    PropertyTotal,
    RunDetail,
    RunIn,
    RunInvoice,
    RunSummary,
    VoidIn,
)
from app.billing.service import ZERO, money
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.models import (
    BillingRun,
    Invoice,
    InvoiceLine,
    LatePenalty,
    LedgerEntry,
    Payment,
    Property,
    Tenancy,
    Tenant,
    Unit,
)

router = APIRouter(prefix="/api", tags=["billing"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanBillingManage = Annotated[CompanyContext, Depends(require_perm("billing.manage"))]
CanBillingView = Annotated[CompanyContext, Depends(require_perm("billing.view"))]
CanInvoicesVoid = Annotated[CompanyContext, Depends(require_perm("invoices.void"))]
CanInvoicesEdit = Annotated[CompanyContext, Depends(require_perm("invoices.edit"))]
InvoiceStatus = Literal["draft", "open", "closed", "void"]
NEGATIVE_OK = ("other", "damages")  # credits / discounts (G2)
Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]  # sent after commit


# ---------------------------------------------------------------- helpers

def _audit(ctx: CompanyContext, action: str, etype: str, eid: int, data=None) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type=etype, entity_id=eid, data=data)


def _rows_stmt() -> Select:
    """Invoices with tenancy/tenant/unit/property and their new-charge and paid sums."""
    charges = (select(InvoiceLine.invoice_id, func.sum(InvoiceLine.amount).label("v"))
               .group_by(InvoiceLine.invoice_id).subquery())
    paid = (select(Payment.invoice_id, func.sum(Payment.amount).label("v"))
            .where(Payment.status == "matched").group_by(Payment.invoice_id).subquery())
    balance = (select(LedgerEntry.tenancy_id, func.sum(LedgerEntry.amount).label("v"))
               .group_by(LedgerEntry.tenancy_id).subquery())
    return (
        select(Invoice, Tenancy, Tenant, Unit, Property,
               func.coalesce(charges.c.v, 0), func.coalesce(paid.c.v, 0),
               func.coalesce(balance.c.v, 0))
        .join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .join(Tenant, Tenant.id == Tenancy.tenant_id)
        .join(Unit, Unit.id == Tenancy.unit_id)
        .join(Property, Property.id == Unit.property_id)
        .outerjoin(charges, charges.c.invoice_id == Invoice.id)
        .outerjoin(paid, paid.c.invoice_id == Invoice.id)
        .outerjoin(balance, balance.c.tenancy_id == Tenancy.id)
    )


def _row(inv, ty, tn, u, p, charges, paid, balance) -> InvoiceRow:
    """Drafts show a provisional B/F: the tenancy's current balance (fixed at issue)."""
    provisional = inv.status == "draft"
    if inv.status == "closed" and inv.amount_paid_at_close is not None:
        paid = inv.amount_paid_at_close  # closed figures never change (service.invoice_totals)
    charges, paid = money(charges), money(paid)
    bf = money(balance) if provisional else money(inv.balance_bf or 0)
    return InvoiceRow(
        id=inv.id, number=inv.number, kind=inv.kind, status=inv.status, period=inv.period,
        billed_on=inv.billed_on, due_on=inv.due_on, billing_run_id=inv.billing_run_id,
        tenancy_id=ty.id, account_number=ty.account_number, tenant_id=tn.id,
        tenant_name=tn.full_name, unit_id=u.id, unit_label=u.label, property_id=p.id,
        property_name=p.name, charges=charges, balance_bf=bf, bf_provisional=provisional,
        total=bf + charges, paid=paid, balance_due=bf + charges - paid,
    )


def _line_out(ln: InvoiceLine) -> LineOut:
    return LineOut(id=ln.id, category=ln.category, description=ln.description,
                   quantity=ln.quantity, rate=ln.rate, amount=ln.amount, meta=ln.meta,
                   flags=line_flags(ln.meta))


def _check_amount(category: str, amount) -> None:
    """Lines are non-zero (water may be 0); only 'other' and 'damages' may be negative."""
    if amount == 0 and category != "water":
        raise DomainError(422, "invalid_amount")
    if amount < 0 and category not in NEGATIVE_OK:
        raise DomainError(422, "negative_amount_not_allowed")


def _get_run(ctx: CompanyContext, run_id: int) -> BillingRun:
    run = ctx.db.get(BillingRun, run_id)
    if run is None:
        raise DomainError(404, "not_found")
    return run


def _lock_draft(ctx: CompanyContext, invoice_id: int) -> Invoice:
    """The invoice, row-locked (so it cannot be issued meanwhile); 409 unless draft."""
    inv = ctx.db.scalars(
        select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if inv is None:
        raise DomainError(404, "not_found")
    if inv.status != "draft":
        raise DomainError(409, "invoice_not_draft")
    return inv


def _get_line(ctx: CompanyContext, line_id: int) -> tuple[InvoiceLine, Invoice]:
    ln = ctx.db.get(InvoiceLine, line_id)
    if ln is None:
        raise DomainError(404, "not_found")
    return ln, _lock_draft(ctx, ln.invoice_id)


def _line_json(ln: InvoiceLine) -> dict:
    return {"invoice_id": ln.invoice_id, "category": ln.category,
            "description": ln.description,
            "quantity": None if ln.quantity is None else str(ln.quantity),
            "rate": None if ln.rate is None else str(ln.rate), "amount": str(ln.amount)}


def _run_summaries(ctx: CompanyContext, *conds) -> list[RunSummary]:
    agg = (
        select(Invoice.billing_run_id, func.count(func.distinct(Invoice.id)).label("n"),
               func.coalesce(func.sum(InvoiceLine.amount), 0).label("charges"))
        .outerjoin(InvoiceLine, InvoiceLine.invoice_id == Invoice.id)
        .where(Invoice.status != "void", Invoice.billing_run_id.isnot(None))
        .group_by(Invoice.billing_run_id).subquery()
    )
    stmt = (select(BillingRun, func.coalesce(agg.c.n, 0), func.coalesce(agg.c.charges, 0))
            .outerjoin(agg, agg.c.billing_run_id == BillingRun.id)
            .where(*conds).order_by(BillingRun.period.desc()))
    return [RunSummary(id=r.id, period=r.period, status=r.status, created_at=r.created_at,
                       issued_at=r.issued_at, invoice_count=n, charges=money(c))
            for r, n, c in ctx.db.execute(stmt)]


def _run_detail(ctx: CompanyContext, run: BillingRun) -> RunDetail:
    summary = _run_summaries(ctx, BillingRun.id == run.id)[0]
    rows = ctx.db.execute(
        _rows_stmt().where(Invoice.billing_run_id == run.id)
        .order_by(func.lower(Property.name), Property.id, Unit.label, Invoice.id)
    ).all()
    ids = [r[0].id for r in rows]
    lines: dict[int, list[InvoiceLine]] = {}
    if ids:
        for ln in ctx.db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id.in_(ids))
                                 .order_by(InvoiceLine.id)):
            lines.setdefault(ln.invoice_id, []).append(ln)
    invoices, props = [], {}
    for r in rows:
        row = _row(*r)
        inv_lines = lines.get(row.id, [])
        flags: list[str] = []
        for ln in inv_lines:
            flags += [f for f in line_flags(ln.meta) if f not in flags]
        invoices.append(RunInvoice(
            id=row.id, number=row.number, status=row.status, tenancy_id=row.tenancy_id,
            tenant_name=row.tenant_name, unit_label=row.unit_label,
            property_id=row.property_id, property_name=row.property_name,
            charges=row.charges, balance_bf=row.balance_bf,
            bf_provisional=row.bf_provisional, total=row.total,
            lines=[_line_out(ln) for ln in inv_lines], flags=flags,
        ))
        if row.status != "void":
            pt = props.setdefault(row.property_id, PropertyTotal(
                property_id=row.property_id, property_name=row.property_name,
                invoice_count=0, charges=ZERO))
            pt.invoice_count += 1
            pt.charges += row.charges
    return RunDetail(**summary.model_dump(), properties=list(props.values()),
                     invoices=invoices, flag_count=sum(1 for i in invoices if i.flags),
                     missing_count=runs.missing_count(ctx.db, run),
                     is_latest=runs.is_latest(ctx.db, run))


def _detail(ctx: CompanyContext, invoice_id: int) -> dict:
    data = invoice_detail(ctx.db, invoice_id)
    if data is None:
        raise DomainError(404, "not_found")
    return data


def _detail_out(data: dict) -> InvoiceDetail:
    t, u, p = data["tenant"], data["unit"], data["property"]
    return InvoiceDetail.model_validate({
        **data, "tenant_id": t["id"], "tenant_name": t["full_name"], "unit_id": u["id"],
        "unit_label": u["label"], "property_id": p["id"], "property_name": p["name"],
    })


# ---------------------------------------------------------------- billing runs

@router.get("/billing-runs", response_model=list[RunSummary])
def list_runs(ctx: Ctx) -> list[RunSummary]:
    return _run_summaries(ctx)


@router.post("/billing-runs", response_model=RunDetail, status_code=201)
def create_run(body: RunIn, ctx: CanBillingManage) -> RunDetail:
    period = body.period or runs.default_period(clock.today())
    run = runs.create_run(ctx.db, company_id=ctx.company_id, period=period,
                          actor_user_id=ctx.user.id)
    return _run_detail(ctx, run)


@router.get("/billing-runs/{run_id}", response_model=RunDetail)
def get_run(run_id: int, ctx: CanBillingView) -> RunDetail:
    return _run_detail(ctx, _get_run(ctx, run_id))


@router.post("/billing-runs/{run_id}/refresh", response_model=RunDetail)
def refresh_run(run_id: int, ctx: CanBillingManage) -> RunDetail:
    """Add drafts for active tenancies with no (non-void) invoice for the run period."""
    run = _get_run(ctx, run_id)
    runs.refresh_run(ctx.db, run, actor_user_id=ctx.user.id)
    return _run_detail(ctx, run)


class IssueIn(BaseModel):
    # the drafts to issue; omitted = every draft. The rest stay drafts in the run.
    invoice_ids: Annotated[list[int], Field(max_length=5000)] | None = None


@router.post("/billing-runs/{run_id}/issue", response_model=RunDetail)
def issue_run(run_id: int, ctx: CanBillingManage, sender: Sender,
              body: IssueIn | None = None) -> RunDetail:
    run = _get_run(ctx, run_id)
    runs.issue_run(ctx.db, run, actor_user_id=ctx.user.id, sender=sender,
                   invoice_ids=body.invoice_ids if body else None)
    return _run_detail(ctx, run)


# ---------------------------------------------------------------- invoices

@router.get("/invoices", response_model=list[InvoiceRow])
def list_invoices(ctx: CanBillingView, status: InvoiceStatus | None = None, period: date | None = None,
                  property_id: int | None = None, q: str | None = None) -> list[InvoiceRow]:
    stmt = _rows_stmt()
    if status:
        stmt = stmt.where(Invoice.status == status)
    if period:
        stmt = stmt.where(Invoice.period == period.replace(day=1))
    if property_id is not None:
        stmt = stmt.where(Property.id == property_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Invoice.number.ilike(like), Tenant.full_name.ilike(like),
                              Tenancy.account_number.ilike(like), Unit.label.ilike(like),
                              Property.name.ilike(like)))
    rows = ctx.db.execute(stmt.order_by(Invoice.period.desc(), Invoice.id.desc()))
    return [_row(*r) for r in rows]


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetail)
def get_invoice(invoice_id: int, ctx: CanBillingView) -> InvoiceDetail:
    return _detail_out(_detail(ctx, invoice_id))


@router.get("/invoices/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, ctx: CanBillingView) -> Response:
    data = _detail(ctx, invoice_id)
    return Response(render_invoice_pdf(data), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{pdf_filename(data)}"'})


def receipt_response(data: dict) -> Response:
    """The receipt PDF of a paid invoice; 409 invoice_not_paid otherwise."""
    if not is_paid(data):
        raise DomainError(409, "invoice_not_paid")
    return Response(render_receipt_pdf(data), media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{receipt_filename(data)}"'})


@router.get("/invoices/{invoice_id}/receipt")
def invoice_receipt(invoice_id: int, ctx: CanBillingView) -> Response:
    return receipt_response(_detail(ctx, invoice_id))


@router.post("/invoices/{invoice_id}/void", response_model=InvoiceDetail)
def void_invoice(invoice_id: int, body: VoidIn, ctx: CanInvoicesVoid) -> InvoiceDetail:
    inv = ctx.db.get(Invoice, invoice_id)
    if inv is None:
        raise DomainError(404, "not_found")
    # Voiding waives the invoice's late penalty, and waiving is admin-only.
    if "company_admin" not in ctx.roles and ctx.db.scalar(
            select(LatePenalty.id).where(LatePenalty.invoice_id == inv.id,
                                         LatePenalty.waived_at.is_(None)).limit(1)) is not None:
        raise DomainError(403, "penalty_void_admin_only")
    service.void_invoice(ctx.db, inv, reason=body.reason, actor_user_id=ctx.user.id)
    return _detail_out(_detail(ctx, invoice_id))


@router.post("/invoices/{invoice_id}/lines", response_model=LineOut, status_code=201)
def add_line(invoice_id: int, body: LineIn, ctx: CanInvoicesEdit) -> LineOut:
    inv = _lock_draft(ctx, invoice_id)
    amount = body.amount
    if amount is None:
        if body.quantity is None or body.rate is None:
            raise DomainError(422, "amount_required")
        amount = body.quantity * body.rate
    amount = money(amount)
    _check_amount(body.category, amount)
    ln = InvoiceLine(company_id=ctx.company_id, invoice_id=inv.id, category=body.category,
                     description=body.description, quantity=body.quantity, rate=body.rate,
                     amount=amount, meta={"manual": True})
    ctx.db.add(ln)
    ctx.db.flush()
    _audit(ctx, "invoice.line_added", "invoice_line", ln.id, _line_json(ln))
    return _line_out(ln)


@router.patch("/invoice-lines/{line_id}", response_model=LineOut)
def update_line(line_id: int, body: LinePatch, ctx: CanInvoicesEdit) -> LineOut:
    ln, _ = _get_line(ctx, line_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        return _line_out(ln)
    before = _line_json(ln)
    for k in ("description", "quantity", "rate"):
        if k in changes:
            setattr(ln, k, changes[k])
    if changes.get("amount") is not None:
        ln.amount = money(changes["amount"])
    elif ("quantity" in changes or "rate" in changes) and ln.quantity is not None \
            and ln.rate is not None:
        ln.amount = money(ln.quantity * ln.rate)
    _check_amount(ln.category, ln.amount)
    # Staff reviewed the line: flags cleared, and saving readings no longer recomputes it.
    ln.meta = {**{k: v for k, v in (ln.meta or {}).items() if k != "flags"}, "manual": True}
    flag_modified(ln, "meta")
    ctx.db.flush()
    _audit(ctx, "invoice.line_updated", "invoice_line", ln.id,
           {"from": before, "to": _line_json(ln)})
    return _line_out(ln)


@router.delete("/invoice-lines/{line_id}", status_code=204)
def delete_line(line_id: int, ctx: CanInvoicesEdit) -> Response:
    ln, _ = _get_line(ctx, line_id)
    data = _line_json(ln)
    ctx.db.delete(ln)
    ctx.db.flush()
    _audit(ctx, "invoice.line_deleted", "invoice_line", line_id, data)
    return Response(status_code=204)
