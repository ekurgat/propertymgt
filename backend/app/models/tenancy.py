from datetime import date
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class Tenant(IdMixin, CreatedMixin, Base):
    __tablename__ = "tenants"
    __table_args__ = (UniqueConstraint("id", "company_id"),)

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    title: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)  # lowercased (DB check)
    phone: Mapped[str | None] = mapped_column(Text)
    id_number: Mapped[str | None] = mapped_column(Text)
    emergency_name: Mapped[str | None] = mapped_column(Text)
    emergency_phone: Mapped[str | None] = mapped_column(Text)
    # [{"reg_number": "KDA 123A", "color": "White"}, ...] (migration 0014)
    vehicles: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class Tenancy(IdMixin, CreatedMixin, Base):
    __tablename__ = "tenancies"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        ForeignKeyConstraint(["tenant_id", "company_id"], ["tenants.id", "tenants.company_id"]),
        ForeignKeyConstraint(["unit_id", "company_id"], ["units.id", "units.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenant_id: Mapped[int] = mapped_column(BigInteger)
    unit_id: Mapped[int] = mapped_column(BigInteger)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    deposit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    account_number: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active")  # active | ended
    # 1st of the last month already billed outside TenMS (imported tenancies): runs skip it
    billed_through: Mapped[date | None] = mapped_column(Date)


class TenancyCharge(IdMixin, CreatedMixin, Base):
    """Recurring monthly charge on a tenancy (internet, service charge, ...)."""

    __tablename__ = "tenancy_charges"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenancy_id: Mapped[int] = mapped_column(BigInteger)
    category: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class MeterReading(IdMixin, CreatedMixin, Base):
    __tablename__ = "meter_readings"
    __table_args__ = (
        UniqueConstraint("unit_id", "reading_date"),
        ForeignKeyConstraint(["unit_id", "company_id"], ["units.id", "units.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    unit_id: Mapped[int] = mapped_column(BigInteger)
    reading_date: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    entered_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class MoveOutCharge(IdMixin, CreatedMixin, Base):
    """A charge recorded before move-out (damages, cleaning, ...); pending while `invoice_id`
    is NULL, then billed on (and frozen with) the final invoice (migration 0019)."""

    __tablename__ = "move_out_charges"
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
    category: Mapped[str] = mapped_column(Text)  # damages | other
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    invoice_id: Mapped[int | None] = mapped_column(BigInteger)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class TenancyDocument(IdMixin, CreatedMixin, Base):
    """A file attached to a tenancy (kind 'agreement'), one per (tenancy, kind). The bytes are
    on disk at storage_dir/storage_key; created_at is when the current file was uploaded
    (migration 0020)."""

    __tablename__ = "tenancy_documents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
        UniqueConstraint("tenancy_id", "kind"),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    tenancy_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(Text)  # agreement
    filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
