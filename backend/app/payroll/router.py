"""Payroll runs: monthly and supplementary runs, draft editing, approve and reopen."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select

from app.audit import write_audit
from app.auth.deps import CompanyContext
from app.emailer import OutboxSender, get_after_commit_sender
from app.errors import DomainError
from app.hr.deps import require_hr
from app.models import Company, Employee
from app.payroll import payments, payslip_pdf, runs
from app.payroll.schemas import (
    ItemPatch,
    LineAddIn,
    LineOut,
    LinePatch,
    MarkPaidIn,
    ManualItemIn,
    RunDetail,
    RunIn,
    RunOut,
)

router = APIRouter(prefix="/api/payroll", tags=["payroll"])

PayView = Annotated[CompanyContext, Depends(require_hr("payroll.view"))]
PayRun = Annotated[CompanyContext, Depends(require_hr("payroll.run"))]
PayApprove = Annotated[CompanyContext, Depends(require_hr("payroll.approve"))]
Sender = Annotated[OutboxSender, Depends(get_after_commit_sender)]  # queued in the request, sent after commit


@router.get("/runs", response_model=list[RunOut])
def list_runs(ctx: PayView):
    return runs.list_runs(ctx.db)


@router.post("/runs", response_model=RunOut, status_code=201)
def create_run(body: RunIn, ctx: PayRun):
    run = runs.create_run(ctx, body.year, body.month, body.kind)
    return runs.run_out(ctx.db, run)


@router.get("/runs/{payroll_run_id}", response_model=RunDetail)
def get_run(payroll_run_id: int, ctx: PayView):
    return runs.run_detail(ctx.db, runs.get_run(ctx.db, payroll_run_id))


@router.post("/runs/{payroll_run_id}/refresh", response_model=RunDetail)
def refresh_run(payroll_run_id: int, ctx: PayRun):
    return runs.run_detail(ctx.db, runs.refresh_run(ctx, payroll_run_id))


@router.post("/runs/{payroll_run_id}/lines", response_model=LineOut, status_code=201)
def add_line(payroll_run_id: int, body: LineAddIn, ctx: PayRun):
    return runs.line_detail(ctx.db, runs.add_line(ctx, payroll_run_id, body.employee_id))


@router.post("/runs/{payroll_run_id}/approve", response_model=RunOut)
def approve_run(payroll_run_id: int, ctx: PayApprove):
    return runs.run_out(ctx.db, runs.approve(ctx, payroll_run_id))


@router.post("/runs/{payroll_run_id}/reopen", response_model=RunOut)
def reopen_run(payroll_run_id: int, ctx: PayApprove):
    return runs.run_out(ctx.db, runs.reopen(ctx, payroll_run_id))


@router.patch("/lines/{payroll_line_id}", response_model=LineOut)
def patch_line(payroll_line_id: int, body: LinePatch, ctx: PayRun):
    return runs.line_detail(ctx.db, runs.set_skipped(ctx, payroll_line_id, body.skipped))


@router.post("/lines/{payroll_line_id}/items", response_model=LineOut, status_code=201)
def add_item(payroll_line_id: int, body: ManualItemIn, ctx: PayRun):
    return runs.line_detail(ctx.db, runs.add_item(ctx, payroll_line_id, body.model_dump()))


@router.patch("/line-items/{line_item_id}", response_model=LineOut)
def patch_item(line_item_id: int, body: ItemPatch, ctx: PayRun):
    return runs.line_detail(ctx.db, runs.update_item(ctx, line_item_id, body.amount))


@router.delete("/line-items/{line_item_id}", response_model=LineOut)
def delete_item(line_item_id: int, ctx: PayRun):
    return runs.line_detail(ctx.db, runs.delete_item(ctx, line_item_id))


# --- payslips --------------------------------------------------------------------------------


def _pdf(name: str, content: bytes) -> Response:
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{name}"'})


@router.get("/lines/{payroll_line_id}/payslip")
def line_payslip(payroll_line_id: int, ctx: PayView) -> Response:
    _, line = payslip_pdf.approved_line(ctx.db, payroll_line_id)
    if line.skipped:
        raise DomainError(409, "line_skipped")
    data = payslip_pdf.payslip_data(ctx.db, line.id)
    return _pdf(payslip_pdf.payslip_filename(data), payslip_pdf.render_payslip_pdf(data))


@router.get("/runs/{payroll_run_id}/payslips")
def run_payslips(payroll_run_id: int, ctx: PayView, per_page: Annotated[int, Query(ge=1, le=2)] = 1,
                 pay_method: str | None = None, property_id: int | None = None) -> Response:
    run = payslip_pdf.approved_run(ctx.db, payroll_run_id)
    lines = payslip_pdf.printable_lines(ctx.db, run, pay_method, property_id)
    if not lines:
        raise DomainError(404, "no_payslips")
    company = payslip_pdf.company_profile(ctx.db, run.company_id)
    datas = [payslip_pdf.payslip_data(ctx.db, l.id, company=company) for l in lines]
    return _pdf(payslip_pdf.payslips_filename(run), payslip_pdf.render_payslips_pdf(datas, per_page))


@router.post("/runs/{payroll_run_id}/email-payslips")
def email_payslips(payroll_run_id: int, ctx: PayApprove, sender: Sender) -> dict:
    run = payslip_pdf.approved_run(ctx.db, payroll_run_id)
    company = ctx.db.get(Company, ctx.company_id).name
    month = f"{date(run.year, run.month, 1):%B %Y}"
    queued = skipped = 0
    lines = payslip_pdf.printable_lines(ctx.db, run)
    # an address is contact info, not a frozen figure: fall back to the employee's current one
    missing = [l.employee_id for l in lines if not (l.snapshot or {}).get("email")]
    current = {i: e for i, e in ctx.db.execute(select(Employee.id, Employee.email)
                                  .where(Employee.id.in_(missing)))} if missing else {}
    for line in lines:
        snap = line.snapshot or {}
        to = snap.get("email") or current.get(line.employee_id)
        if not to:
            skipped += 1
            continue
        sender.send(to, f"Payslip {month} \u2013 {company}",
                    f"Dear {snap.get('full_name') or 'colleague'},\n\n"
                    f"Your payslip for {month} is attached to this email.\n\n{company}\n",
                    payroll_line_id=line.id)
        queued += 1
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="payroll.payslips.emailed", entity_type="payroll_run", entity_id=run.id,
                data={"queued": queued, "skipped_no_email": skipped})
    return {"queued": queued, "skipped_no_email": skipped}


# --- payment lists ---------------------------------------------------------------------------


@router.get("/runs/{payroll_run_id}/payment-list")
def payment_list(payroll_run_id: int, ctx: PayView, method: Literal["mpesa", "bank", "cash"],
                 format: Literal["csv", "xlsx", "pdf"] | None = None) -> Response:
    return payments.payment_list(ctx.db, payroll_run_id, method, format)


@router.post("/runs/{payroll_run_id}/mark-paid")
def mark_paid(payroll_run_id: int, body: MarkPaidIn, ctx: PayApprove) -> dict:
    return payments.mark_paid(ctx, payroll_run_id, body.method, body.line_ids, body.reference)
