from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, ForeignKeyConstraint, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class MaintenanceRequest(IdMixin, CreatedMixin, Base):
    """A complaint or maintenance request (migration 0013)."""

    __tablename__ = "maintenance_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["property_id", "company_id"], ["properties.id", "properties.company_id"]
        ),
        ForeignKeyConstraint(["unit_id", "company_id"], ["units.id", "units.company_id"]),
        ForeignKeyConstraint(
            ["tenancy_id", "company_id"], ["tenancies.id", "tenancies.company_id"]
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    property_id: Mapped[int] = mapped_column(BigInteger)
    unit_id: Mapped[int | None] = mapped_column(BigInteger)
    tenancy_id: Mapped[int | None] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(Text)  # complaint | maintenance
    category: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(Text, server_default="normal")
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    assigned_to: Mapped[str | None] = mapped_column(Text)
    assigned_email: Mapped[str | None] = mapped_column(Text)  # the responsible person's email
    assignee_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # when the office last logged or changed it / when the tenant last opened their requests
    office_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tenant_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    reported_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    reported_via: Mapped[str] = mapped_column(Text, server_default="staff")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
