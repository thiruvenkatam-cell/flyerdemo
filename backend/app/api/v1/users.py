"""Internal user, role and permission administration."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1._util import PageParams, get_or_404, like, page_params, paginate
from app.api.deps import require
from app.core.db import get_db
from app.core.errors import Conflict, ValidationFailed
from app.core.permissions import PERMISSIONS
from app.core.security import hash_password, validate_password_strength
from app.models import Permission, Role, User
from app.services import audit, auth_service

router = APIRouter(tags=["users"])


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    is_active: bool
    roles: list[str]
    last_login_at: datetime | None
    locked_until: datetime | None
    created_at: datetime


def _out(u: User) -> dict:
    from app.api.v1.avatars import avatar_url

    return {"avatar_url": avatar_url("staff", u), "id": u.id, "email": u.email, "full_name": u.full_name, "phone": u.phone, "is_active": u.is_active,
            "roles": u.role_codes, "last_login_at": u.last_login_at, "locked_until": u.locked_until, "created_at": u.created_at}


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=40)
    roles: list[str] = Field(min_length=1)
    temporary_password: str = Field(max_length=128)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=40)
    roles: list[str] | None = None
    is_active: bool | None = None


class RolePermissionsIn(BaseModel):
    permissions: list[str]


def _roles(db: Session, codes: list[str]) -> list[Role]:
    roles = db.execute(select(Role).where(Role.code.in_(codes))).scalars().all()
    if len(roles) != len(set(codes)):
        raise ValidationFailed("Unknown role code")
    return list(roles)


def _active_superadmins(db: Session) -> int:
    return db.execute(select(func.count(User.id)).join(User.roles).where(Role.code == "super_admin", User.is_active.is_(True))).scalar_one()


@router.get("/users")
def list_users(q: str | None = Query(None, max_length=100), role: str | None = None, active: bool | None = None,
               p: PageParams = Depends(page_params), actor=Depends(require("users.view")), db: Session = Depends(get_db)):
    stmt = select(User)
    if q:
        stmt = stmt.where(or_(User.email.ilike(like(q)), User.full_name.ilike(like(q))))
    if role:
        stmt = stmt.where(User.roles.any(Role.code == role))
    if active is not None:
        stmt = stmt.where(User.is_active.is_(active))
    return paginate(db, stmt.order_by(User.full_name), p, _out)


@router.get("/users/assignable")
def assignable_users(permission: str = Query(..., max_length=60), actor=Depends(require("users.view", "shipments.view", "leads.view",
                     "tickets.view", "pickups.view", "claims.view", any_of=True)), db: Session = Depends(get_db)):
    """Minimal list (id, name) of active users holding a permission — for assignment dropdowns."""
    if permission not in PERMISSIONS:
        raise ValidationFailed("Unknown permission")
    rows = db.execute(select(User).where(User.is_active.is_(True), User.roles.any(Role.permissions.any(Permission.code == permission)))
                      .order_by(User.full_name)).scalars().all()
    from app.api.v1.avatars import avatar_url

    return [{"id": u.id, "full_name": u.full_name, "avatar_url": avatar_url("staff", u)} for u in rows]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, actor=Depends(require("users.manage")), db: Session = Depends(get_db)):
    problems = validate_password_strength(body.temporary_password)
    if problems:
        raise ValidationFailed("Password does not meet requirements", [{"field": "temporary_password", "message": p} for p in problems])
    email = body.email.lower()
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise Conflict("A user with this email already exists")
    roles = _roles(db, body.roles)
    if any(r.code == "super_admin" for r in roles) and not actor.has("roles.manage"):
        raise ValidationFailed("Only role administrators can grant super_admin")
    u = User(email=email, full_name=body.full_name, phone=body.phone, password_hash=hash_password(body.temporary_password),
             must_change_password=True, roles=roles)
    db.add(u)
    db.flush()
    audit.record(db, actor, "user.created", "user", u.id, f"Created user {email}", after={"roles": body.roles})
    db.commit()
    return _out(u)


@router.get("/users/{user_id}")
def get_user(user_id: uuid.UUID, actor=Depends(require("users.view")), db: Session = Depends(get_db)):
    return _out(get_or_404(db, User, user_id, "User"))


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserUpdate, actor=Depends(require("users.manage")), db: Session = Depends(get_db)):
    u = get_or_404(db, User, user_id, "User")
    before = {"roles": u.role_codes, "is_active": u.is_active, "full_name": u.full_name}
    was_super = "super_admin" in u.role_codes and u.is_active
    if body.full_name is not None:
        u.full_name = body.full_name
    if body.phone is not None:
        u.phone = body.phone
    if body.roles is not None:
        new_roles = _roles(db, body.roles)
        touches_super = ("super_admin" in body.roles) != ("super_admin" in u.role_codes)
        if touches_super and not actor.has("roles.manage"):
            raise ValidationFailed("Only role administrators can grant or remove super_admin")
        u.roles = new_roles
    if body.is_active is not None:
        if u.id == actor.id and body.is_active is False:
            raise ValidationFailed("You cannot suspend your own account")
        u.is_active = body.is_active
        if not body.is_active:
            auth_service.revoke_all_sessions(db, "staff", u.id, "suspended")
    db.flush()
    if was_super and ("super_admin" not in u.role_codes or not u.is_active) and _active_superadmins(db) == 0:
        raise ValidationFailed("At least one active super administrator must remain")
    if body.roles is not None and set(before["roles"]) != set(u.role_codes):
        auth_service.revoke_all_sessions(db, "staff", u.id, "roles_changed")
    audit.record(db, actor, "user.updated", "user", u.id, f"Updated user {u.email}", before=before,
                 after={"roles": u.role_codes, "is_active": u.is_active, "full_name": u.full_name})
    db.commit()
    return _out(u)


@router.post("/users/{user_id}/unlock")
def unlock_user(user_id: uuid.UUID, actor=Depends(require("users.manage")), db: Session = Depends(get_db)):
    u = get_or_404(db, User, user_id, "User")
    u.locked_until, u.failed_login_count = None, 0
    audit.record(db, actor, "user.unlocked", "user", u.id, f"Unlocked {u.email}")
    db.commit()
    return _out(u)


@router.post("/users/{user_id}/send-password-reset", status_code=202)
def admin_send_reset(user_id: uuid.UUID, actor=Depends(require("users.manage")), db: Session = Depends(get_db)):
    u = get_or_404(db, User, user_id, "User")
    auth_service.request_password_reset(db, "staff", u.email, actor.ip)
    audit.record(db, actor, "user.reset_link_sent", "user", u.id, f"Reset link sent to {u.email}")
    db.commit()
    return {"message": "Password reset email queued"}


@router.get("/roles")
def list_roles(actor=Depends(require("users.view")), db: Session = Depends(get_db)):
    roles = db.execute(select(Role).order_by(Role.name)).scalars().all()
    return [{"code": r.code, "name": r.name, "description": r.description, "is_system": r.is_system,
             "permissions": sorted(p.code for p in r.permissions)} for r in roles]


@router.get("/permissions")
def list_permissions(actor=Depends(require("users.view"))):
    return [{"code": k, "description": v} for k, v in sorted(PERMISSIONS.items())]


@router.put("/roles/{code}/permissions")
def set_role_permissions(code: str, body: RolePermissionsIn, actor=Depends(require("roles.manage")), db: Session = Depends(get_db)):
    role = db.execute(select(Role).where(Role.code == code)).scalar_one_or_none()
    if role is None:
        from app.core.errors import NotFound

        raise NotFound("Role")
    if role.code == "super_admin":
        raise ValidationFailed("The super_admin role always has every permission")
    unknown = set(body.permissions) - set(PERMISSIONS)
    if unknown:
        raise ValidationFailed(f"Unknown permissions: {sorted(unknown)}")
    before = sorted(p.code for p in role.permissions)
    role.permissions = list(db.execute(select(Permission).where(Permission.code.in_(body.permissions))).scalars().all())
    audit.record(db, actor, "role.permissions_changed", "role", role.code, f"Permissions changed for {role.code}",
                 before={"permissions": before}, after={"permissions": sorted(body.permissions)})
    db.commit()
    return {"code": role.code, "permissions": sorted(p.code for p in role.permissions)}
