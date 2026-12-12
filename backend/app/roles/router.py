"""Staff roles and their permissions (the Roles & permissions settings page).

A company has one default role ("Staff", created on first use) and any number of custom
roles. Company admins are not a role here: they always hold every permission.

Nobody can hand out what they do not hold: creating a role from a copy, or changing a
role's permissions, is refused (403 cannot_grant) when it would add or remove a permission
the caller does not have. Company admins have them all.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.auth.deps import CompanyContext, get_company_context, require_perm
from app.auth.permissions import (
    ALL_PERMISSIONS,
    DEFAULT_ROLE_NAME,
    DEFAULT_STAFF_PERMISSIONS,
    PERMISSIONS,
)
from app.errors import DomainError
from app.models import CompanyRole, Invitation, Membership

router = APIRouter(prefix="/api/roles", tags=["roles"])

AnyMember = Annotated[CompanyContext, Depends(get_company_context)]
CanList = Annotated[CompanyContext, Depends(require_perm("settings.roles", "settings.staff"))]
CanManage = Annotated[CompanyContext, Depends(require_perm("settings.roles"))]

MAX_ROLES = 30


class PermissionOut(BaseModel):
    key: str
    group: str
    label: str
    description: str


class RoleOut(BaseModel):
    id: int
    name: str
    is_default: bool
    permissions: list[str]
    members: int  # active staff with this role (the default role counts unassigned staff)


class RolesOut(BaseModel):
    permissions: list[PermissionOut]
    roles: list[RoleOut]


class MyPermissionsOut(BaseModel):
    permissions: list[str]


def _name(v: str) -> str:
    v = " ".join(v.split())
    if not 1 <= len(v) <= 60:
        raise ValueError("name must be 1 to 60 characters")
    return v


class RoleIn(BaseModel):
    name: str
    copy_from_id: int | None = None  # start with this role's permissions (else none)

    _n = field_validator("name")(_name)


class RolePatch(BaseModel):
    name: str

    _n = field_validator("name")(_name)


class RolePermissions(BaseModel):
    id: int
    permissions: list[str]

    @field_validator("permissions")
    @classmethod
    def _known(cls, v: list[str]) -> list[str]:
        unknown = set(v) - ALL_PERMISSIONS
        if unknown:
            raise ValueError(f"unknown permission: {min(unknown)}")
        return v


class MatrixIn(BaseModel):
    roles: list[RolePermissions]


def ordered(permissions) -> list[str]:
    """Known permission keys in catalogue order."""
    held = set(permissions)
    return [p.key for p in PERMISSIONS if p.key in held]


def ensure_default_role(db: Session, company_id: int) -> None:
    """Create the company's default role if it has none (companies created after 0022)."""
    db.execute(
        insert(CompanyRole)
        .values(company_id=company_id, name=DEFAULT_ROLE_NAME, is_default=True,
                permissions=ordered(DEFAULT_STAFF_PERMISSIONS))
        .on_conflict_do_nothing())


def get_role(db: Session, company_id: int, role_id: int, *, lock: bool = False) -> CompanyRole:
    stmt = select(CompanyRole).where(CompanyRole.id == role_id,
                                     CompanyRole.company_id == company_id)
    role = db.scalars(stmt.with_for_update() if lock else stmt).first()
    if role is None:
        raise DomainError(404, "role_not_found")
    return role


def check_can_grant(ctx: CompanyContext, permissions) -> None:
    """403 cannot_grant unless the caller holds every one of `permissions`."""
    if not set(permissions) <= ctx.permissions:
        raise DomainError(403, "cannot_grant")


def _roles(db: Session, company_id: int) -> list[RoleOut]:
    ensure_default_role(db, company_id)
    roles = db.scalars(
        select(CompanyRole).where(CompanyRole.company_id == company_id)
        .order_by(CompanyRole.is_default.desc(), func.lower(CompanyRole.name), CompanyRole.id)
    ).all()
    counts = dict(db.execute(
        select(Membership.role_id, func.count())
        .where(Membership.company_id == company_id, Membership.role == "company_staff",
               Membership.is_active)
        .group_by(Membership.role_id)).all())
    return [RoleOut(id=r.id, name=r.name, is_default=r.is_default,
                    permissions=ordered(r.permissions),
                    members=counts.get(r.id, 0) + (counts.get(None, 0) if r.is_default else 0))
            for r in roles]


def _out(db: Session, company_id: int) -> RolesOut:
    return RolesOut(permissions=[PermissionOut(**p._asdict()) for p in PERMISSIONS],
                    roles=_roles(db, company_id))


@router.get("/mine", response_model=MyPermissionsOut)
def my_permissions(ctx: AnyMember) -> MyPermissionsOut:
    """What the signed-in user may do in the active company (drives menus and buttons)."""
    return MyPermissionsOut(permissions=ordered(ctx.permissions))


@router.get("", response_model=RolesOut)
def list_roles(ctx: CanList) -> RolesOut:
    return _out(ctx.db, ctx.company_id)


@router.post("", response_model=RolesOut, status_code=201)
def create_role(body: RoleIn, ctx: CanManage) -> RolesOut:
    """409 role_name_taken, role_limit; 404 role_not_found (copy_from_id); 403 cannot_grant."""
    db = ctx.db
    ensure_default_role(db, ctx.company_id)
    n = db.scalar(select(func.count()).select_from(CompanyRole)
                  .where(CompanyRole.company_id == ctx.company_id))
    if n >= MAX_ROLES:
        raise DomainError(409, "role_limit")
    permissions: list[str] = []
    if body.copy_from_id is not None:
        permissions = ordered(get_role(db, ctx.company_id, body.copy_from_id).permissions)
        check_can_grant(ctx, permissions)
    role = CompanyRole(company_id=ctx.company_id, name=body.name, permissions=permissions)
    try:
        with db.begin_nested():
            db.add(role)
            db.flush()
    except IntegrityError as e:
        raise DomainError(409, "role_name_taken") from e
    write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="role.created", entity_type="company_role", entity_id=role.id,
                data={"name": role.name, "permissions": permissions})
    return _out(db, ctx.company_id)


@router.put("/permissions", response_model=RolesOut)
def save_matrix(body: MatrixIn, ctx: CanManage) -> RolesOut:
    """Set the permissions of several roles at once (the matrix's Save). Roles not listed
    are left alone. 404 role_not_found; 403 cannot_grant when a change adds or removes a
    permission the caller does not hold."""
    db = ctx.db
    for item in sorted(body.roles, key=lambda r: r.id):  # lock in id order
        role = get_role(db, ctx.company_id, item.id, lock=True)
        before, after = set(role.permissions) & ALL_PERMISSIONS, set(item.permissions)
        if before == after:
            continue
        check_can_grant(ctx, before ^ after)
        role.permissions = ordered(after)
        write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                    action="role.permissions.updated", entity_type="company_role",
                    entity_id=role.id,
                    data={"name": role.name, "added": ordered(after - before),
                          "removed": ordered(before - after)})
    db.flush()
    return _out(db, ctx.company_id)


@router.patch("/{role_id}", response_model=RolesOut)
def rename_role(role_id: int, body: RolePatch, ctx: CanManage) -> RolesOut:
    """404 role_not_found; 409 role_name_taken."""
    db = ctx.db
    role = get_role(db, ctx.company_id, role_id, lock=True)
    if role.name != body.name:
        old = role.name
        try:
            with db.begin_nested():
                role.name = body.name
                db.flush()
        except IntegrityError as e:
            raise DomainError(409, "role_name_taken") from e
        write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                    action="role.renamed", entity_type="company_role", entity_id=role.id,
                    data={"from": old, "to": role.name})
    return _out(db, ctx.company_id)


@router.delete("/{role_id}", status_code=204)
def delete_role(role_id: int, ctx: CanManage) -> Response:
    """404 role_not_found; 409 role_is_default; 409 role_in_use while any member (active or
    not) or open invitation still has the role. 403 cannot_grant like a permission change."""
    db = ctx.db
    role = get_role(db, ctx.company_id, role_id, lock=True)
    if role.is_default:
        raise DomainError(409, "role_is_default")
    check_can_grant(ctx, set(role.permissions) & ALL_PERMISSIONS)
    used = db.scalar(select(func.count()).select_from(Membership)
                     .where(Membership.company_id == ctx.company_id,
                            Membership.role_id == role.id))
    used += db.scalar(select(func.count()).select_from(Invitation)
                      .where(Invitation.company_id == ctx.company_id,
                             Invitation.role_id == role.id, Invitation.accepted_at.is_(None)))
    if used:
        raise DomainError(409, "role_in_use")
    # accepted invitations keep no role (the membership carried it)
    for inv in db.scalars(select(Invitation).where(Invitation.company_id == ctx.company_id,
                                                   Invitation.role_id == role.id)):
        inv.role_id = None
    db.flush()
    db.delete(role)
    db.flush()
    write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="role.deleted", entity_type="company_role", entity_id=role_id,
                data={"name": role.name})
    return Response(status_code=204)
