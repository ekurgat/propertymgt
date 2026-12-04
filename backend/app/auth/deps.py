from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.tokens import decode_access_token
from app.db import app_session, set_context
from app.errors import DomainError
from app.models import Company, Membership, User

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
    role: str
    db: Session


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
    membership = db.scalars(
        select(Membership).where(
            Membership.company_id == claims.company_id,
            Membership.user_id == user.id,
            Membership.is_active,
        )
    ).first()
    if membership is None:
        raise DomainError(403, "not_a_member")
    company = db.get(Company, claims.company_id)
    if company is None:
        raise DomainError(403, "not_a_member")
    if company.status == "pending":
        raise DomainError(403, "company_pending")
    if company.status != "active":
        raise DomainError(403, "company_suspended")
    return CompanyContext(user=user, company_id=company.id, role=membership.role, db=db)


def require_role(*roles: str):
    def dep(ctx: Annotated[CompanyContext, Depends(get_company_context)]) -> CompanyContext:
        if ctx.role not in roles:
            raise DomainError(403, "forbidden")
        return ctx

    return dep
