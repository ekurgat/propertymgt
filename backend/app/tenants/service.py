"""Tenant/tenancy helpers shared by enrolment (tenants router) and the portfolio import.

Like app/billing/service.py, these run in the caller's transaction under its RLS context.
"""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Tenancy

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
