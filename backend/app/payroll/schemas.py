from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.properties.schemas import Name
from app.tenants.schemas import MoneyOut

PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class RunIn(BaseModel):
    year: Annotated[int, Field(ge=2000, le=2100)]
    month: Annotated[int, Field(ge=1, le=12)]
    kind: Literal["regular", "supplementary"] = "regular"


class LineAddIn(BaseModel):
    employee_id: int


class LinePatch(BaseModel):
    skipped: bool


class ManualItemIn(BaseModel):
    kind: Literal["earning", "deduction", "relief"]
    name: Name
    amount: PositiveAmount
    taxable: bool = True
    reduces_taxable: bool = False
    relief_type: Literal["insurance"] | None = None

    @model_validator(mode="after")
    def _relief(self):
        if self.kind == "relief" and self.relief_type is None:
            raise ValueError("relief_type is required for a relief")
        return self


class ItemPatch(BaseModel):
    amount: Amount


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    code: str
    name: str
    amount: MoneyOut
    taxable: bool
    reduces_taxable: bool
    source: str
    loan_id: int | None
    recurring_item_id: int | None


class LineOut(BaseModel):
    id: int
    employee_id: int
    snapshot: dict[str, Any]
    days_in_month: int | None
    days_worked: int | None
    basic: MoneyOut
    gross: MoneyOut
    taxable: MoneyOut
    nssf: MoneyOut
    shif: MoneyOut
    levy: MoneyOut
    paye: MoneyOut
    total_deductions: MoneyOut
    net: MoneyOut
    skipped: bool
    paid_at: datetime | None
    low_net_warning: bool
    warnings: list[str]
    items: list[ItemOut]


class RunOut(BaseModel):
    id: int
    year: int
    month: int
    kind: str
    sequence: int
    status: str
    statutory_rate_id: int | None
    totals: dict[str, Any] | None
    approved_at: datetime | None
    created_at: datetime


class RunDetail(RunOut):
    lines: list[LineOut]


class MarkPaidIn(BaseModel):
    method: Literal["mpesa", "bank", "cash"] | None = None
    line_ids: list[int] | None = None
    reference: Annotated[str, Field(max_length=100)] | None = None
