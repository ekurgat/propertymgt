from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.permissions import ALL_PERMISSIONS, DEFAULT_STAFF_PERMISSIONS
from app.auth.tokens import decode_access_token
from app.db import app_session, set_context
from app.errors import DomainError
from app.models import Company, CompanyRole, Membership, User

ACCESS_COOKIE = "tenms_access"
REFRESH_COOKIE = "tenms_refresh"
CSRF_COOKIE = "tenms_csrf"


@dataclass
class CurrentUser:
    id: int
    email: str
    full_name: str
    is_platform_admin: bool


@dataclass
class CompanyContext:
    user: CurrentUser
    company_id: int
    role: str  # highest of `roles` (ROLE_PRIORITY)
    roles: list[str]  # every active membership role in this company, highest first
    db: Session
    # What the user may do in the back office (app.auth.permissions): everything for a
    # company admin, the staff role's permissions for company staff, nothing for a tenant.
    permissions: frozenset[str] = field(default_factory=frozenset)

    def can(self, permission: str) -> bool:
        return permission in self.permissions


# A user may hold several roles in one company (e.g. staff who also rents a unit).
ROLE_PRIORITY = ("company_admin", "company_staff", "tenant")


def sort_roles(roles) -> list[str]:
    """Distinct roles, highest priority first."""
    return sorted(set(roles), key=ROLE_PRIORITY.index)


DbDep = Annotated[Session, Depends(app_session, scope="function")]


def claims_from_request(request: Request):
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise DomainError(401, "not_authenticated")
    return decode_access_token(token)


def _load_user(db: Session, user_id: int) -> CurrentUser:
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise DomainError(401, "invalid_token")
    return CurrentUser(user.id, user.email, user.full_name, user.is_platform_admin)


def get_current_user(request: Request, db: DbDep) -> CurrentUser:
    claims = claims_from_request(request)
    set_context(db, company_id=None, user_id=claims.user_id)
    return _load_user(db, claims.user_id)


def get_company_context(
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: DbDep,
) -> CompanyContext:
    claims = claims_from_request(request)
    if claims.company_id is None:
        raise DomainError(403, "no_company")
    set_context(db, company_id=claims.company_id, user_id=user.id)
    # Explicit company_id filter in addition to RLS (users see own memberships elsewhere).
    memberships = db.execute(
        select(Membership.role, Membership.role_id).where(
            Membership.company_id == claims.company_id,
            Membership.user_id == user.id,
            Membership.is_active,
        )
    ).all()
    roles = sort_roles(role for role, _ in memberships)
    if not roles:
        raise DomainError(403, "not_a_member")
    company = db.get(Company, claims.company_id)
    if company is None:
        raise DomainError(403, "not_a_member")
    if company.status == "pending":
        raise DomainError(403, "company_pending")
    if company.status != "active":
        raise DomainError(403, "company_suspended")
    role_id = next((rid for role, rid in memberships if role == "company_staff"), None)
    return CompanyContext(user=user, company_id=company.id, role=roles[0], roles=roles,
                          db=db, permissions=_permissions(db, company.id, roles, role_id))


def _permissions(db: Session, company_id: int, roles: list[str],
                 role_id: int | None) -> frozenset[str]:
    if "company_admin" in roles:
        return ALL_PERMISSIONS
    if "company_staff" not in roles:
        return frozenset()
    # The assigned role, else the company's default role, else the built-in defaults (a
    # company gets its default role row the first time its roles are listed).
    stmt = select(CompanyRole.permissions).where(CompanyRole.company_id == company_id)
    stmt = (stmt.where(CompanyRole.id == role_id) if role_id is not None
            else stmt.where(CompanyRole.is_default))
    granted = db.scalars(stmt).first()
    if granted is None:
        return DEFAULT_STAFF_PERMISSIONS
    return frozenset(granted) & ALL_PERMISSIONS


def permissions_of(ctx: CompanyContext) -> frozenset[str]:
    """The permissions the user holds in the active company (same lookup as require_perm)."""
    return ctx.permissions


def require_role(*roles: str):
    def dep(ctx: Annotated[CompanyContext, Depends(get_company_context)]) -> CompanyContext:
        if not set(ctx.roles) & set(roles):
            raise DomainError(403, "forbidden")
        return ctx

    return dep


def require_perm(*permissions: str):
    """Allow the request when the user holds any of `permissions` in the active company."""
    def dep(ctx: Annotated[CompanyContext, Depends(get_company_context)]) -> CompanyContext:
        if not ctx.permissions & set(permissions):
            raise DomainError(403, "forbidden")
        return ctx

    return dep
