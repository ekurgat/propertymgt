import csv
import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from app import clock
from app.auth.deps import CompanyContext, require_role
from app.errors import DomainError
from app.models import Company
from app.payments.router import payment_rows
from app.payments.schemas import PaymentRow
from app.reports import service
from app.tenants.schemas import MoneyOut

router = APIRouter(prefix="/api", tags=["reports"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
Format = Literal["json", "csv"]


class Occupancy(BaseModel):
    occupied: int
    total: int


class Unmatched(BaseModel):
    count: int
    amount: MoneyOut


class MonthFigures(BaseModel):
    month: date  # 1st of the month
    billed: MoneyOut
    collected: MoneyOut


class CollectedTrend(BaseModel):
    this_month_to_date: MoneyOut
    last_month_same_period: MoneyOut
    change_pct: int | None


class Dashboard(BaseModel):
    collected_this_month: MoneyOut
    billed_this_month: MoneyOut
    arrears_total: MoneyOut
    occupancy: Occupancy
    unmatched_payments: Unmatched
    next_billing_date: date
    recent_payments: list[PaymentRow]
    collections_by_month: list[MonthFigures]  # last 6 or 12 months, oldest first
    collected_trend: CollectedTrend


class ArrearsRow(BaseModel):
    tenancy_id: int
    tenant_id: int
    tenant_name: str
    account_number: str
    tenancy_status: str
    unit_id: int
    unit_label: str
    property_id: int
    property_name: str
    balance: MoneyOut
    days_0_30: MoneyOut
    days_31_60: MoneyOut
    days_61_90: MoneyOut
    days_90_plus: MoneyOut
    deposit_outstanding: MoneyOut


class CollectionsRow(BaseModel):
    month: date
    property_id: int
    property_name: str
    billed: MoneyOut
    collected: MoneyOut


class OccupancyRow(BaseModel):
    property_id: int
    property_name: str
    total_units: int
    occupied: int
    vacant: int
    occupancy_rate: MoneyOut  # percent, 2dp


CSV_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value, dumped):
    """Text cells that a spreadsheet would run as a formula get a leading `'` (CSV
    injection). Money (Decimal), numbers and dates are written as they are."""
    if isinstance(value, str) and value.startswith(CSV_FORMULA_START):
        return "'" + value
    return dumped


def _out(rows: list[BaseModel], fmt: Format, name: str, model: type[BaseModel]):
    """JSON list, or `text/csv` (columns = the model's fields) for ?format=csv."""
    if fmt == "json":
        return rows
    buf = io.StringIO()
    fields = list(model.model_fields)
    w = csv.writer(buf)
    w.writerow(fields)
    for r in rows:
        data = r.model_dump(mode="json")
        w.writerow([_csv_cell(getattr(r, f), data[f]) for f in fields])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/dashboard", response_model=Dashboard)
def dashboard(ctx: Ctx, months: int = 6) -> Dashboard:
    if months not in (6, 12):
        raise DomainError(422, "invalid_months")
    company = ctx.db.get(Company, ctx.company_id)
    data = service.dashboard(ctx.db, billing_day=company.billing_day, months_back=months)
    return Dashboard(**data, recent_payments=payment_rows(ctx.db, limit=5))


@router.get("/reports/arrears", response_model=list[ArrearsRow])
def arrears_report(ctx: Ctx, format: Format = "json"):
    """Tenancies owing money, with aging buckets (oldest-unpaid-first, deposit excluded)."""
    rows = [ArrearsRow(**r) for r in service.arrears(ctx.db)]
    return _out(rows, format, "arrears", ArrearsRow)


@router.get("/reports/collections", response_model=list[CollectionsRow])
def collections_report(
    ctx: Ctx, from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None, format: Format = "json",
):
    """Month × property: billed and collected. Default: the last 6 months."""
    last = (to or clock.today()).replace(day=1)
    first = (from_ or service.add_months(last, -5)).replace(day=1)
    if first > last:
        raise DomainError(422, "invalid_date_range")
    rows = [CollectionsRow(**r) for r in service.collections(ctx.db, first, last)]
    return _out(rows, format, "collections", CollectionsRow)


@router.get("/reports/occupancy", response_model=list[OccupancyRow])
def occupancy_report(ctx: Ctx, format: Format = "json"):
    rows = [OccupancyRow(**r) for r in service.occupancy(ctx.db)]
    return _out(rows, format, "occupancy", OccupancyRow)
