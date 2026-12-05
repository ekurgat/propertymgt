from datetime import date

from pydantic import BaseModel, Field

from app.properties.schemas import Money
from app.tenants.schemas import MoneyOut


class ReadingIn(BaseModel):
    unit_id: int
    value: Money


class BulkReadingsIn(BaseModel):
    reading_date: date
    readings: list[ReadingIn] = Field(min_length=1)
    allow_lower: bool = False  # e.g. a replaced meter that restarts lower


class SavedReading(BaseModel):
    id: int
    unit_id: int
    reading_date: date
    value: MoneyOut


class ReadingPoint(BaseModel):
    id: int
    reading_date: date
    value: MoneyOut


class GridRow(BaseModel):
    unit_id: int
    unit_label: str
    tenancy_id: int | None
    tenant_name: str | None
    meter_number: str | None
    previous: ReadingPoint | None  # latest reading before the date
    current: ReadingPoint | None  # reading on the date, if entered
    consumption: MoneyOut | None  # current − previous
    average_consumption: MoneyOut | None  # mean of the last (up to) 3 periods before the date
    flags: list[str]  # lower_than_previous, unusual_jump


class UnitReadingOut(BaseModel):
    id: int
    reading_date: date
    value: MoneyOut
    consumption: MoneyOut | None  # vs the previous reading
    billed: bool

