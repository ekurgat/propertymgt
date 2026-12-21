from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedMixin, IdMixin

_FALSE = text("false")
_TRUE = text("true")
_ZERO = text("0")


class StatutoryRate(IdMixin, CreatedMixin, Base):
    """Platform-wide statutory rule set (migration 0027); no company_id."""

    __tablename__ = "statutory_rates"

    effective_from: Mapped[date] = mapped_column(Date, unique=True)
    paye_bands: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    personal_relief: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    disability_exemption: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    nssf_rate: Mapped[Decimal] = mapped_column(Numeric(7, 5))
    nssf_lel: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    nssf_uel: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    shif_rate: Mapped[Decimal] = mapped_column(Numeric(7, 5))
    shif_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    shif_cap: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    levy_employee_rate: Mapped[Decimal] = mapped_column(Numeric(7, 5))
    levy_employer_rate: Mapped[Decimal] = mapped_column(Numeric(7, 5))
    pension_cap: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    insurance_relief_rate: Mapped[Decimal] = mapped_column(Numeric(7, 5))
    insurance_relief_cap: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    nssf_deductible: Mapped[bool] = mapped_column(Boolean, server_default=_TRUE)
    shif_deductible: Mapped[bool] = mapped_column(Boolean, server_default=_TRUE)
    levy_deductible: Mapped[bool] = mapped_column(Boolean, server_default=_TRUE)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class PayGrade(IdMixin, CreatedMixin, Base):
    __tablename__ = "pay_grades"
    __table_args__ = (UniqueConstraint("id", "company_id"), UniqueConstraint("company_id", "code"))

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(Text)
    min_basic: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    max_basic: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    steps: Mapped[list[Any] | None] = mapped_column(JSONB)
    sort_order: Mapped[int] = mapped_column(Integer, server_default=_ZERO)


class Employee(IdMixin, CreatedMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        UniqueConstraint("company_id", "number"),
        ForeignKeyConstraint(["property_id", "company_id"], ["properties.id", "properties.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    number: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    id_number: Mapped[str | None] = mapped_column(Text)
    kra_pin: Mapped[str | None] = mapped_column(Text)
    nssf_number: Mapped[str | None] = mapped_column(Text)
    sha_number: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(Text)
    job_title: Mapped[str | None] = mapped_column(Text)
    department: Mapped[str | None] = mapped_column(Text)
    property_id: Mapped[int | None] = mapped_column(BigInteger)
    employment_type: Mapped[str] = mapped_column(Text, server_default="permanent")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    exit_reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active")  # active | exited
    disability_exempt: Mapped[bool] = mapped_column(Boolean, server_default=_FALSE)
    disability_cert_number: Mapped[str | None] = mapped_column(Text)
    disability_cert_expiry: Mapped[date | None] = mapped_column(Date)
    secondary_employment: Mapped[bool] = mapped_column(Boolean, server_default=_FALSE)
    pay_method: Mapped[str] = mapped_column(Text, server_default="mpesa")  # mpesa | bank | cash
    mpesa_number: Mapped[str | None] = mapped_column(Text)
    bank_name: Mapped[str | None] = mapped_column(Text)
    bank_branch: Mapped[str | None] = mapped_column(Text)
    bank_account_number: Mapped[str | None] = mapped_column(Text)
    bank_account_name: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))  # stage 4
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class EmployeePayHistory(IdMixin, CreatedMixin, Base):
    __tablename__ = "employee_pay_history"
    __table_args__ = (
        UniqueConstraint("employee_id", "effective_from"),
        ForeignKeyConstraint(["employee_id", "company_id"], ["employees.id", "employees.company_id"]),
        ForeignKeyConstraint(["grade_id", "company_id"], ["pay_grades.id", "pay_grades.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    employee_id: Mapped[int] = mapped_column(BigInteger)
    effective_from: Mapped[date] = mapped_column(Date)  # first of a month
    pay_basis: Mapped[str] = mapped_column(Text, server_default="gross")  # gross | net
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    grade_id: Mapped[int | None] = mapped_column(BigInteger)
    step: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class EmployeeRecurringItem(IdMixin, CreatedMixin, Base):
    __tablename__ = "employee_recurring_items"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        ForeignKeyConstraint(["employee_id", "company_id"], ["employees.id", "employees.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    employee_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(Text)  # earning | deduction | relief
    name: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    taxable: Mapped[bool] = mapped_column(Boolean, server_default=_TRUE)
    reduces_taxable: Mapped[bool] = mapped_column(Boolean, server_default=_FALSE)
    relief_type: Mapped[str | None] = mapped_column(Text)  # insurance
    from_month: Mapped[date] = mapped_column(Date)
    to_month: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class EmployeeLoan(IdMixin, CreatedMixin, Base):
    __tablename__ = "employee_loans"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        ForeignKeyConstraint(["employee_id", "company_id"], ["employees.id", "employees.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    employee_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(Text)  # loan | advance
    principal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    instalment: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    opening_recovered: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    start_month: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default="active")  # active|cleared|written_off
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class EmployeeOpeningYtd(IdMixin, CreatedMixin, Base):
    __tablename__ = "employee_opening_ytd"
    __table_args__ = (
        UniqueConstraint("employee_id", "tax_year"),
        ForeignKeyConstraint(["employee_id", "company_id"], ["employees.id", "employees.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    employee_id: Mapped[int] = mapped_column(BigInteger)
    tax_year: Mapped[int] = mapped_column(SmallInteger)
    gross: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    taxable: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    paye: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    nssf: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    shif: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    levy: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    pension: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    insurance_relief: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)


class PayrollRun(IdMixin, CreatedMixin, Base):
    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        UniqueConstraint("company_id", "year", "month", "sequence"),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    year: Mapped[int] = mapped_column(SmallInteger)
    month: Mapped[int] = mapped_column(SmallInteger)
    kind: Mapped[str] = mapped_column(Text, server_default="regular")  # regular | supplementary
    sequence: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    status: Mapped[str] = mapped_column(Text, server_default="draft")  # draft|approved|paid
    statutory_rate_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("statutory_rates.id"))
    totals: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    approved_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))


class PayrollLine(IdMixin, CreatedMixin, Base):
    __tablename__ = "payroll_lines"
    __table_args__ = (
        UniqueConstraint("id", "company_id"),
        UniqueConstraint("run_id", "employee_id"),
        ForeignKeyConstraint(["run_id", "company_id"], ["payroll_runs.id", "payroll_runs.company_id"]),
        ForeignKeyConstraint(["employee_id", "company_id"], ["employees.id", "employees.company_id"]),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    run_id: Mapped[int] = mapped_column(BigInteger)
    employee_id: Mapped[int] = mapped_column(BigInteger)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    days_in_month: Mapped[int | None] = mapped_column(SmallInteger)
    days_worked: Mapped[int | None] = mapped_column(SmallInteger)
    gross: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    taxable: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    paye: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    net: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=_ZERO)
    skipped: Mapped[bool] = mapped_column(Boolean, server_default=_FALSE)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    payment_ref: Mapped[str | None] = mapped_column(Text)


class PayrollLineItem(IdMixin, Base):
    __tablename__ = "payroll_line_items"
    __table_args__ = (
        ForeignKeyConstraint(["line_id", "company_id"], ["payroll_lines.id", "payroll_lines.company_id"]),
        ForeignKeyConstraint(["loan_id", "company_id"], ["employee_loans.id", "employee_loans.company_id"]),
        ForeignKeyConstraint(
            ["recurring_item_id", "company_id"],
            ["employee_recurring_items.id", "employee_recurring_items.company_id"],
        ),
    )

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    line_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(Text)  # earning|deduction|relief|statutory|employer
    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    taxable: Mapped[bool] = mapped_column(Boolean, server_default=_FALSE)
    reduces_taxable: Mapped[bool] = mapped_column(Boolean, server_default=_FALSE)
    # basic|recurring|loan|advance|manual|statutory|rounding
    source: Mapped[str] = mapped_column(Text)
    loan_id: Mapped[int | None] = mapped_column(BigInteger)
    recurring_item_id: Mapped[int | None] = mapped_column(BigInteger)


class EmployeeImport(IdMixin, CreatedMixin, Base):
    """A spreadsheet of employees (mirrors PortfolioImport): preview -> committed."""

    __tablename__ = "employee_imports"

    company_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("companies.id"))
    filename: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(Text, server_default="preview")
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_ids: Mapped[dict[str, list[int]] | None] = mapped_column(JSONB)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
