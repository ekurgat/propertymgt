"""Expenses: /api/expenses."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, UploadFile

from app.auth.deps import CompanyContext, require_perm
from app.expenses import service
from app.expenses.schemas import (
    CategoryOut,
    ExpenseIn,
    ExpenseList,
    ExpenseOut,
    ExpensePatch,
    PayIn,
    VoidIn,
)
from app.tenants.documents import inline

router = APIRouter(prefix="/api/expenses", tags=["expenses"])

CanView = Annotated[CompanyContext, Depends(require_perm("expenses.view"))]
CanManage = Annotated[CompanyContext, Depends(require_perm("expenses.manage"))]


@router.get("", response_model=ExpenseList)
def list_expenses(ctx: CanView, date_from: date | None = None, date_to: date | None = None,
                  property_id: int | None = None, category: str | None = None,
                  state: Annotated[Literal["paid", "unpaid", "voided", "all"], Query()] = "all",
                  maintenance_request_id: int | None = None) -> ExpenseList:
    """Newest first. `all` is everything not voided; totals never count voided ones."""
    return service.rows(ctx, date_from=date_from, date_to=date_to, property_id=property_id,
                        category=category, state=state,
                        maintenance_request_id=maintenance_request_id)


@router.get("/categories", response_model=list[CategoryOut])
def categories(ctx: CanView) -> list[CategoryOut]:
    return service.categories(ctx)


@router.post("", response_model=ExpenseOut, status_code=201)
def create_expense(body: ExpenseIn, ctx: CanManage) -> ExpenseOut:
    return service.create(ctx, body.model_dump())


@router.patch("/{expense_id}", response_model=ExpenseOut)
def update_expense(expense_id: int, body: ExpensePatch, ctx: CanManage) -> ExpenseOut:
    return service.update(ctx, expense_id, body.model_dump(exclude_unset=True))


@router.post("/{expense_id}/pay", response_model=ExpenseOut)
def pay_expense(expense_id: int, body: PayIn, ctx: CanManage) -> ExpenseOut:
    return service.pay(ctx, expense_id, body.paid_on, body.pay_method, body.reference)


@router.post("/{expense_id}/void", response_model=ExpenseOut)
def void_expense(expense_id: int, body: VoidIn, ctx: CanManage) -> ExpenseOut:
    return service.void(ctx, expense_id, body.reason)


@router.put("/{expense_id}/receipt", response_model=ExpenseOut)
def upload_receipt(expense_id: int, file: UploadFile, ctx: CanManage) -> ExpenseOut:
    """415 receipt_type, 413 receipt_too_large."""
    return service.set_receipt(ctx, expense_id, file)


@router.get("/{expense_id}/receipt")
def view_receipt(expense_id: int, ctx: CanView) -> Response:
    data, content_type, name = service.get_receipt(ctx, expense_id)
    return Response(data, media_type=content_type,
                    headers={"Content-Disposition": inline(name),
                             "Cache-Control": "private, no-store",
                             "X-Content-Type-Options": "nosniff"})


@router.delete("/{expense_id}/receipt", response_model=ExpenseOut)
def delete_receipt(expense_id: int, ctx: CanManage) -> ExpenseOut:
    return service.remove_receipt(ctx, expense_id)
