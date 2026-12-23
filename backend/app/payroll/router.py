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
from app.models import Company, EmailOutbox, Employee
from app.payroll import payments, payslip_pdf, reports, runs
from app.payroll.returns import service as returns_service
from app.payroll.schemas import (
    ItemPatch,
    LineAddIn,
    LineOut,
    LinePatch,
    ManualItemIn,
    MarkPaidIn,
    RunDetail,
    RunIn,
    RunOut,
)
from app.reports import pdf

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


# --- reports ---------------------------------------------------------------------------------

ReportFormat = Literal["json", "pdf"]


def _company_name(ctx: CompanyContext) -> str:
    return ctx.db.get(Company, ctx.company_id).name


@router.get("/reports/summary", response_model=list[reports.SummaryRow])
def summary_report(ctx: PayView, year: Annotated[int, Query(ge=2000, le=2100)],
                   format: ReportFormat = "json"):
    """Per month of `year`: headcount, gross, statutory deductions, employer contributions and
    net, summed over the month's approved and paid runs."""
    rows = reports.summary(ctx.db, year)
    if format == "pdf":
        return pdf.pdf_response(pdf.render(reports.summary_report(_company_name(ctx), year, rows)),
                                f"payroll-summary-{year}")
    return rows


@router.get("/reports/by-property", response_model=list[reports.PropertyRow])
def by_property_report(ctx: PayView, year: Annotated[int, Query(ge=2000, le=2100)],
                       month: Annotated[int, Query(ge=1, le=12)], format: ReportFormat = "json"):
    """One month's payroll per property (from each line's snapshot); unassigned staff are
    grouped under "Head office"."""
    rows = reports.by_property(ctx.db, year, month)
    if format == "pdf":
        return pdf.pdf_response(
            pdf.render(reports.by_property_report(_company_name(ctx), year, month, rows)),
            f"payroll-by-property-{year}-{month:02d}")
    return rows


@router.get("/reports/loans", response_model=list[reports.LoanRow])
def loans_report(ctx: PayView, format: ReportFormat = "json"):
    """Open staff loans and advances with their balances."""
    rows = reports.open_loans(ctx.db)
    if format == "pdf":
        return pdf.pdf_response(pdf.render(reports.loans_report(_company_name(ctx), rows)),
                                "payroll-loans")
    return rows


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


SEND_NOW = 20  # payslip emails delivered right after the request; the email job sends the rest


@router.post("/runs/{payroll_run_id}/email-payslips")
def email_payslips(payroll_run_id: int, ctx: PayApprove, sender: Sender,
                   resend: bool = False) -> dict:
    """Queue one payslip email per printable line with an address. Lines that already have a
    pending or sent payslip email are skipped (`skipped`) unless `resend`; a failed one is
    queued again. The first SEND_NOW go out right after the response, the rest with the email
    job."""
    run = payslip_pdf.approved_run(ctx.db, payroll_run_id)
    company = ctx.db.get(Company, ctx.company_id).name
    month = f"{date(run.year, run.month, 1):%B %Y}"
    queued = skipped = already = 0
    lines = payslip_pdf.printable_lines(ctx.db, run)
    if not resend and lines:
        emailed = set(ctx.db.scalars(select(EmailOutbox.payroll_line_id).where(
            EmailOutbox.payroll_line_id.in_([l.id for l in lines]),
            EmailOutbox.status != "failed")))
        already = sum(1 for l in lines if l.id in emailed)
        lines = [l for l in lines if l.id not in emailed]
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
                    payroll_line_id=line.id, deliver_now=queued < SEND_NOW)
        queued += 1
    out = {"queued": queued, "skipped": already, "skipped_no_email": skipped,
           "sending_later": max(queued - SEND_NOW, 0)}
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="payroll.payslips.emailed", entity_type="payroll_run", entity_id=run.id,
                data={**out, "resend": resend})
    return out


# --- payment lists ---------------------------------------------------------------------------


@router.get("/runs/{payroll_run_id}/payment-list")
def payment_list(payroll_run_id: int, ctx: PayView, method: Literal["mpesa", "bank", "cash"],
                 format: Literal["csv", "xlsx", "pdf"] | None = None) -> Response:
    return payments.payment_list(ctx.db, payroll_run_id, method, format)


@router.post("/runs/{payroll_run_id}/mark-paid")
def mark_paid(payroll_run_id: int, body: MarkPaidIn, ctx: PayApprove) -> dict:
    return payments.mark_paid(ctx, payroll_run_id, body.method, body.line_ids, body.reference)


# --- statutory returns -----------------------------------------------------------------------

Year = Annotated[int, Query(ge=2000, le=2100)]
Month = Annotated[int, Query(ge=1, le=12)]


@router.get("/returns")
def returns_overview(ctx: PayView, year: Year, month: Month) -> dict:
    """What can be filed for the month: per return the headcount, amount due and file rows."""
    return returns_service.overview(ctx.db, ctx.db.get(Company, ctx.company_id), year, month)


@router.get("/returns/summary")
def returns_summary(ctx: PayView, year: Year, month: Month) -> Response:
    """One PDF of what is due for the month and what needs attention."""
    content = returns_service.summary_pdf_bytes(
        ctx.db, ctx.db.get(Company, ctx.company_id), year, month)
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="payroll.return.downloaded", entity_type="payroll_return", entity_id=None,
                data={"year": year, "month": month, "key": "summary"})
    return pdf.pdf_response(content, f"returns-{year}-{month:02d}")


@router.get("/returns/{key}/file")
def return_file(key: str, ctx: PayView, year: Year, month: Month) -> Response:
    content, name, media = returns_service.build_file(
        ctx.db, ctx.db.get(Company, ctx.company_id), key, year, month)
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="payroll.return.downloaded", entity_type="payroll_return", entity_id=None,
                data={"year": year, "month": month, "key": key})
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
