"""Tenant portal responses. Money is a 2dp string (MoneyOut)."""

from datetime import date, datetime

from pydantic import BaseModel

from app.tenants.schemas import MoneyOut


class PortalTenant(BaseModel):
    id: int
    title: str | None
    full_name: str
    email: str | None
    phone: str | None
    id_number: str | None
    emergency_name: str | None
    emergency_phone: str | None


class PortalCompany(BaseModel):
    name: str
    email: str | None
    phone: str | None
    paybill: str | None
    token_paybill: str | None
    has_logo: bool  # GET /api/portal/company/logo serves it


class PortalTenancy(BaseModel):
    id: int
    property_id: int
    property_name: str
    unit_id: int
    unit_label: str
    monthly_rent: MoneyOut
    start_date: date  # "since"
    end_date: date | None
    status: str
    account_number: str  # pay to `paybill` with this account number
    paybill: str | None
    balance: MoneyOut  # ledger balance; negative = credit


class PortalInvoiceRow(BaseModel):
    id: int
    number: str
    kind: str
    status: str  # open | closed (drafts and voids are never shown)
    period: date
    billed_on: date | None
    due_on: date | None
    tenancy_id: int
    account_number: str
    property_name: str
    unit_label: str
    rent: MoneyOut
    water: MoneyOut
    internet: MoneyOut
    service_charge: MoneyOut
    other: MoneyOut  # power, garbage, deposit, damages, other
    charges: MoneyOut  # new charges (sum of lines)
    balance_bf: MoneyOut
    total: MoneyOut  # balance_bf + charges
    paid: MoneyOut
    balance_due: MoneyOut


class PortalPayment(BaseModel):
    id: int
    paid_at: datetime
    amount: MoneyOut
    method: str
    reference: str | None
    tenancy_id: int
    property_name: str
    unit_label: str
    invoice_id: int | None
    invoice_number: str | None
    for_month: date | None  # period of the invoice the payment went to


class PortalOverview(BaseModel):
    tenant: PortalTenant
    company: PortalCompany
    tenancies: list[PortalTenancy]
    balance: MoneyOut  # sum over tenancies
    open_invoices: list[PortalInvoiceRow]
    recent_payments: list[PortalPayment]  # latest 5


class PortalInvoices(BaseModel):
    total_invoiced: MoneyOut  # new charges only, never B/F
    total_paid: MoneyOut  # matched payments
    outstanding: MoneyOut  # ledger balance over all tenancies
    invoices: list[PortalInvoiceRow]


class PortalLine(BaseModel):
    category: str
    description: str
    quantity: MoneyOut | None
    rate: MoneyOut | None
    amount: MoneyOut


class PortalInvoicePayment(BaseModel):
    """Matched payments only."""

    amount: MoneyOut
    paid_at: datetime
    method: str
    reference: str | None


class PortalInvoiceDetail(BaseModel):
    id: int
    number: str
    kind: str
    status: str
    period: date
    billed_on: date | None
    due_on: date | None
    issued_at: datetime | None
    account_number: str
    tenant_name: str
    property_name: str
    unit_label: str
    paybill: str | None
    token_paybill: str | None
    lines: list[PortalLine]
    payments: list[PortalInvoicePayment]
    charges: MoneyOut
    balance_bf: MoneyOut
    total: MoneyOut
    paid: MoneyOut
    balance_due: MoneyOut


class PortalPayments(BaseModel):
    total: MoneyOut
    count: int
    payments: list[PortalPayment]


class PortalReading(BaseModel):
    reading_date: date
    value: MoneyOut
    consumption: MoneyOut | None  # this reading − the previous one; None for the first


class PortalWaterTenancy(BaseModel):
    tenancy_id: int
    property_name: str
    unit_label: str
    start_date: date
    end_date: date | None
    readings: list[PortalReading]  # oldest first, opening reading → end_date
    total_consumption: MoneyOut


class PortalWater(BaseModel):
    tenancies: list[PortalWaterTenancy]
    total_consumption: MoneyOut
