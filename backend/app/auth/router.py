import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth.deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    CurrentUser,
    DbDep,
    claims_from_request,
    get_current_user,
    sort_roles,
)
from app.auth.passwords import MIN_PASSWORD_LENGTH, hash_password, verify_password
from app.auth.tokens import (
    ACCESS_TTL,
    REFRESH_TTL,
    create_access_token,
    hash_token,
    new_opaque_token,
)
from app.config import get_settings
from app.db import set_context
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.models import (
    Company,
    LoginAttempt,
    Membership,
    PasswordResetToken,
    RefreshToken,
    User,
)

Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]  # sent after commit
UserDep = Annotated[CurrentUser, Depends(get_current_user)]

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_FAILED_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(minutes=15)


class LoginIn(BaseModel):
    email: str
    password: str


class SwitchIn(BaseModel):
    company_id: int


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    is_platform_admin: bool


class CompanyOut(BaseModel):
    id: int
    name: str
    role: str  # highest of `roles` (company_admin > company_staff > tenant)
    roles: list[str]
    status: str
    hr_enabled: bool = False


class MeOut(BaseModel):
    user: UserOut
    companies: list[CompanyOut]
    active_company_id: int | None


def _secure() -> bool:
    return get_settings().env == "prod"


def _set_cookie(response: Response, key: str, value: str, *, max_age: int, http_only: bool,
                path: str) -> None:
    response.set_cookie(
        key, value, max_age=max_age, httponly=http_only, secure=_secure(), samesite="lax", path=path
    )


def _set_access(response: Response, user_id: int, company_id: int | None) -> None:
    _set_cookie(response, ACCESS_COOKIE, create_access_token(user_id, company_id),
                max_age=int(ACCESS_TTL.total_seconds()), http_only=True, path="/api")


def _issue_refresh(
    db: Session, response: Response, user_id: int, active_company_id: int | None
) -> RefreshToken:
    raw, hashed = new_opaque_token()
    row = RefreshToken(
        user_id=user_id,
        token_hash=hashed,
        expires_at=datetime.now(UTC) + REFRESH_TTL,
        active_company_id=active_company_id,
    )
    db.add(row)
    db.flush()
    _set_cookie(response, REFRESH_COOKIE, raw, max_age=int(REFRESH_TTL.total_seconds()),
                http_only=True, path="/api")
    return row


def _set_csrf(response: Response, existing: str | None = None) -> None:
    # Must be readable by JS and visible on every page, hence not HttpOnly and path "/".
    _set_cookie(response, CSRF_COOKIE, existing or secrets.token_urlsafe(32),
                max_age=int(REFRESH_TTL.total_seconds()), http_only=False, path="/")


def _clear_cookies(response: Response) -> None:
    for key in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(key, path="/api", httponly=True, secure=_secure(), samesite="lax")
    response.delete_cookie(CSRF_COOKIE, path="/", secure=_secure(), samesite="lax")


def _memberships(db: Session, user_id: int) -> list[CompanyOut]:
    set_context(db, company_id=None, user_id=user_id)
    rows = db.execute(
        select(Company.id, Company.name, Membership.role, Company.status, Company.hr_enabled)
        .join(Membership, Membership.company_id == Company.id)
        .where(Membership.user_id == user_id, Membership.is_active)
        .order_by(Company.name, Company.id)
    ).all()
    out: dict[int, CompanyOut] = {}  # one entry per company, in name order
    for cid, name, role, status, hr_enabled in rows:
        c = out.setdefault(cid, CompanyOut(id=cid, name=name, role=role, roles=[],
                                           status=status, hr_enabled=bool(hr_enabled)))
        c.roles = sort_roles([*c.roles, role])
        c.role = c.roles[0]
    return list(out.values())


def _me(user: User | CurrentUser, companies: list[CompanyOut], active: int | None) -> MeOut:
    return MeOut(
        user=UserOut(id=user.id, email=user.email, full_name=user.full_name,
                     is_platform_admin=user.is_platform_admin),
        companies=companies,
        active_company_id=active,
    )


def start_session(
    db: Session, response: Response, user: User, active_company_id: int | None = None
) -> MeOut:
    """Set access/refresh/CSRF cookies for `user` and build MeOut.

    Active company is `active_company_id` if the user is a member, else the first membership.
    """
    companies = _memberships(db, user.id)
    if active_company_id is not None and active_company_id in {c.id for c in companies}:
        active = active_company_id
    else:
        active = companies[0].id if companies else None
    _set_access(response, user.id, active)
    _issue_refresh(db, response, user.id, active)
    _set_csrf(response)
    return _me(user, companies, active)


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response,
          db: DbDep) -> MeOut:
    email = body.email.strip().lower()
    since = datetime.now(UTC) - ATTEMPT_WINDOW
    failures = db.scalar(
        select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.email == email,
            ~LoginAttempt.succeeded,
            LoginAttempt.attempted_at >= since,
        )
    )
    if failures >= MAX_FAILED_ATTEMPTS:
        raise DomainError(429, "too_many_attempts")

    ip = request.client.host if request.client else None
    user = db.scalars(select(User).where(User.email == email)).first()
    ok = bool(
        user and user.is_active and user.password_hash
        and verify_password(user.password_hash, body.password)
    )
    db.add(LoginAttempt(email=email, ip=ip, succeeded=ok))
    if not ok:
        db.commit()  # persist the failed attempt; app_session rolls back on the raise
        raise DomainError(401, "invalid_credentials")

    return start_session(db, response, user)


class ResetRequestIn(BaseModel):
    email: str


class ResetConfirmIn(BaseModel):
    token: str
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH)


RESET_TTL = timedelta(hours=1)


@router.post("/password-reset/request", status_code=204)
def password_reset_request(body: ResetRequestIn, db: DbDep, sender: Sender) -> Response:
    set_context(db, company_id=None, user_id=None)
    user = db.scalars(select(User).where(User.email == body.email.strip().lower())).first()
    if user is not None and user.is_active:
        raw, hashed = new_opaque_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=hashed,
                                  expires_at=datetime.now(UTC) + RESET_TTL))
        db.flush()
        link = f"{get_settings().frontend_base_url}/reset-password/{raw}"
        sender.send(user.email, "Reset your TenMS password",
                    f"Use this link to reset your password (valid for 1 hour):\n{link}\n")
    return Response(status_code=204)


@router.post("/password-reset/confirm", status_code=204)
def password_reset_confirm(body: ResetConfirmIn, db: DbDep) -> Response:
    set_context(db, company_id=None, user_id=None)
    now = datetime.now(UTC)
    row = db.scalars(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(body.token))
        .with_for_update()
    ).first()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise DomainError(400, "invalid_token")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise DomainError(400, "invalid_token")
    user.password_hash = hash_password(body.new_password)
    row.used_at = now
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return Response(status_code=204)


@router.post("/refresh", response_model=MeOut)
def refresh(request: Request, response: Response, db: DbDep) -> MeOut:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise DomainError(401, "invalid_token")
    row = db.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update()
    ).first()
    if row is None:
        raise DomainError(401, "invalid_token")
    now = datetime.now(UTC)
    if row.revoked_at is not None:
        # Reuse of a rotated token: assume theft, revoke the whole family.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise DomainError(401, "invalid_token")
    if row.expires_at <= now:
        raise DomainError(401, "invalid_token")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise DomainError(401, "invalid_token")

    companies = _memberships(db, user.id)
    ids = {c.id for c in companies}
    if row.active_company_id in ids:
        active = row.active_company_id
    else:
        active = companies[0].id if companies else None
    new = _issue_refresh(db, response, user.id, active)
    row.revoked_at = now
    row.replaced_by_id = new.id
    _set_access(response, user.id, active)
    _set_csrf(response, request.cookies.get(CSRF_COOKIE))  # renew expiry, keep value
    return _me(user, companies, active)


@router.post("/logout", status_code=204)
def logout(request: Request, db: DbDep) -> Response:
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(raw), RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
    response = Response(status_code=204)
    _clear_cookies(response)
    return response


@router.get("/me", response_model=MeOut)
def me(request: Request, user: UserDep,
       db: DbDep) -> MeOut:
    companies = _memberships(db, user.id)
    active = claims_from_request(request).company_id
    if active not in {c.id for c in companies}:
        active = None
    return _me(user, companies, active)


@router.post("/switch-company", response_model=MeOut)
def switch_company(body: SwitchIn, request: Request, response: Response,
                   user: UserDep,
                   db: DbDep) -> MeOut:
    companies = _memberships(db, user.id)
    if body.company_id not in {c.id for c in companies}:
        raise DomainError(403, "not_a_member")
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(raw), RefreshToken.revoked_at.is_(None))
            .values(active_company_id=body.company_id)
        )
    _set_access(response, user.id, body.company_id)
    return _me(user, companies, body.company_id)
