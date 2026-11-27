"""Request authentication and authorization dependencies.

Staff and portal tokens carry different JWT audiences and different cookies; a
portal token can never satisfy a staff dependency and vice versa. Every
permission check happens here on the server — the frontend is never trusted.
"""
from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import Forbidden, Unauthorized
from app.core.ratelimit import client_ip
from app.core.security import Audience, constant_time_equals, decode_access_token
from app.models import AuthSession, PortalUser, User
from app.services.audit import Actor

COOKIES = {
    "staff": {"access": "fw_staff_at", "refresh": "fw_staff_rt", "refresh_path": "/api/v1/auth"},
    "portal": {"access": "fw_portal_at", "refresh": "fw_portal_rt", "refresh_path": "/api/v1/portal/auth"},
}
CSRF_COOKIE = "fw_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _token_from_request(request: Request, audience: Audience) -> tuple[str | None, bool]:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip(), False
    return request.cookies.get(COOKIES[audience]["access"]), True


def _check_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not constant_time_equals(cookie, header):
        raise Forbidden("Missing or invalid CSRF token")


def _authenticate(request: Request, db: Session, audience: Audience):
    token, via_cookie = _token_from_request(request, audience)
    if not token:
        raise Unauthorized()
    try:
        claims = decode_access_token(token, audience)
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Session expired")
    except jwt.PyJWTError:
        raise Unauthorized("Invalid credentials")
    if via_cookie:
        _check_csrf(request)
    session = db.get(AuthSession, uuid.UUID(claims["sid"]))
    if session is None or session.revoked_at is not None or session.audience != audience:
        raise Unauthorized("Session expired")
    if session.expires_at <= datetime.now(timezone.utc):
        raise Unauthorized("Session expired")
    Model = User if audience == "staff" else PortalUser
    subject = db.get(Model, uuid.UUID(claims["sub"]))
    if subject is None or not subject.is_active or subject.id != session.subject_id:
        raise Unauthorized()
    return subject, session


def get_staff_actor(request: Request, db: Session = Depends(get_db)) -> Actor:
    user, session = _authenticate(request, db, "staff")
    actor = Actor(type="staff", id=user.id, label=user.email, permissions=frozenset(user.permission_codes),
                  ip=client_ip(request), user_agent=request.headers.get("user-agent"),
                  request_id=getattr(request.state, "request_id", None), session_id=session.id)
    request.state.actor = actor
    request.state.user = user
    return actor


def get_portal_actor(request: Request, db: Session = Depends(get_db)) -> Actor:
    pu, session = _authenticate(request, db, "portal")
    active = [m for m in pu.memberships if m.is_active]
    if not active:
        raise Forbidden("Your portal access has been suspended")
    actor = Actor(type="portal", id=pu.id, label=pu.email,
                  customer_ids=frozenset(m.customer_id for m in active),
                  invoice_customer_ids=frozenset(m.customer_id for m in active if m.can_view_invoices or m.role == "admin"),
                  booking_customer_ids=frozenset(m.customer_id for m in active if m.can_book),
                  ip=client_ip(request), user_agent=request.headers.get("user-agent"),
                  request_id=getattr(request.state, "request_id", None), session_id=session.id)
    actor.extra["admin_customer_ids"] = frozenset(m.customer_id for m in active if m.role == "admin")
    request.state.actor = actor
    return actor


def require(*perms: str, any_of: bool = False) -> Callable[..., Actor]:
    """Dependency factory: require all (default) or any of the given permissions."""

    def _dep(actor: Actor = Depends(get_staff_actor)) -> Actor:
        ok = any(actor.has(p) for p in perms) if any_of else all(actor.has(p) for p in perms)
        if not ok:
            raise Forbidden()
        return actor

    return _dep


def anonymous_actor(request: Request) -> Actor:
    return Actor(type="anonymous", ip=client_ip(request), user_agent=request.headers.get("user-agent"),
                 request_id=getattr(request.state, "request_id", None))
