from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.properties.schemas import Name
from app.tenants.schemas import MoneyOut

LineCategory = Literal["rent", "water", "power", "internet", "service_charge", "garbage",
                       "deposit", "damages", "other"]
LineMoney = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
# signed: 'other' / 'damages' lines may be credits (checked in the router)
LineAmount = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]


class RunIn(BaseModel):
    period: date | None = None  # 1st of the billed month; default: next month


class LineIn(BaseModel):
    category: LineCategory
    description: Name
    quantity: LineMoney | None = None
    rate: LineMoney | None = None
    amount: LineAmount | None = None  # default: quantity × rate (both required then)


class LinePatch(BaseModel):
    description: Name | None = None
    quantity: LineMoney | None = None
    rate: LineMoney | None = None
    amount: LineAmount | None = None  # omitted with quantity/rate changed: recomputed

    @field_validator("description")
    @classmethod
    def _nn(cls, v):
        if v is None:
            raise ValueError("cannot be null")
        return v


class VoidIn(BaseModel):
    reason: Name


class LineOut(BaseModel):
    id: int
    category: str
    description: str
    quantity: MoneyOut | None
    rate: MoneyOut | None
    amount: MoneyOut
    meta: dict[str, Any] | None
    flags: list[str]


class PaymentRef(BaseModel):
    id: int
    amount: MoneyOut
    paid_at: datetime
    method: str
    reference: str | None
    status: str


class InvoiceRow(BaseModel):
    """List row (GET /api/invoices) and the base of the detail."""

    id: int
    number: str | None
    kind: str
    status: str
    period: date
    billed_on: date | None
    due_on: date | None
    billing_run_id: int | None
    tenancy_id: int
    account_number: str
    tenant_id: int
    tenant_name: str
    unit_id: int
    unit_label: str
    property_id: int
    property_name: str
    charges: MoneyOut  # new charges only
    balance_bf: MoneyOut  # drafts: provisional (current tenancy balance)
    bf_provisional: bool
    total: MoneyOut
    paid: MoneyOut
    balance_due: MoneyOut


class TenantRef(BaseModel):
    id: int
    title: str | None
    full_name: str
    email: str | None
    phone: str | None


class InvoiceDetail(InvoiceRow):
    void_reason: str | None
    issued_at: datetime | None
    tenant: TenantRef
    lines: list[LineOut]
    payments: list[PaymentRef]
    flags: list[str]


class RunInvoice(BaseModel):
    id: int
    number: str | None
    status: str
    tenancy_id: int
    tenant_name: str
    unit_label: str
    property_id: int
    property_name: str
    charges: MoneyOut
    balance_bf: MoneyOut
    bf_provisional: bool
    total: MoneyOut
    lines: list[LineOut]
    flags: list[str]


class PropertyTotal(BaseModel):
    property_id: int
    property_name: str
    invoice_count: int
    charges: MoneyOut


class RunSummary(BaseModel):
    id: int
    period: date
    status: str
    created_at: datetime
    issued_at: datetime | None
    invoice_count: int
    charges: MoneyOut  # sum of new charges of the run's invoices (void excluded)


class RunDetail(RunSummary):
    properties: list[PropertyTotal]
    invoices: list[RunInvoice]
    flag_count: int  # invoices with at least one flag
    # tenancies the run must bill but has no invoice for yet (refresh adds them; issue is
    # refused with run_needs_refresh while this is above 0)
    missing_count: int = 0
    is_latest: bool = True  # only the latest run can be refreshed (409 run_not_latest)

