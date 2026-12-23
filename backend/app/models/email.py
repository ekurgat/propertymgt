from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, SmallInteger, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin


class EmailOutbox(IdMixin, CreatedMixin, Base):
    """A queued transactional email (migration 0016). The app role can only insert
    (app.emailer.OutboxSender); delivery reads and updates rows as the platform role."""

    __tablename__ = "email_outbox"

    company_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("companies.id"))
    to_addr: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    body_enc: Mapped[str | None] = mapped_column(Text)  # Fernet; NULL once sent/failed
    # the TenMS invoice whose PDF is attached at send time (migration 0024); platform role only
    # (no ForeignKey here: platform_invoices has no model; the database enforces it)
    platform_invoice_id: Mapped[int | None] = mapped_column(BigInteger)
    # the payslip (payroll line) this email carries (migration 0027)
    payroll_line_id: Mapped[int | None] = mapped_column(BigInteger)
    # the P9 (employee, tax year) whose PDF is attached at send time (migration 0032); both or neither
    p9_employee_id: Mapped[int | None] = mapped_column(BigInteger)
    p9_year: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(Text, server_default="pending")  # pending|sent|failed
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())
    last_error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
