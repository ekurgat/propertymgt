from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class Property(IdMixin, CreatedMixin, Base):
    __tablename__ = "properties"
    __table_args__ = (UniqueConstraint("id", "company_id"),)

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    # Place details (0021): all optional; latitude/longitude are the pin picked on the map.
    county: Mapped[str | None] = mapped_column(Text)
    sub_county: Mapped[str | None] = mapped_column(Text)
    estate: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    water_rate_override: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))


class Unit(IdMixin, CreatedMixin, Base):
    __tablename__ = "units"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        ForeignKeyConstraint(
            ["property_id", "company_id"], ["properties.id", "properties.company_id"]
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    property_id: Mapped[int] = mapped_column(BigInteger)
    label: Mapped[str] = mapped_column(Text)
    unit_type: Mapped[str] = mapped_column(Text)
    default_rent: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    water_meter_number: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
