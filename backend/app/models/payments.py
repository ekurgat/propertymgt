from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class StatementImport(IdMixin, CreatedMixin, Base):
    __tablename__ = "statement_imports"
    __table_args__ = (UniqueConstraint("id", "company_id"),)

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    filename: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(Text, server_default="preview")  # preview | committed
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payment(IdMixin, CreatedMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        UniqueConstraint("id", "tenancy_id", "company_id"),
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
        ForeignKeyConstraint(["invoice_id", "company_id"], ["invoices.id", "invoices.company_id"]),
        ForeignKeyConstraint(
            ["invoice_id", "tenancy_id", "company_id"],
            ["invoices.id", "invoices.tenancy_id", "invoices.company_id"],
        ),
        ForeignKeyConstraint(
            ["statement_import_id", "company_id"],
            ["statement_imports.id", "statement_imports.company_id"],
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenancy_id: Mapped[int | None] = mapped_column(BigInteger)
    invoice_id: Mapped[int | None] = mapped_column(BigInteger)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    method: Mapped[str] = mapped_column(Text)  # mpesa | bank | cash | other
    reference: Mapped[str | None] = mapped_column(Text)
    account_ref: Mapped[str | None] = mapped_column(Text)  # raw account typed by the payer
    payer_name: Mapped[str | None] = mapped_column(Text)
    payer_phone: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)  # manual | statement | daraja | import
    status: Mapped[str] = mapped_column(Text)  # matched | unmatched | reversed
    reversal_reason: Mapped[str | None] = mapped_column(Text)
    entered_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    statement_import_id: Mapped[int | None] = mapped_column(BigInteger)


class DarajaConfig(IdMixin, CreatedMixin, Base):
    __tablename__ = "daraja_configs"

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"), unique=True)
    shortcode: Mapped[str] = mapped_column(Text)
    consumer_key_enc: Mapped[str] = mapped_column(Text)
    consumer_secret_enc: Mapped[str] = mapped_column(Text)
    callback_token: Mapped[str] = mapped_column(Text, unique=True)
    environment: Mapped[str] = mapped_column(Text, server_default="sandbox")
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DarajaCallback(IdMixin, CreatedMixin, Base):
    __tablename__ = "daraja_callbacks"
    __table_args__ = (
        ForeignKeyConstraint(["payment_id", "company_id"], ["payments.id", "payments.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    payment_id: Mapped[int | None] = mapped_column(BigInteger)
