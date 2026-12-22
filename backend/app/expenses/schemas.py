"""Request and response shapes for expenses."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.properties.schemas import Name, OptText
from app.tenants.schemas import MoneyOut, PositiveMoney

# (code, label) in display order; staff_costs is offered only while HR is off.
CATEGORIES: tuple[tuple[str, str], ...] = (
    ("repairs", "Repairs"),
    ("supplies", "Supplies"),
    ("utilities", "Utilities"),
    ("security", "Security"),
    ("cleaning", "Cleaning"),
    ("garbage", "Garbage collection"),
    ("insurance", "Insurance"),
    ("rates_licences", "Rates and licences"),
    ("professional_fees", "Professional fees"),
    ("transport", "Transport"),
    ("office", "Office"),
    ("bank_charges", "Bank charges"),
    ("other", "Other"),
    ("statutory_remittance", "Statutory remittance (PAYE, NSSF, SHIF, Housing Levy)"),
    ("staff_costs", "Staff costs"),
)
CASH_ONLY = {"statutory_remittance"}
HR_ONLY_OFF = "staff_costs"  # offered only when HR is switched off

Category = Literal[tuple(code for code, _ in CATEGORIES)]  # type: ignore[valid-type]
PayMethod = Literal["cash", "mpesa", "bank", "other"]
Status = Literal["paid", "unpaid"]


class ExpenseIn(BaseModel):
    expense_date: date
    category: Category
    description: Name
    amount: PositiveMoney
    property_id: int | None = None
    unit_id: int | None = None
    maintenance_request_id: int | None = None
    payee: OptText = None
    status: Status = "unpaid"
    paid_on: date | None = None
    pay_method: PayMethod | None = None
    reference: OptText = None


class ExpensePatch(BaseModel):
    expense_date: date | None = None
    category: Category | None = None
    description: Name | None = None
    amount: PositiveMoney | None = None
    property_id: int | None = None
    unit_id: int | None = None
    maintenance_request_id: int | None = None
    payee: OptText = None
    status: Status | None = None
    paid_on: date | None = None
    pay_method: PayMethod | None = None
    reference: OptText = None


class PayIn(BaseModel):
    paid_on: date
    pay_method: PayMethod
    reference: OptText = None


class VoidIn(BaseModel):
    reason: Name


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    expense_date: date
    category: str
    description: str
    amount: MoneyOut
    property_id: int | None
    unit_id: int | None
    maintenance_request_id: int | None
    payee: str | None
    status: str
    paid_on: date | None
    pay_method: str | None
    reference: str | None
    receipt_name: str | None
    voided_at: datetime | None
    void_reason: str | None
    created_by: int | None
    created_at: datetime
    property_name: str | None = None
    unit_label: str | None = None
    request_title: str | None = None
    has_receipt: bool = False
    voided: bool = False


class ExpenseList(BaseModel):
    rows: list[ExpenseOut]
    total: MoneyOut
    paid_total: MoneyOut
    unpaid_total: MoneyOut


class CategoryOut(BaseModel):
    code: str
    label: str
    cash_only: bool


__all__ = ["CATEGORIES", "CASH_ONLY", "ExpenseIn", "ExpensePatch", "PayIn", "VoidIn",
           "ExpenseOut", "ExpenseList", "CategoryOut"]
