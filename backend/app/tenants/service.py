"""Tenant/tenancy helpers shared by enrolment (tenants router) and the portfolio import.

Like app/billing/service.py, these run in the caller's transaction under its RLS context.
"""

import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Tenancy

WHITESPACE = re.compile(r"\s+")

TENANT_FIELDS = ("title", "full_name", "email", "phone", "id_number", "emergency_name",
                 "emergency_phone")


def account_taken(db: Session, account: str) -> bool:
    """A tenancy of the company already uses this account number (case-insensitive)."""
    return bool(db.scalar(
        select(func.count()).select_from(Tenancy)
        .where(func.upper(Tenancy.account_number) == account.strip().upper())
    ))


def flush_tenancy(db: Session) -> None:
    """Flush a new tenancy, mapping its unique indexes and foreign keys to error codes
    (races): 409 unit_occupied / duplicate_account_number, and 409 tenant_not_found /
    unit_not_found when the tenant or unit was deleted meanwhile (an import rollback)."""
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as e:
        name = getattr(getattr(e.orig, "diag", None), "constraint_name", None)
        codes = {"uq_tenancies_active_unit": "unit_occupied",
                 "uq_tenancies_company_account": "duplicate_account_number",
                 "tenancies_tenant_id_company_id_fkey": "tenant_not_found",
                 "tenancies_unit_id_company_id_fkey": "unit_not_found"}
        if name not in codes:
            raise
        raise DomainError(409, codes[name]) from e


def normalise_account(v: str | None) -> str | None:
    """Account matching key (M-Pesa Daraja callbacks and statement uploads): upper case with
    all whitespace removed (leading, trailing and internal, e.g. "a 1001 " → "A1001").
    Hyphens and other characters are kept, so "A-1001" only matches an account number
    written with the hyphen."""
    key = WHITESPACE.sub("", v or "").upper()
    return key or None


def account_key_sql():
    """`normalise_account` of Tenancy.account_number, in SQL (both sides match the same way)."""
    return func.upper(func.regexp_replace(Tenancy.account_number, r"\s+", "", "g"))
