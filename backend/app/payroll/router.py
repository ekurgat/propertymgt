"""Payroll runs: monthly and supplementary runs, draft editing, approve and reopen."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.deps import CompanyContext
from app.hr.deps import require_hr
from app.payroll import runs
from app.payroll.schemas import (
    ItemPatch,
    LineAddIn,
    LineOut,
    LinePatch,
    ManualItemIn,
    RunDetail,
    RunIn,
    RunOut,
)

router = APIRouter(prefix="/api/payroll", tags=["payroll"])

PayView = Annotated[CompanyContext, Depends(require_hr("payroll.view"))]
PayRun = Annotated[CompanyContext, Depends(require_hr("payroll.run"))]
PayApprove = Annotated[CompanyContext, Depends(require_hr("payroll.approve"))]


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
