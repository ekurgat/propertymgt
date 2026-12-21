"""The gate every HR and payroll route goes through."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy import select

from app.auth.deps import CompanyContext, get_company_context, permissions_of
from app.errors import DomainError
from app.models import Company


def can(ctx: CompanyContext, permission: str) -> bool:
    return permission in permissions_of(ctx)


def require_hr(*permissions: str):
    """Company member, with HR switched on for the company (else 404 hr_not_enabled, even for
    admins), holding any of `permissions` (else 403 forbidden)."""
    def dep(ctx: Annotated[CompanyContext, Depends(get_company_context)]) -> CompanyContext:
        enabled = ctx.db.scalar(select(Company.hr_enabled).where(Company.id == ctx.company_id))
        if not enabled:
            raise DomainError(404, "hr_not_enabled")
        if not permissions_of(ctx) & set(permissions):
            raise DomainError(403, "forbidden")
        return ctx

    return dep
