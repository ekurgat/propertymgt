from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, PlainSerializer, field_validator

from app.properties.schemas import Money, Name, OptText

ChargeCategory = Literal["internet", "service_charge", "power", "garbage", "other"]

# Money in responses: string with 2 decimals (like default_rent).
MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


def _email(v):
    if isinstance(v, str):
        v = v.strip().lower()
        if not v:
            return None
        if "@" not in v:
            raise ValueError("invalid email")
    return v


def _account(v):
    if isinstance(v, str):
        v = v.strip().upper()
        return v or None
    return v


OptEmail = Annotated[str | None, BeforeValidator(_email)]
AccountNumber = Annotated[str | None, BeforeValidator(_account)]


def _reg(v):
    """Registration plates compare and display in one form: upper case, single spaces."""
    if isinstance(v, str):
        v = " ".join(v.split()).upper()
    return v


def _trim(v):
    return " ".join(v.split()) if isinstance(v, str) else v


class Vehicle(BaseModel):
    reg_number: Annotated[str, BeforeValidator(_reg), Field(min_length=2, max_length=20)]
    color: Annotated[str, BeforeValidator(_trim), Field(min_length=1, max_length=30)]


def _unique_regs(v: list[Vehicle]) -> list[Vehicle]:
    regs = [x.reg_number for x in v]
    if len(set(regs)) != len(regs):
        raise ValueError("the same registration number is listed twice")
    return v


Vehicles = Annotated[list[Vehicle], Field(max_length=10)]


class ChargeIn(BaseModel):
    category: ChargeCategory
    name: Name
    amount: Money


class TenantFields(BaseModel):
    title: OptText = None
    full_name: Name
    email: OptEmail = None
    phone: OptText = None
    id_number: OptText = None
    emergency_name: OptText = None
    emergency_phone: OptText = None
    vehicles: Vehicles = []

    @field_validator("vehicles")
    @classmethod
    def _vehicles(cls, v):
        return _unique_regs(v)


class EnrolIn(TenantFields):
    unit_id: int
    start_date: date
    monthly_rent: Money | None = None  # default: unit.default_rent
    deposit_amount: Money = Decimal(0)
    account_number: AccountNumber = None  # default: allocated from the company format
    charges: list[ChargeIn] = []
    opening_reading: Money | None = None
    invite: bool = False


class TenantPatch(BaseModel):
    title: OptText = None
    full_name: Name | None = None
    email: OptEmail = None
    phone: OptText = None
    id_number: OptText = None
    emergency_name: OptText = None
    emergency_phone: OptText = None
    vehicles: Vehicles | None = None  # the whole list; omit to leave unchanged

    @field_validator("vehicles")
    @classmethod
    def _vehicles(cls, v):
        if v is None:
            raise ValueError("vehicles cannot be null (send [] to clear)")
        return _unique_regs(v)

    @field_validator("full_name")
    @classmethod
    def _nn(cls, v):
        if v is None:
            raise ValueError("full_name cannot be null")
        return v


class TenancyPatch(BaseModel):
    monthly_rent: Money | None = None
    charges: list[ChargeIn] | None = None  # replaces all recurring charges

    @field_validator("monthly_rent", "charges")
    @classmethod
    def _nn(cls, v):
        if v is None:
            raise ValueError("cannot be null")
        return v


class EndIn(BaseModel):
    end_date: date
    final_reading: Money | None = None
    apply_deposit: bool = False


MoveOutCategory = Literal["damages", "other"]
MoveOutAmount = Annotated[Decimal, Field(gt=0, le=10_000_000, max_digits=12, decimal_places=2)]
MoveOutDescription = Annotated[Name, Field(min_length=1, max_length=200)]


class MoveOutChargeIn(BaseModel):
    category: MoveOutCategory
    description: MoveOutDescription
    amount: MoveOutAmount


class MoveOutChargePatch(BaseModel):
    category: MoveOutCategory | None = None
    description: MoveOutDescription | None = None
    amount: MoveOutAmount | None = None

    @field_validator("category", "description", "amount")
    @classmethod
    def _nn(cls, v):
        if v is None:
            raise ValueError("cannot be null")
        return v


class MoveOutChargeOut(BaseModel):
    id: int
    tenancy_id: int
    category: str
    description: str
    amount: MoneyOut
    invoice_id: int | None  # None while pending; the final invoice once billed
    created_at: datetime


class RefundIn(BaseModel):
    amount: PositiveMoney
    reason: Name


class ApplyDepositIn(BaseModel):
    amount: PositiveMoney | None = None  # default: the whole deposit held


class EnrolOut(BaseModel):
    tenant_id: int
    tenancy_id: int
    account_number: str
    invoice_id: int
    invoice_number: str
    invitation_id: int | None


class TenantListItem(BaseModel):
    id: int
    full_name: str
    email: str | None
    phone: str | None
    tenancy_id: int | None
    tenancy_status: str | None
    account_number: str | None
    unit_id: int | None
    unit_label: str | None
    property_id: int | None
    property_name: str | None
    balance: MoneyOut | None


class ChargeOut(BaseModel):
    id: int
    category: str
    name: str
    amount: MoneyOut


class AgreementOut(BaseModel):
    """The tenancy agreement's metadata (the file: GET /api/tenancies/{id}/agreement)."""

    filename: str
    content_type: str
    size: int
    uploaded_at: datetime


class TenancyOut(BaseModel):
    id: int
    tenant_id: int
    unit_id: int
    unit_label: str
    property_id: int
    property_name: str
    start_date: date
    end_date: date | None
    monthly_rent: MoneyOut
    deposit_amount: MoneyOut
    account_number: str
    status: str
    charges: list[ChargeOut]
    balance: MoneyOut
    deposit_held: MoneyOut
    agreement: AgreementOut | None = None  # None: no agreement attached


class TenantDetail(BaseModel):
    id: int
    title: str | None
    full_name: str
    email: str | None
    phone: str | None
    id_number: str | None
    emergency_name: str | None
    emergency_phone: str | None
    vehicles: list[Vehicle]
    has_portal_account: bool
    tenancies: list[TenancyOut]


class EndOut(BaseModel):
    tenancy: TenancyOut
    final_invoice_id: int | None  # None when the final invoice would have had no lines
    final_invoice_number: str | None
    deposit_applied: MoneyOut


class LedgerEntryOut(BaseModel):
    id: int
    entry_date: date
    entry_type: str
    category: str
    amount: MoneyOut
    description: str | None
    invoice_id: int | None
    payment_id: int | None
    balance: MoneyOut  # running balance after this entry
    # penalty_id / penalty_waived are filled in by the tenancy ledger endpoint only (set on a
    # late penalty's charge entry); the statement, apply-deposit and refund endpoints leave
    # the defaults.
    penalty_id: int | None = None
    penalty_waived: bool = False


class InvoiceSummary(BaseModel):
    id: int
    number: str | None
    kind: str
    period: date
    billed_on: date | None
    due_on: date | None
    status: str
    charges: MoneyOut
    balance_bf: MoneyOut
    total: MoneyOut
    paid: MoneyOut
    balance_due: MoneyOut


class PaymentOut(BaseModel):
    id: int
    amount: MoneyOut
    paid_at: datetime
    method: str
    reference: str | None
    payer_name: str | None
    status: str
    invoice_id: int | None


class ReadingOut(BaseModel):
    id: int
    reading_date: date
    value: MoneyOut
