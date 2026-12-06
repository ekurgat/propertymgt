from datetime import date, datetime
from decimal import Decimal
from typing import Any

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class BillingRun(IdMixin, CreatedMixin, Base):
    __tablename__ = "billing_runs"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        UniqueConstraint("company_id", "period"),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    period: Mapped[date] = mapped_column(Date)  # 1st of the billed month
    status: Mapped[str] = mapped_column(Text, server_default="draft")  # draft | issued
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class Invoice(IdMixin, CreatedMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        UniqueConstraint("id", "tenancy_id", "company_id"),
        UniqueConstraint("company_id", "number"),
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
        ForeignKeyConstraint(
            ["billing_run_id", "company_id"], ["billing_runs.id", "billing_runs.company_id"]
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenancy_id: Mapped[int] = mapped_column(BigInteger)
    billing_run_id: Mapped[int | None] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(Text)  # move_in | monthly | final
    number: Mapped[str | None] = mapped_column(Text)  # assigned on issue
    period: Mapped[date] = mapped_column(Date)
    billed_on: Mapped[date | None] = mapped_column(Date)
    due_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default="draft")  # draft|open|closed|void
    balance_bf: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # snapshot at issue
    void_reason: Mapped[str | None] = mapped_column(Text)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # the invoice whose issue closed this one (void re-opens it); same tenancy (composite FK)
    closed_by_invoice_id: Mapped[int | None] = mapped_column(BigInteger)
    # 1st of the last month whose rent/recurring charges this invoice bills (final: None)
    covers_through: Mapped[date | None] = mapped_column(Date)
    # matched payments when closed (closed figures never change; void re-open clears it)
    amount_paid_at_close: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))


class InvoiceLine(IdMixin, CreatedMixin, Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (
        ForeignKeyConstraint(["invoice_id", "company_id"], ["invoices.id", "invoices.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    invoice_id: Mapped[int] = mapped_column(BigInteger)
    category: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class LedgerEntry(IdMixin, CreatedMixin, Base):
    """Signed amount: + increases what the tenant owes, - reduces it. Balance = sum(amount)."""

    __tablename__ = "ledger_entries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
        ForeignKeyConstraint(
            ["invoice_id", "tenancy_id", "company_id"],
            ["invoices.id", "invoices.tenancy_id", "invoices.company_id"],
        ),
        ForeignKeyConstraint(
            ["payment_id", "tenancy_id", "company_id"],
            ["payments.id", "payments.tenancy_id", "payments.company_id"],
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenancy_id: Mapped[int] = mapped_column(BigInteger)
    entry_date: Mapped[date] = mapped_column(Date)
    entry_type: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    description: Mapped[str | None] = mapped_column(Text)
    invoice_id: Mapped[int | None] = mapped_column(BigInteger)
    payment_id: Mapped[int | None] = mapped_column(BigInteger)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class LatePenalty(IdMixin, CreatedMixin, Base):
    """One late-rent penalty per invoice; `waived_at` set once reversed by `waive_entry_id`."""

    __tablename__ = "late_penalties"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
        ForeignKeyConstraint(
            ["invoice_id", "tenancy_id", "company_id"],
            ["invoices.id", "invoices.tenancy_id", "invoices.company_id"],
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenancy_id: Mapped[int] = mapped_column(BigInteger)
    invoice_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    base_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    ledger_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ledger_entries.id"))
    waived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    waived_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    waive_reason: Mapped[str | None] = mapped_column(Text)
    waive_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ledger_entries.id"))
