"""Staff and portal authentication endpoints (cookie based, with Bearer support for API clients)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.deps import COOKIES, CSRF_COOKIE, anonymous_actor, get_portal_actor, get_staff_actor
from app.core.config import get_settings
from app.core.db import get_db
from app.core.ratelimit import client_ip, enforce
from app.core.security import Audience
from app.models import Customer, PortalUser, User
from app.services import auth_service
from app.services.audit import Actor

router = APIRouter(prefix="/auth", tags=["auth"])
portal_router = APIRouter(prefix="/portal/auth", tags=["portal-auth"])


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


class ResetRequestIn(BaseModel):
    email: EmailStr


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(max_length=128)


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(max_length=128)


def _set_cookies(response: Response, audience: Audience, tokens: auth_service.IssuedTokens) -> None:
    s = get_settings()
    c = COOKIES[audience]
    common = {"secure": s.auth_cookie_secure, "samesite": "lax", "domain": s.auth_cookie_domain}
    response.set_cookie(c["access"], tokens.access_token, httponly=True, path="/api",
                        max_age=s.auth_access_token_minutes * 60, **common)
    response.set_cookie(c["refresh"], tokens.refresh_token, httponly=True, path=c["refresh_path"],
                        max_age=s.auth_refresh_token_days * 86400, **common)
    # Readable by JS so it can be echoed in the X-CSRF-Token header (double-submit pattern).
    response.set_cookie(CSRF_COOKIE, tokens.csrf_token, httponly=False, path="/",
                        max_age=s.auth_refresh_token_days * 86400, **common)


def _clear_cookies(response: Response, audience: Audience) -> None:
    s = get_settings()
    c = COOKIES[audience]
    response.delete_cookie(c["access"], path="/api", domain=s.auth_cookie_domain)
    response.delete_cookie(c["refresh"], path=c["refresh_path"], domain=s.auth_cookie_domain)


def staff_profile(user: User) -> dict:
    from app.api.v1.avatars import avatar_url

    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "roles": user.role_codes, "avatar_url": avatar_url("staff", user),
            "permissions": sorted(user.permission_codes), "must_change_password": user.must_change_password}


def portal_profile(db: Session, pu: PortalUser) -> dict:
    accounts = []
    for m in pu.memberships:
        if not m.is_active:
            continue
        c = db.get(Customer, m.customer_id)
        accounts.append({"customer_id": str(c.id), "code": c.code, "name": c.display_name, "role": m.role,
                         "can_view_invoices": m.can_view_invoices or m.role == "admin", "can_book": m.can_book})
    from app.api.v1.avatars import avatar_url

    return {"id": str(pu.id), "email": pu.email, "full_name": pu.full_name, "phone": pu.phone, "avatar_url": avatar_url("portal", pu),
            "email_notifications": pu.email_notifications, "accounts": accounts}


# ---------------- Staff ----------------

@router.post("/login")
def staff_login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    enforce(request, "login", s.rate_limit_login_per_minute, 60)
    enforce(request, "login-email", s.rate_limit_login_per_minute, 300, extra_key=body.email.lower())
    user, tokens = auth_service.login(db, "staff", body.email, body.password, client_ip(request), request.headers.get("user-agent"))
    _set_cookies(response, "staff", tokens)
    return {"user": staff_profile(user), "access_token": tokens.access_token, "csrf_token": tokens.csrf_token,
            "expires_at": tokens.access_expires_at}


@router.post("/refresh")
def staff_refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    enforce(request, "refresh", 60, 60)
    user, tokens = auth_service.refresh(db, "staff", request.cookies.get(COOKIES["staff"]["refresh"]), client_ip(request),
                                        request.headers.get("user-agent"))
    _set_cookies(response, "staff", tokens)
    return {"user": staff_profile(user), "csrf_token": tokens.csrf_token, "expires_at": tokens.access_expires_at}


@router.post("/logout")
def staff_logout(response: Response, actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    auth_service.logout(db, actor.session_id, actor)
    _clear_cookies(response, "staff")
    return {"message": "Signed out"}


@router.get("/me")
def staff_me(request: Request, actor: Actor = Depends(get_staff_actor)):
    return staff_profile(request.state.user)


@router.post("/change-password")
def staff_change_password(body: ChangePasswordIn, request: Request, response: Response,
                          actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    user = db.get(User, actor.id)
    auth_service.change_password(db, "staff", user, body.current_password, body.new_password, actor)
    _clear_cookies(response, "staff")
    return {"message": "Password changed. Please sign in again."}


@router.post("/password-reset/request", status_code=202)
def staff_reset_request(body: ResetRequestIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "reset", 5, 900)
    auth_service.request_password_reset(db, "staff", body.email, client_ip(request))
    return {"message": "If an account exists for that email, a reset link has been sent."}


@router.post("/password-reset/confirm")
def staff_reset_confirm(body: ResetConfirmIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "reset-confirm", 10, 900)
    auth_service.confirm_password_reset(db, "staff", body.token, body.new_password, client_ip(request))
    return {"message": "Password updated. You can now sign in."}


# ---------------- Portal ----------------

@portal_router.post("/login")
def portal_login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    enforce(request, "portal-login", s.rate_limit_login_per_minute, 60)
    enforce(request, "portal-login-email", s.rate_limit_login_per_minute, 300, extra_key=body.email.lower())
    pu, tokens = auth_service.login(db, "portal", body.email, body.password, client_ip(request), request.headers.get("user-agent"))
    _set_cookies(response, "portal", tokens)
    return {"user": portal_profile(db, pu), "access_token": tokens.access_token, "csrf_token": tokens.csrf_token,
            "expires_at": tokens.access_expires_at}


@portal_router.post("/refresh")
def portal_refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    enforce(request, "portal-refresh", 60, 60)
    pu, tokens = auth_service.refresh(db, "portal", request.cookies.get(COOKIES["portal"]["refresh"]), client_ip(request),
                                      request.headers.get("user-agent"))
    _set_cookies(response, "portal", tokens)
    return {"user": portal_profile(db, pu), "csrf_token": tokens.csrf_token, "expires_at": tokens.access_expires_at}


@portal_router.post("/logout")
def portal_logout(response: Response, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    auth_service.logout(db, actor.session_id, actor)
    _clear_cookies(response, "portal")
    return {"message": "Signed out"}


@portal_router.get("/me")
def portal_me(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    return portal_profile(db, db.get(PortalUser, actor.id))


@portal_router.post("/change-password")
def portal_change_password(body: ChangePasswordIn, response: Response, actor: Actor = Depends(get_portal_actor),
                           db: Session = Depends(get_db)):
    auth_service.change_password(db, "portal", db.get(PortalUser, actor.id), body.current_password, body.new_password, actor)
    _clear_cookies(response, "portal")
    return {"message": "Password changed. Please sign in again."}


@portal_router.post("/password-reset/request", status_code=202)
def portal_reset_request(body: ResetRequestIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "portal-reset", 5, 900)
    auth_service.request_password_reset(db, "portal", body.email, client_ip(request))
    return {"message": "If an account exists for that email, a reset link has been sent."}


@portal_router.post("/password-reset/confirm")
def portal_reset_confirm(body: ResetConfirmIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "portal-reset-confirm", 10, 900)
    auth_service.confirm_password_reset(db, "portal", body.token, body.new_password, client_ip(request))
    return {"message": "Password updated. You can now sign in."}


@portal_router.post("/accept-invite")
def portal_accept_invite(body: AcceptInviteIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "portal-invite", 10, 900)
    auth_service.accept_invitation(db, body.token, body.password, client_ip(request))
    return {"message": "Your portal account is ready. Please sign in."}


_ = anonymous_actor  # re-exported for other routers
