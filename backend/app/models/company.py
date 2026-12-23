from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Identity,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin


class Company(CreatedMixin, Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    po_box: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    logo_path: Mapped[str | None] = mapped_column(Text)
    paybill: Mapped[str | None] = mapped_column(Text)
    token_paybill: Mapped[str | None] = mapped_column(Text)
    water_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    billing_day: Mapped[int] = mapped_column(SmallInteger, server_default=text("27"))
    due_day: Mapped[int] = mapped_column(SmallInteger, server_default=text("6"))
    move_in_charge_mode: Mapped[str] = mapped_column(Text, server_default="prorated")
    invoice_number_format: Mapped[str] = mapped_column(Text, server_default="INV{n}KE")
    next_invoice_number: Mapped[int] = mapped_column(BigInteger, server_default=text("1001"))
    account_number_format: Mapped[str] = mapped_column(Text, server_default="A{n}")
    next_account_number: Mapped[int] = mapped_column(BigInteger, server_default=text("1001"))
    hr_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    employee_number_format: Mapped[str] = mapped_column(Text, server_default="EMP{n}")
    next_employee_number: Mapped[int] = mapped_column(BigInteger, server_default=text("1001"))
    # opening cash for the cashflow statement: both set or both null
    opening_cash_balance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    opening_cash_date: Mapped[date | None] = mapped_column(Date)
    # percent charged on unpaid rent the day after the due day (None = off); `since` is when it was switched on
    late_penalty_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    late_penalty_since: Mapped[date | None] = mapped_column(Date)
    late_penalty_grace_days: Mapped[int] = mapped_column(SmallInteger, server_default="3")
    # printed on statutory returns (migration 0032)
    kra_pin: Mapped[str | None] = mapped_column(Text)
    nssf_employer_number: Mapped[str | None] = mapped_column(Text)
    sha_employer_code: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
