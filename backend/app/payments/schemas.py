from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.properties.schemas import Name, OptText
from app.tenants.schemas import MoneyOut

PaymentMethod = Literal["mpesa", "bank", "cash", "other"]
PaymentStatus = Literal["matched", "unmatched", "reversed"]
# sign checked by the service (422 invalid_amount), like the other money endpoints
AmountIn = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]


class PaymentIn(BaseModel):
    tenancy_id: int
    amount: AmountIn
    paid_at: datetime  # without a timezone: Africa/Nairobi local time
    method: PaymentMethod
    reference: OptText = None
    payer_name: OptText = None
    payer_phone: OptText = None


class AssignIn(BaseModel):
    tenancy_id: int


class ReverseIn(BaseModel):
    reason: Name


class SuggestedMatch(BaseModel):
    tenant_id: int
    tenant_name: str
    account_number: str
    unit_label: str
    invoice_id: int | None
    invoice_number: str | None
    reason: str


class PaymentRow(BaseModel):
    id: int
    amount: MoneyOut
    paid_at: datetime
    method: str
    reference: str | None
    account_ref: str | None
    payer_name: str | None
    payer_phone: str | None
    source: str
    status: str
    reversal_reason: str | None
    statement_import_id: int | None
    created_at: datetime
    tenancy_id: int | None
    account_number: str | None
    tenant_id: int | None
    tenant_name: str | None
    unit_label: str | None
    property_name: str | None
    invoice_id: int | None
    invoice_number: str | None
    suggested_match: SuggestedMatch | None = None


StatementRowStatus = Literal["matched", "unmatched", "duplicate", "invalid"]


class StatementRow(BaseModel):
    """One parsed statement row. `reason`: duplicate → reference_exists | repeated_in_file;
    invalid → missing_reference | invalid_date | invalid_amount. After commit `payment_id` is
    set on the rows that became payments (matched/unmatched)."""

    line: int  # 1-based row number in the file
    reference: str | None
    paid_at: datetime | None
    amount: MoneyOut | None
    account_ref: str | None
    payer_name: str | None
    payer_phone: str | None
    details: str | None
    status: StatementRowStatus
    reason: str | None = None
    tenancy_id: int | None = None
    tenant_name: str | None = None
    account_number: str | None = None
    unit_label: str | None = None
    payment_id: int | None = None


class StatementCounts(BaseModel):
    total: int
    matched: int
    unmatched: int
    duplicate: int
    invalid: int


class StatementOut(BaseModel):
    id: int
    filename: str
    status: str  # preview | committed
    created_at: datetime
    committed_at: datetime | None
    counts: StatementCounts
    rows: list[StatementRow]

    @classmethod
    def from_rows(cls, imp: Any, rows: list[dict]) -> "StatementOut":
        parsed = [StatementRow.model_validate(r) for r in rows]
        n = {s: sum(1 for r in parsed if r.status == s)
             for s in ("matched", "unmatched", "duplicate", "invalid")}
        return cls(id=imp.id, filename=imp.filename, status=imp.status,
                   created_at=imp.created_at, committed_at=imp.committed_at,
                   counts=StatementCounts(total=len(parsed), **n), rows=parsed)

