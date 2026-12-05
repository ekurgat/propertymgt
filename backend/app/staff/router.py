from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from app.audit import write_audit
from app.auth.deps import CompanyContext, DbDep, require_role
from app.auth.passwords import MIN_PASSWORD_LENGTH, hash_password, verify_password
from app.auth.router import MeOut, start_session
from app.auth.tokens import hash_token, new_opaque_token
from app.config import get_settings
from app.db import set_context
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.models import Invitation, Membership, Tenant, User

router = APIRouter(prefix="/api/staff", tags=["staff"])
public_router = APIRouter(prefix="/api/invitations", tags=["invitations"])

INVITE_TTL = timedelta(days=7)
AnyStaff = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
AdminOnly = Annotated[CompanyContext, Depends(require_role("company_admin"))]
Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]  # sent after commit


class InviteIn(BaseModel):
    email: str
    full_name: str
    role: Literal["company_admin", "company_staff"]

    @field_validator("email")
    @classmethod
    def _norm(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v:
            raise ValueError("invalid email")
        return v


class AcceptIn(BaseModel):
    full_name: str | None = None
    password: str


@router.get("")
def list_staff(ctx: AnyStaff) -> dict:
    db = ctx.db
    members = db.execute(
        select(Membership.id, User.id, User.full_name, User.email, Membership.role,
               Membership.is_active)
        .join(User, User.id == Membership.user_id)
        .where(Membership.company_id == ctx.company_id)
        .order_by(User.full_name, Membership.id)
    ).all()
    invites = db.scalars(
        select(Invitation)
        .where(Invitation.company_id == ctx.company_id, Invitation.accepted_at.is_(None),
               Invitation.expires_at > datetime.now(UTC))
        .order_by(Invitation.id)
    ).all()
    return {
        "members": [
            {"membership_id": m[0], "user_id": m[1], "full_name": m[2], "email": m[3],
             "role": m[4], "is_active": m[5]} for m in members
        ],
        "invitations": [
            {"invitation_id": i.id, "email": i.email, "full_name": i.full_name, "role": i.role,
             "expires_at": i.expires_at} for i in invites
        ],
    }


def create_invitation(db, *, company_id: int, actor_user_id: int, email: str, full_name: str,
                      role: str, sender: EmailSender, tenant_id: int | None = None) -> int:
    """Create an invitation (staff or tenant role), audit it and email the accept link.

    `email` must already be normalised (stripped, lower-case). For role 'tenant' pass
    `tenant_id`: accepting links that tenant record to the user. Returns the invitation id.
    """
    raw, hashed = new_opaque_token()
    inv = Invitation(company_id=company_id, email=email, full_name=full_name.strip(), role=role,
                     token_hash=hashed, expires_at=datetime.now(UTC) + INVITE_TTL,
                     invited_by_user_id=actor_user_id, tenant_id=tenant_id)
    db.add(inv)
    db.flush()
    action = "tenant.invitation.created" if role == "tenant" else "staff.invitation.created"
    write_audit(db, company_id=company_id, actor_user_id=actor_user_id, action=action,
                entity_type="invitation", entity_id=inv.id,
                data={"email": email, "role": role, "tenant_id": tenant_id})
    link = f"{get_settings().frontend_base_url}/invite/{raw}"
    what = "your tenant portal" if role == "tenant" else f"join as {role}"
    sender.send(email, "You have been invited to TenMS",
                f"Hello {inv.full_name},\n\nYou have been invited to {what}.\n"
                f"Accept the invitation here (valid for 7 days):\n{link}\n")
    return inv.id


@router.post("/invitations", status_code=201)
def invite(body: InviteIn, ctx: AdminOnly, sender: Sender) -> dict:
    db = ctx.db
    existing = db.scalars(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.company_id == ctx.company_id, Membership.is_active,
               User.email == body.email)
    ).first()
    if existing is not None:
        raise DomainError(409, "already_member")
    inv_id = create_invitation(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                               email=body.email, full_name=body.full_name, role=body.role,
                               sender=sender)
    return {"invitation_id": inv_id}


@router.post("/{membership_id}/deactivate", status_code=204)
def deactivate(membership_id: int, ctx: AdminOnly) -> Response:
    db = ctx.db
    # Serialise all admin changes in this company: lock every active admin row (by id, so
    # concurrent callers queue instead of deadlocking) before counting or modifying anything.
    db.execute(
        select(Membership.id)
        .where(Membership.company_id == ctx.company_id, Membership.role == "company_admin",
               Membership.is_active)
        .order_by(Membership.id)
        .with_for_update()
    ).all()
    m = db.scalars(
        select(Membership)
        .where(Membership.id == membership_id, Membership.company_id == ctx.company_id)
        .with_for_update()
    ).first()
    if m is None:
        raise DomainError(404, "membership_not_found")
    if m.is_active and m.role == "company_admin":
        others = db.scalar(
            select(func.count()).select_from(Membership).where(
                Membership.company_id == ctx.company_id, Membership.role == "company_admin",
                Membership.is_active, Membership.id != m.id)
        )
        if others == 0:
            raise DomainError(409, "last_admin")
    if m.is_active:
        m.is_active = False
        write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                    action="staff.deactivated", entity_type="membership", entity_id=m.id,
                    data={"user_id": m.user_id, "role": m.role})
    return Response(status_code=204)


def _load_invitation(db, token: str):
    set_context(db, company_id=None, user_id=None)
    row = db.execute(text("select * from invitation_lookup(:h)"),
                     {"h": hash_token(token)}).first()
    if row is None:
        raise DomainError(404, "invitation_not_found")
    if row.accepted_at is not None:
        raise DomainError(410, "invitation_used")
    if row.expires_at <= datetime.now(UTC):
        raise DomainError(410, "invitation_expired")
    return row


@public_router.get("/{token}")
def invitation_info(token: str, db: DbDep) -> dict:
    inv = _load_invitation(db, token)
    exists = db.scalars(select(User.id).where(User.email == inv.email)).first() is not None
    return {"company_name": inv.company_name, "email": inv.email, "full_name": inv.full_name,
            "role": inv.role, "account_exists": exists}


@public_router.post("/{token}/accept", response_model=MeOut)
def accept_invitation(token: str, body: AcceptIn, response: Response, db: DbDep) -> MeOut:
    inv = _load_invitation(db, token)
    user = db.scalars(select(User).where(User.email == inv.email)).first()
    if user is not None:
        if not (user.is_active and user.password_hash
                and verify_password(user.password_hash, body.password)):
            raise DomainError(401, "invalid_credentials")
    else:
        if len(body.password) < MIN_PASSWORD_LENGTH:
            raise DomainError(422, "password_too_short")
        user = User(email=inv.email, full_name=(body.full_name or inv.full_name).strip(),
                    password_hash=hash_password(body.password))
        db.add(user)
        db.flush()

    set_context(db, company_id=inv.company_id, user_id=user.id)
    row = db.scalars(select(Invitation).where(Invitation.id == inv.id,
                                              Invitation.company_id == inv.company_id)
                     .with_for_update()).one()
    if row.accepted_at is not None:
        raise DomainError(410, "invitation_used")
    membership = db.scalars(
        select(Membership).where(Membership.company_id == inv.company_id,
                                 Membership.user_id == user.id, Membership.role == inv.role)
    ).first()
    if membership is None:
        membership = Membership(company_id=inv.company_id, user_id=user.id, role=inv.role)
        db.add(membership)
    else:
        membership.is_active = True
    row.accepted_at = datetime.now(UTC)
    if row.tenant_id is not None:
        # Link the invited tenant record to the user (portal login). One tenant record per
        # user per company (uq_tenants_company_user); the savepoint catches a racing link.
        other = db.scalar(select(Tenant.id).where(Tenant.company_id == inv.company_id,
                                                  Tenant.user_id == user.id,
                                                  Tenant.id != row.tenant_id))
        if other is not None:
            raise DomainError(409, "tenant_already_linked")
        try:
            with db.begin_nested():
                db.execute(update(Tenant).where(Tenant.id == row.tenant_id,
                                                Tenant.company_id == inv.company_id)
                           .values(user_id=user.id))
        except IntegrityError as e:
            if "uq_tenants_company_user" not in str(e.orig):
                raise
            raise DomainError(409, "tenant_already_linked") from None
    db.flush()
    kind = "tenant" if inv.role == "tenant" else "staff"
    write_audit(db, company_id=inv.company_id, actor_user_id=user.id,
                action=f"{kind}.invitation.accepted", entity_type="invitation", entity_id=inv.id,
                data={"role": inv.role})
    db.flush()
    return start_session(db, response, user, active_company_id=inv.company_id)
