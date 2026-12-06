from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_serializer, field_validator

UnitType = Literal[
    "bedsitter", "studio", "one_bedroom", "two_bedroom", "three_bedroom",
    "four_bedroom_plus", "shop", "office", "other",
]  # fmt: skip

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


def _strip_required(v):
    if isinstance(v, str):
        v = v.strip()
        if not v:
            raise ValueError("must not be empty")
    return v


def _strip_optional(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


Name = Annotated[str, BeforeValidator(_strip_required)]
OptText = Annotated[str | None, BeforeValidator(_strip_optional)]


def _fmt(v: Decimal | None) -> str | None:
    return None if v is None else f"{v:.2f}"


class PropertyIn(BaseModel):
    name: Name
    location: OptText = None
    water_rate_override: Money | None = None


class PropertyPatch(BaseModel):
    name: Name | None = None
    location: OptText = None
    water_rate_override: Money | None = None

    @field_validator("name")
    @classmethod
    def _nn(cls, v):
        if v is None:
            raise ValueError("name cannot be null")
        return v


class PropertyOut(BaseModel):
    id: int
    name: str
    location: str | None
    water_rate_override: Decimal | None
    is_active: bool
    unit_count: int = 0
    occupied_count: int = 0

    @field_serializer("water_rate_override")
    def _wro(self, v: Decimal | None) -> str | None:
        return _fmt(v)


class UnitIn(BaseModel):
    label: Name
    unit_type: UnitType
    default_rent: Money
    water_meter_number: OptText = None


class UnitBulkIn(BaseModel):
    """Numbered units in one step: for n in start..start+count-1 the label is text + n
    (position "before", e.g. A1) or n + text (position "after", e.g. 1A)."""

    prefix: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(max_length=20)] = ""
    position: Literal["before", "after"] = "before"
    start: Annotated[int, Field(ge=0, le=99999)] = 1
    count: Annotated[int, Field(ge=1, le=200)]
    unit_type: UnitType
    default_rent: Money

    def labels(self) -> list[str]:
        nums = range(self.start, self.start + self.count)
        if self.position == "after":
            return [f"{n}{self.prefix}" for n in nums]
        return [f"{self.prefix}{n}" for n in nums]


class UnitPatch(BaseModel):
    label: Name | None = None
    unit_type: UnitType | None = None
    default_rent: Money | None = None
    water_meter_number: OptText = None

    @field_validator("label", "unit_type", "default_rent")
    @classmethod
    def _nn(cls, v):
        if v is None:
            raise ValueError("cannot be null")
        return v


class UnitOut(BaseModel):
    id: int
    property_id: int
    label: str
    unit_type: str
    default_rent: Decimal
    water_meter_number: str | None
    is_active: bool
    occupied: bool = False
    tenant_name: str | None = None
    tenancy_id: int | None = None
    tenant_id: int | None = None

    @field_serializer("default_rent")
    def _rent(self, v: Decimal) -> str:
        return _fmt(v)
