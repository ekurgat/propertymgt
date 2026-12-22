import calendar
import csv
import io
from collections.abc import Callable
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app import clock
from app.auth.deps import CompanyContext, require_perm, require_role
from app.errors import DomainError
from app.maintenance import service as maintenance
from app.maintenance.schemas import MaintenanceReportRow
from app.maintenance.schemas import Status as MaintenanceStatus
from app.models import Company, MaintenanceRequest, Payment, Property, Tenancy, Unit
from app.payments.router import payment_rows
from app.payments.schemas import PaymentRow
from app.reports import finance, pdf, service
from app.reports.statement import statement_pdf, statement_rows
from app.tenants.schemas import LedgerEntryOut, MoneyOut

router = APIRouter(prefix="/api", tags=["reports"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanDashboardView = Annotated[CompanyContext, Depends(require_perm("dashboard.view"))]
CanReportsView = Annotated[CompanyContext, Depends(require_perm("reports.view"))]
CanTenantsView = Annotated[CompanyContext, Depends(require_perm("tenants.view"))]
Format = Literal["json", "csv", "pdf"]
StatementFormat = Literal["json", "pdf"]
TenancyFilter = Literal["active", "ended", "all"]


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
    open_maintenance: int  # open + in_progress requests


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


def _out(rows: list[BaseModel], fmt: Format, name: str, model: type[BaseModel],
         pdf_report: Callable[[], pdf.Report] | None = None):
    """JSON list, `text/csv` (columns = the model's fields) for ?format=csv, or the report
    PDF built by `pdf_report` for ?format=pdf."""
    if fmt == "json":
        return rows
    if fmt == "pdf":
        return pdf.pdf_response(pdf.render(pdf_report()), name)
    buf = io.StringIO()
    fields = list(model.model_fields)
    w = csv.writer(buf)
    w.writerow(fields)
    for r in rows:
        data = r.model_dump(mode="json")
        w.writerow([_csv_cell(getattr(r, f), data[f]) for f in fields])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


def _company_name(ctx: CompanyContext) -> str:
    return ctx.db.get(Company, ctx.company_id).name


def _scope(ctx: CompanyContext, property_id: int | None) -> list[str]:
    """Checks a report's ?property_id (404 when unknown or another company's: RLS hides it)
    and returns the PDF subtitle line naming the property; [] for the whole company."""
    if property_id is None:
        return []
    prop = ctx.db.get(Property, property_id)
    if prop is None:
        raise DomainError(404, "not_found")
    return [f"Property: {prop.name}"]


def _of(rows: list, property_id: int | None) -> list:
    """`rows` (dicts with a property_id) for one property, or all of them."""
    return rows if property_id is None else [r for r in rows if r["property_id"] == property_id]


def _report(ctx: CompanyContext, title: str, subtitle: list[str], *blocks) -> pdf.Report:
    return pdf.Report(company_name=_company_name(ctx), title=title, subtitle=subtitle,
                      blocks=list(blocks))


@router.get("/dashboard", response_model=Dashboard)
def dashboard(ctx: CanDashboardView, months: int = 6, property_id: int | None = None) -> Dashboard:
    """The company's dashboard, or one property's with ?property_id. Suspense, the next
    billing date and the open-maintenance count (sidebar badge) stay company-wide."""
    if months not in (6, 12):
        raise DomainError(422, "invalid_months")
    conds = []
    if property_id is not None:
        if ctx.db.get(Property, property_id) is None:  # RLS: another company's is unseen
            raise DomainError(404, "not_found")
        conds.append(Payment.tenancy_id.in_(
            select(Tenancy.id).join(Unit, Unit.id == Tenancy.unit_id)
            .where(Unit.property_id == property_id)))
    company = ctx.db.get(Company, ctx.company_id)
    data = service.dashboard(ctx.db, billing_day=company.billing_day, months_back=months,
                             property_id=property_id)
    return Dashboard(**data, recent_payments=payment_rows(ctx.db, *conds, limit=5),
                     open_maintenance=maintenance.open_counts(ctx.db)[0])


# ------------------------------------------------------------------ existing reports

ARREARS_MONEY = ("balance", *service.BUCKETS, "deposit_outstanding")


@router.get("/reports/arrears", response_model=list[ArrearsRow])
def arrears_report(ctx: CanReportsView, property_id: int | None = None, format: Format = "json"):
    """Tenancies owing money, with aging buckets (oldest-unpaid-first, deposit excluded)."""
    scope = _scope(ctx, property_id)
    rows = [ArrearsRow(**r) for r in _of(service.arrears(ctx.db), property_id)]

    def report():
        cols = [pdf.Col("tenant_name", "Tenant", width=2), pdf.Col("account_number", "Account"),
                pdf.Col("property_name", "Property", width=1.6),
                pdf.Col("unit_label", "Unit", width=0.7),
                pdf.Col("tenancy_status", "Status", "label", 0.8),
                pdf.Col("balance", "Balance", "money"),
                pdf.Col("days_0_30", "0-30 days", "money"),
                pdf.Col("days_31_60", "31-60 days", "money"),
                pdf.Col("days_61_90", "61-90 days", "money"),
                pdf.Col("days_90_plus", "90+ days", "money"),
                pdf.Col("deposit_outstanding", "Deposit due", "money")]
        return _report(ctx, "Tenant arrears and ageing", [*scope, pdf.as_at_label()],
                       pdf.table_from(rows, cols, totals=pdf.sum_fields(rows, ARREARS_MONEY)))

    return _out(rows, format, "arrears", ArrearsRow, report)


@router.get("/reports/collections", response_model=list[CollectionsRow])
def collections_report(
    ctx: CanReportsView, from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None, property_id: int | None = None, format: Format = "json",
):
    """Month × property: billed and collected. Default: the last 6 months."""
    scope = _scope(ctx, property_id)
    last = (to or clock.today()).replace(day=1)
    first = (from_ or service.add_months(last, -5)).replace(day=1)
    if first > last:
        raise DomainError(422, "invalid_date_range")
    rows = [CollectionsRow(**r)
            for r in _of(service.collections(ctx.db, first, last), property_id)]

    def report():
        cols = [pdf.Col("month", "Month", "month"),
                pdf.Col("property_name", "Property", width=2.5),
                pdf.Col("billed", "Billed", "money"), pdf.Col("collected", "Collected", "money")]
        sub = f"{pdf.fmt_month(first)} to {pdf.fmt_month(last)}"
        return _report(ctx, "Rent collection", [*scope, sub],
                       pdf.table_from(rows, cols,
                                      totals=pdf.sum_fields(rows, ("billed", "collected"))))

    return _out(rows, format, "collections", CollectionsRow, report)


@router.get("/reports/occupancy", response_model=list[OccupancyRow])
def occupancy_report(ctx: CanReportsView, property_id: int | None = None, format: Format = "json"):
    scope = _scope(ctx, property_id)
    rows = [OccupancyRow(**r) for r in _of(service.occupancy(ctx.db), property_id)]

    def report():
        cols = [pdf.Col("property_name", "Property", width=3),
                pdf.Col("total_units", "Units", "int"), pdf.Col("occupied", "Occupied", "int"),
                pdf.Col("vacant", "Vacant", "int"), pdf.Col("occupancy_rate", "Occupancy", "pct")]
        units = sum(r.total_units for r in rows)
        occupied = sum(r.occupied for r in rows)
        totals = {"total_units": units, "occupied": occupied, "vacant": units - occupied,
                  "occupancy_rate": service.percent(occupied, units) or service.ZERO}
        return _report(ctx, "Occupancy and vacancy", [*scope, pdf.as_at_label()],
                       pdf.table_from(rows, cols, totals=totals))

    return _out(rows, format, "occupancy", OccupancyRow, report)


# ------------------------------------------------------------------ new reports

class TenantRegisterRow(BaseModel):
    tenant_id: int
    tenant_name: str
    phone: str | None
    email: str | None
    id_number: str | None
    vehicles: str  # "KDA 123A (White); KCB 9X (Blue)", "" when none
    tenancy_id: int | None
    account_number: str | None
    property_id: int | None
    property_name: str | None
    unit_id: int | None
    unit_label: str | None
    start_date: date | None
    end_date: date | None
    monthly_rent: MoneyOut | None
    deposit_amount: MoneyOut | None
    status: str  # active | ended | none
    balance: MoneyOut


@router.get("/reports/tenant-register", response_model=list[TenantRegisterRow])
def tenant_register_report(ctx: CanReportsView, status: TenancyFilter = "active",
                           property_id: int | None = None, format: Format = "json"):
    """One row per tenancy; with status=all also tenants without any tenancy (those belong
    to no property, so a property filter leaves them out)."""
    scope = _scope(ctx, property_id)
    rows = [TenantRegisterRow(**r)
            for r in _of(service.tenant_register(ctx.db, status), property_id)]

    def report():
        cols = [pdf.Col("tenant_name", "Tenant", width=1.8), pdf.Col("phone", "Phone", width=1.2),
                pdf.Col("id_number", "ID no.", width=0.9),
                pdf.Col("vehicles", "Vehicles", width=1.4),
                pdf.Col("account_number", "Account", width=1),
                pdf.Col("property_name", "Property", width=1.5),
                pdf.Col("unit_label", "Unit", width=0.6),
                pdf.Col("start_date", "Start", "date", 0.9),
                pdf.Col("end_date", "End", "date", 0.9),
                pdf.Col("monthly_rent", "Rent", "money"),
                pdf.Col("status", "Status", "label", 0.7),
                pdf.Col("balance", "Balance", "money")]
        sub = f"{len(rows)} records · tenancies: {status} · {pdf.as_at_label()}"
        rent = sum((r.monthly_rent or service.ZERO for r in rows), service.ZERO)
        return _report(ctx, "Tenant register", [*scope, sub], pdf.table_from(
            rows, cols, totals={"monthly_rent": rent, **pdf.sum_fields(rows, ("balance",))}))

    return _out(rows, format, "tenant-register", TenantRegisterRow, report)


class RentRollRow(BaseModel):
    property_id: int
    property_name: str
    unit_id: int
    unit_label: str
    unit_type: str
    occupied: bool
    tenant_id: int | None
    tenant_name: str | None
    account_number: str | None
    start_date: date | None
    monthly_rent: MoneyOut
    recurring_charges: MoneyOut
    expected_monthly: MoneyOut
    default_rent: MoneyOut
    balance: MoneyOut


ROLL_MONEY = ("monthly_rent", "recurring_charges", "expected_monthly", "balance")


@router.get("/reports/rent-roll", response_model=list[RentRollRow])
def rent_roll_report(ctx: CanReportsView, property_id: int | None = None, format: Format = "json"):
    """One row per active unit of an active property, vacant units included."""
    scope = _scope(ctx, property_id)
    rows = [RentRollRow(**r) for r in service.rent_roll(ctx.db, property_id)]

    def report():
        cols = [pdf.Col("property_name", "Property", width=1.6),
                pdf.Col("unit_label", "Unit", width=0.7),
                pdf.Col("unit_type", "Type", "label", 1),
                pdf.Col("tenant_name", "Tenant", width=1.8),
                pdf.Col("account_number", "Account", width=1),
                pdf.Col("monthly_rent", "Rent", "money"),
                pdf.Col("recurring_charges", "Other charges", "money"),
                pdf.Col("expected_monthly", "Expected", "money"),
                pdf.Col("balance", "Balance", "money")]
        vacant = [r for r in rows if not r.occupied]
        potential = sum((r.default_rent for r in vacant), service.ZERO)
        sub = [(f"{pdf.as_at_label()} · {len(rows)} units, {len(rows) - len(vacant)} occupied,"
               f" {len(vacant)} vacant"),
               f"Vacant-unit potential (asking rent): KSh {pdf.fmt_money(potential)} a month"]
        sub[:0] = scope
        return _report(ctx, "Rent roll", sub, pdf.table_from(
            rows, cols, totals=pdf.sum_fields(rows, ROLL_MONEY)))

    return _out(rows, format, "rent-roll", RentRollRow, report)


class DepositRow(BaseModel):
    tenancy_id: int
    tenant_id: int
    tenant_name: str
    account_number: str
    property_name: str
    unit_label: str
    status: str
    deposit_required: MoneyOut
    deposit_paid: MoneyOut
    deposit_outstanding: MoneyOut
    deposit_applied: MoneyOut
    deposit_refunded: MoneyOut
    deposit_held: MoneyOut


@router.get("/reports/deposits", response_model=list[DepositRow])
def deposits_report(ctx: CanReportsView, status: TenancyFilter = "all", property_id: int | None = None,
                    format: Format = "json"):
    """Security deposits (derivation: `service.deposits`)."""
    scope = _scope(ctx, property_id)
    rows = [DepositRow(**r) for r in _of(service.deposits(ctx.db, status), property_id)]

    def report():
        cols = [pdf.Col("tenant_name", "Tenant", width=1.8),
                pdf.Col("account_number", "Account", width=1),
                pdf.Col("property_name", "Property", width=1.5),
                pdf.Col("unit_label", "Unit", width=0.6),
                pdf.Col("status", "Status", "label", 0.7),
                pdf.Col("deposit_required", "Required", "money"),
                pdf.Col("deposit_paid", "Paid", "money"),
                pdf.Col("deposit_outstanding", "Outstanding", "money"),
                pdf.Col("deposit_applied", "Applied", "money"),
                pdf.Col("deposit_refunded", "Refunded", "money"),
                pdf.Col("deposit_held", "Held", "money")]
        sub = f"Tenancies: {status} · {pdf.as_at_label()}"
        return _report(ctx, "Security deposits", [*scope, sub], pdf.table_from(
            rows, cols, totals=pdf.sum_fields(rows, service.DEPOSIT_TOTALS)))

    return _out(rows, format, "deposits", DepositRow, report)


class Portfolio(BaseModel):
    properties: int
    units: int
    occupied: int
    vacant: int
    occupancy_rate: MoneyOut  # percent, 2dp
    expected_monthly: MoneyOut
    billed_this_month: MoneyOut
    collected_this_month: MoneyOut
    collection_rate: MoneyOut | None  # percent, 2dp; null when nothing was billed
    arrears_total: MoneyOut
    arrears_90_plus: MoneyOut
    deposits_held: MoneyOut
    open_maintenance: int
    urgent_maintenance: int


class ExecutiveProperty(BaseModel):
    property_id: int
    property_name: str
    units: int
    occupied: int
    occupancy_rate: MoneyOut
    expected_monthly: MoneyOut
    billed_this_month: MoneyOut
    collected_this_month: MoneyOut
    arrears: MoneyOut


class Executive(BaseModel):
    as_at: date
    portfolio: Portfolio
    properties: list[ExecutiveProperty]
    collections_by_month: list[MonthFigures]


EXEC_MONEY = ("expected_monthly", "billed_this_month", "collected_this_month", "arrears")


def _executive_pdf(ctx: CompanyContext, data: Executive, scope: list[str]) -> pdf.Report:
    p = data.portfolio
    rate = "-" if p.collection_rate is None else f"{p.collection_rate:.2f}%"
    kpis = pdf.Kpis(title="Portfolio", per_row=4, items=[
        ("Properties", str(p.properties)), ("Units", str(p.units)),
        ("Occupied / vacant", f"{p.occupied} / {p.vacant}"),
        ("Occupancy", f"{p.occupancy_rate:.2f}%"),
        ("Expected monthly", f"KSh {pdf.fmt_money(p.expected_monthly)}"),
        ("Billed this month", f"KSh {pdf.fmt_money(p.billed_this_month)}"),
        ("Collected this month", f"KSh {pdf.fmt_money(p.collected_this_month)}"),
        ("Collection rate", rate),
        ("Arrears", f"KSh {pdf.fmt_money(p.arrears_total)}"),
        ("Arrears 90+ days", f"KSh {pdf.fmt_money(p.arrears_90_plus)}"),
        ("Deposits held", f"KSh {pdf.fmt_money(p.deposits_held)}"),
        ("Open requests (urgent)", f"{p.open_maintenance} ({p.urgent_maintenance})"),
    ])
    props = data.properties
    units = sum(r.units for r in props)
    occupied = sum(r.occupied for r in props)
    prop_cols = [pdf.Col("property_name", "Property", width=2.2),
                 pdf.Col("units", "Units", "int", 0.6),
                 pdf.Col("occupied", "Occupied", "int", 0.7),
                 pdf.Col("occupancy_rate", "Occupancy", "pct", 0.9),
                 pdf.Col("expected_monthly", "Expected", "money"),
                 pdf.Col("billed_this_month", "Billed", "money"),
                 pdf.Col("collected_this_month", "Collected", "money"),
                 pdf.Col("arrears", "Arrears", "money")]
    prop_table = pdf.table_from(props, prop_cols, title="Properties", totals={
        "units": units, "occupied": occupied,
        "occupancy_rate": service.percent(occupied, units) or service.ZERO,
        **pdf.sum_fields(props, EXEC_MONEY)})
    month_cols = [pdf.Col("month", "Month", "month"), pdf.Col("billed", "Billed", "money"),
                  pdf.Col("collected", "Collected", "money")]
    month_table = pdf.table_from(
        data.collections_by_month, month_cols, title="Last 6 months",
        totals=pdf.sum_fields(data.collections_by_month, ("billed", "collected")))
    return _report(ctx, "Executive summary", [*scope, pdf.as_at_label(data.as_at)], kpis,
                   prop_table, month_table)


@router.get("/reports/executive", response_model=Executive)
def executive_report(ctx: CanReportsView, property_id: int | None = None, format: Format = "json"):
    """Executive summary (`service.executive`), for the company or one property.
    csv = the per-property table."""
    scope = _scope(ctx, property_id)
    open_n, urgent_n = maintenance.open_counts(ctx.db, property_id)
    data = Executive(**service.executive(ctx.db, open_maintenance=open_n,
                                         urgent_maintenance=urgent_n, property_id=property_id))
    if format == "json":
        return data
    return _out(data.properties, format, "executive", ExecutiveProperty,
                lambda: _executive_pdf(ctx, data, scope))


@router.get("/reports/maintenance", response_model=list[MaintenanceReportRow])
def maintenance_report(
    ctx: CanReportsView, from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None, status: MaintenanceStatus | None = None,
    property_id: int | None = None, format: Format = "json",
):
    """Requests created on Nairobi dates from..to (default: the 90 days up to today), newest
    first, with days_open (to resolved_at, or to today while unresolved)."""
    last = to or clock.today()
    first = from_ or last - timedelta(days=90)
    if first > last:
        raise DomainError(422, "invalid_date_range")
    scope = _scope(ctx, property_id)
    conds = list(maintenance.created_between(first, last))
    if property_id is not None:
        conds.append(MaintenanceRequest.property_id == property_id)
    if status is not None:
        conds.append(MaintenanceRequest.status == status)
    rows = [MaintenanceReportRow(**r) for r in maintenance.rows(ctx.db, *conds)]

    def report():
        cols = [pdf.Col("created_at", "Reported", "date", 0.9),
                pdf.Col("title", "Title", width=2.2),
                pdf.Col("kind", "Kind", "label", 0.9), pdf.Col("category", "Category", "label"),
                pdf.Col("priority", "Priority", "label", 0.7),
                pdf.Col("property_name", "Property", width=1.4),
                pdf.Col("unit_label", "Unit", width=0.6),
                pdf.Col("status", "Status", "label", 0.8),
                pdf.Col("assigned_to", "Assigned to", width=1.1),
                pdf.Col("days_open", "Days open", "int", 0.7)]
        period = f"{pdf.fmt_day(first)} to {pdf.fmt_day(last)}"
        sub = [*scope, period + (f" · status: {status}" if status else ""),
               *maintenance.summary([r.model_dump() for r in rows])]
        return _report(ctx, "Complaints and maintenance", sub, pdf.table_from(rows, cols))

    return _out(rows, format, "maintenance", MaintenanceReportRow, report)


# ------------------------------------------------------------------ statement of account

@router.get("/tenancies/{tenancy_id}/statement", response_model=list[LedgerEntryOut])
def tenancy_statement(
    tenancy_id: int, ctx: CanTenantsView, from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None, format: StatementFormat = "json",
):
    """Ledger rows dated from..to after an opening-balance row (`app.reports.statement`)."""
    t = ctx.db.get(Tenancy, tenancy_id)  # RLS hides other companies' rows
    if t is None:
        raise DomainError(404, "not_found")
    rows = statement_rows(ctx.db, t, from_, to)
    if format == "pdf":
        return pdf.pdf_response(statement_pdf(ctx.db, t, rows, from_, to),
                                f"statement-{pdf.safe_name(t.account_number)}")
    return rows


# ------------------------------------------------------------------ profit and loss

class StatementLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    label: str
    amount: MoneyOut


class ProfitLossOut(BaseModel):
    date_from: date
    date_to: date
    income: list[StatementLine]
    income_total: MoneyOut
    expenses: list[StatementLine]
    staff: list[StatementLine]
    costs_total: MoneyOut
    net: MoneyOut
    margin_pct: MoneyOut | None  # percent of income; null when there was no income
    warnings: list[str]


def _month_bounds(today: date) -> tuple[date, date]:
    return today.replace(day=1), today.replace(day=calendar.monthrange(today.year, today.month)[1])


def _statement_csv(rows: list[tuple], name: str) -> Response:
    """(section, code, label, amount) rows as a CSV download."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["section", "code", "label", "amount"])
    for section, code, label, amount in rows:
        w.writerow([section, code, label, f"{amount:.2f}"])
    return Response(buf.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{name}.csv"'})


def _statement_period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """The requested period (default: this Nairobi month), checked."""
    first, last = _month_bounds(clock.today())
    first, last = date_from or first, date_to or last
    finance.check_period(first, last)
    return first, last


def _pnl_csv(out: ProfitLossOut) -> Response:
    rows = [("income", x.code, x.label, x.amount) for x in out.income]
    rows.append(("total", "income_total", "Total income", out.income_total))
    rows += [("costs", x.code, x.label, x.amount) for x in (*out.expenses, *out.staff)]
    rows.append(("total", "costs_total", "Total costs", out.costs_total))
    rows.append(("total", "net", _net_label(out), out.net))
    if out.margin_pct is not None:
        rows.append(("total", "margin_pct", "Margin %", out.margin_pct))
    return _statement_csv(rows, "profit-loss")


def _net_label(out: ProfitLossOut) -> str:
    return "Net loss" if out.net < 0 else "Net profit"


# Statement PDFs show every negative amount in brackets (`pdf.fmt_accounts`); CSVs stay signed.
STATEMENT_COLS = [pdf.Col("label", "Item", width=4), pdf.Col("amount", "KSh", "accounts")]


def _pnl_pdf(ctx: CompanyContext, out: ProfitLossOut, scope: list[str]) -> pdf.Report:
    cols = STATEMENT_COLS
    income = pdf.table_from([{"label": x.label, "amount": x.amount} for x in out.income], cols,
                            totals={"amount": out.income_total}, totals_label="Total income",
                            title="Income")
    costs = pdf.table_from(
        [{"label": x.label, "amount": x.amount} for x in (*out.expenses, *out.staff)], cols,
        totals={"amount": out.costs_total}, totals_label="Total costs", title="Costs")
    shown = pdf.fmt_accounts(out.net)
    margin = (f"Margin: {out.margin_pct:.2f}% of income" if out.margin_pct is not None
              else "Margin: not shown (no income)")
    result = pdf.Table(columns=cols, rows=[[margin, ""]], totals=[_net_label(out), shown],
                       title="Result")
    sub = [*scope, f"{pdf.fmt_day(out.date_from)} to {pdf.fmt_day(out.date_to)} · accrual basis",
           *out.warnings]
    return _report(ctx, "Profit and loss", sub, income, costs, result)


@router.get("/reports/profit-loss", response_model=ProfitLossOut)
def profit_loss_report(ctx: CanReportsView, date_from: date | None = None,
                       date_to: date | None = None, property_id: int | None = None,
                       format: Format = "json"):
    """Accrual profit and loss for the period (default: this Nairobi month); derivation in
    `app.reports.finance`. csv: one row per line then the totals."""
    first, last = _statement_period(date_from, date_to)
    scope = _scope(ctx, property_id)
    hr = bool(ctx.db.get(Company, ctx.company_id).hr_enabled)
    out = ProfitLossOut(date_from=first, date_to=last,
                        **finance.profit_and_loss(ctx.db, first, last, property_id,
                                                  hr_enabled=hr,
                                                  can_see_payroll=ctx.can("payroll.view")))
    if format == "csv":
        return _pnl_csv(out)
    if format == "pdf":
        return pdf.pdf_response(pdf.render(_pnl_pdf(ctx, out, scope)), "profit-loss")
    return out


# ------------------------------------------------------------------ cashflow

class CashflowOut(BaseModel):
    date_from: date
    date_to: date
    money_in: list[StatementLine]
    in_total: MoneyOut
    money_out: list[StatementLine]
    out_total: MoneyOut
    net_movement: MoneyOut
    opening: MoneyOut | None  # null without a recorded opening balance, or for one property
    closing: MoneyOut | None
    deposits_held: MoneyOut  # memo: tenants' money inside the cash
    notes: list[str]


def _cashflow_csv(out: CashflowOut) -> Response:
    rows = [("in", x.code, x.label, x.amount) for x in out.money_in]
    rows.append(("total", "in_total", "Total money in", out.in_total))
    rows += [("out", x.code, x.label, x.amount) for x in out.money_out]
    rows.append(("total", "out_total", "Total money out", out.out_total))
    rows.append(("total", "net_movement", "Net cash movement", out.net_movement))
    if out.opening is not None and out.closing is not None:
        rows.append(("total", "opening", "Opening cash", out.opening))
        rows.append(("total", "closing", "Closing cash", out.closing))
    rows.append(("memo", "deposits_held", "Tenant deposits held today", out.deposits_held))
    return _statement_csv(rows, "cashflow")


def _cashflow_pdf(ctx: CompanyContext, out: CashflowOut, scope: list[str]) -> pdf.Report:
    cols = STATEMENT_COLS

    def table(lines, total, label, title):
        return pdf.table_from([{"label": x.label, "amount": x.amount} for x in lines], cols,
                              totals={"amount": total}, totals_label=label, title=title)

    money_in = table(out.money_in, out.in_total, "Total money in", "Money in")
    money_out = table(out.money_out, out.out_total, "Total money out", "Money out")
    shown = pdf.fmt_accounts(out.net_movement)
    extra = []
    if out.opening is not None and out.closing is not None:
        line = (f"Opening cash {pdf.fmt_accounts(out.opening)} · "
                f"closing cash {pdf.fmt_accounts(out.closing)}")
        extra = [[line, ""]]
    extra = extra or [["Opening and closing cash: not shown", ""]]
    extra.append([f"Tenant deposits held today: {pdf.fmt_accounts(out.deposits_held)}", ""])
    result = pdf.Table(columns=cols, rows=extra, totals=["Net cash movement", shown],
                       title="Result")
    sub = [*scope, f"{pdf.fmt_day(out.date_from)} to {pdf.fmt_day(out.date_to)} · cash basis",
           *out.notes]
    return _report(ctx, "Cashflow statement", sub, money_in, money_out, result)


@router.get("/reports/cashflow", response_model=CashflowOut)
def cashflow_report(ctx: CanReportsView, date_from: date | None = None,
                    date_to: date | None = None, property_id: int | None = None,
                    format: Format = "json"):
    """Cash-basis statement for the period (default: this Nairobi month); derivation in
    `app.reports.finance`. csv: one row per line then the totals."""
    first, last = _statement_period(date_from, date_to)
    scope = _scope(ctx, property_id)
    co = ctx.db.get(Company, ctx.company_id)
    opening = None
    if co.opening_cash_balance is not None and co.opening_cash_date is not None:
        opening = (co.opening_cash_balance, co.opening_cash_date)
    out = CashflowOut(date_from=first, date_to=last,
                      **finance.cashflow(ctx.db, first, last, property_id, opening=opening,
                                         can_see_payroll=ctx.can("payroll.view")))
    if format == "csv":
        return _cashflow_csv(out)
    if format == "pdf":
        return pdf.pdf_response(pdf.render(_cashflow_pdf(ctx, out, scope)), "cashflow")
    return out
