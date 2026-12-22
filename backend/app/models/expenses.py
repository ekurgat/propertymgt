from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class Expense(IdMixin, CreatedMixin, Base):
    """Money the company spent (migration 0031). Voided expenses stay as rows."""

    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        ForeignKeyConstraint(["property_id", "company_id"], ["properties.id", "properties.company_id"]),
        ForeignKeyConstraint(["unit_id", "company_id"], ["units.id", "units.company_id"]),
        ForeignKeyConstraint(
            ["maintenance_request_id", "company_id"],
            ["maintenance_requests.id", "maintenance_requests.company_id"],
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    expense_date: Mapped[date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    property_id: Mapped[int | None] = mapped_column(BigInteger)
    unit_id: Mapped[int | None] = mapped_column(BigInteger)
    maintenance_request_id: Mapped[int | None] = mapped_column(BigInteger)
    payee: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="unpaid")
    paid_on: Mapped[date | None] = mapped_column(Date)
    pay_method: Mapped[str | None] = mapped_column(Text)
    reference: Mapped[str | None] = mapped_column(Text)
    receipt_key: Mapped[str | None] = mapped_column(Text)
    receipt_name: Mapped[str | None] = mapped_column(Text)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
