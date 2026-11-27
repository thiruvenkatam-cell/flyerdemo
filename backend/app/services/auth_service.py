"""Authentication for staff and customer-portal audiences (kept strictly separate)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Unauthorized, ValidationFailed
from app.core.security import (Audience, create_access_token, hash_password, hash_token, needs_rehash, new_opaque_token,
                               validate_password_strength, verify_password)
from app.models import AuthSession, PasswordResetToken, PortalInvitation, PortalMembership, PortalUser, User
from app.services import audit


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class IssuedTokens:
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    csrf_token: str
    session_id: uuid.UUID


def _model(audience: Audience):
    return User if audience == "staff" else PortalUser


def _issue(db: Session, audience: Audience, subject_id: uuid.UUID, ip: str | None, ua: str | None,
           session: AuthSession | None = None) -> IssuedTokens:
    s = get_settings()
    refresh = new_opaque_token()
    now = _now()
    if session is None:
        session = AuthSession(audience=audience, subject_id=subject_id, created_at=now,
                              refresh_token_hash=hash_token(refresh),
                              expires_at=now + timedelta(days=s.auth_refresh_token_days), ip=ip, user_agent=(ua or "")[:255])
        db.add(session)
    else:
        session.previous_token_hash = session.refresh_token_hash
        session.refresh_token_hash = hash_token(refresh)
        session.last_used_at = now
        session.ip = ip
    db.flush()
    access, exp = create_access_token(subject_id, audience, session.id)
    return IssuedTokens(access, exp, refresh, session.expires_at, new_opaque_token(24), session.id)


def login(db: Session, audience: Audience, email: str, password: str, ip: str | None, ua: str | None):
    s = get_settings()
    Model = _model(audience)
    email_norm = email.strip().lower()
    subject = db.execute(select(Model).where(Model.email == email_norm)).scalar_one_or_none()
    actor = audit.Actor(type="anonymous", label=email_norm, ip=ip, user_agent=ua)
    generic = Unauthorized("Invalid email or password")

    if subject is not None and subject.locked_until and subject.locked_until > _now():
        verify_password(password, None)  # keep timing similar
        audit.record(db, actor, f"auth.{audience}.login_locked", audience, subject.id, "Login attempt on locked account")
        db.commit()
        raise Unauthorized("Account temporarily locked due to repeated failed logins. Try again later.")

    ok = verify_password(password, subject.password_hash if subject else None)
    if not ok or subject is None or not subject.is_active:
        if subject is not None:
            subject.failed_login_count += 1
            if subject.failed_login_count >= s.auth_max_failed_logins:
                subject.locked_until = _now() + timedelta(minutes=s.auth_lockout_minutes)
                subject.failed_login_count = 0
        audit.record(db, actor, f"auth.{audience}.login_failed", audience, subject.id if subject else None, "Failed login")
        db.commit()
        raise generic

    if audience == "portal" and not any(m.is_active for m in subject.memberships):
        audit.record(db, actor, "auth.portal.login_failed", "portal", subject.id, "No active customer membership")
        db.commit()
        raise generic

    subject.failed_login_count = 0
    subject.locked_until = None
    subject.last_login_at = _now()
    if needs_rehash(subject.password_hash):
        subject.password_hash = hash_password(password)
    tokens = _issue(db, audience, subject.id, ip, ua)
    audit.record(db, audit.Actor(type=audience, id=subject.id, label=subject.email, ip=ip, user_agent=ua),
                 f"auth.{audience}.login", audience, subject.id, "Signed in")
    db.commit()
    return subject, tokens


def refresh(db: Session, audience: Audience, refresh_token: str | None, ip: str | None, ua: str | None):
    if not refresh_token:
        raise Unauthorized("Session expired")
    h = hash_token(refresh_token)
    session = db.execute(select(AuthSession).where(AuthSession.refresh_token_hash == h, AuthSession.audience == audience)
                         .with_for_update()).scalar_one_or_none()
    if session is None:
        # Reuse of an already-rotated token => likely theft: revoke that session.
        reused = db.execute(select(AuthSession).where(AuthSession.previous_token_hash == h)).scalar_one_or_none()
        if reused and reused.revoked_at is None:
            reused.revoked_at = _now()
            reused.revoke_reason = "refresh_reuse"
            audit.record(db, audit.Actor(type="system", ip=ip), "auth.refresh_reuse_detected", audience, reused.subject_id,
                         "Rotated refresh token reused; session revoked")
            db.commit()
        raise Unauthorized("Session expired")
    if session.revoked_at or session.expires_at <= _now():
        raise Unauthorized("Session expired")
    subject = db.get(_model(audience), session.subject_id)
    if subject is None or not subject.is_active:
        session.revoked_at = _now()
        session.revoke_reason = "subject_inactive"
        db.commit()
        raise Unauthorized("Session expired")
    tokens = _issue(db, audience, subject.id, ip, ua, session=session)
    db.commit()
    return subject, tokens


def logout(db: Session, session_id: uuid.UUID | None, actor: audit.Actor) -> None:
    if session_id:
        db.execute(update(AuthSession).where(AuthSession.id == session_id, AuthSession.revoked_at.is_(None))
                   .values(revoked_at=_now(), revoke_reason="logout"))
    audit.record(db, actor, f"auth.{actor.type}.logout", actor.type, actor.id, "Signed out")
    db.commit()


def revoke_all_sessions(db: Session, audience: Audience, subject_id: uuid.UUID, reason: str) -> None:
    db.execute(update(AuthSession).where(AuthSession.audience == audience, AuthSession.subject_id == subject_id,
                                         AuthSession.revoked_at.is_(None)).values(revoked_at=_now(), revoke_reason=reason))


def _check_password(pw: str) -> None:
    problems = validate_password_strength(pw)
    if problems:
        raise ValidationFailed("Password does not meet requirements", details=[{"field": "password", "message": p} for p in problems])


def change_password(db: Session, audience: Audience, subject, current: str, new: str, actor: audit.Actor) -> None:
    if not verify_password(current, subject.password_hash):
        raise ValidationFailed("Current password is incorrect", details=[{"field": "current_password", "message": "Incorrect"}])
    _check_password(new)
    subject.password_hash = hash_password(new)
    if audience == "staff":
        subject.must_change_password = False
        subject.password_changed_at = _now()
    revoke_all_sessions(db, audience, subject.id, "password_change")
    audit.record(db, actor, f"auth.{audience}.password_changed", audience, subject.id, "Password changed")
    db.commit()


def request_password_reset(db: Session, audience: Audience, email: str, ip: str | None) -> str | None:
    """Returns the raw token (for emailing) or None. Callers must not reveal whether the email exists."""
    s = get_settings()
    subject = db.execute(select(_model(audience)).where(_model(audience).email == email.strip().lower())).scalar_one_or_none()
    if subject is None or not subject.is_active:
        return None
    token = new_opaque_token()
    db.add(PasswordResetToken(audience=audience, subject_id=subject.id, token_hash=hash_token(token), created_at=_now(),
                              expires_at=_now() + timedelta(minutes=s.password_reset_token_minutes)))
    audit.record(db, audit.Actor(type="anonymous", ip=ip, label=subject.email), f"auth.{audience}.reset_requested",
                 audience, subject.id, "Password reset requested")
    from app.services import notification_service

    link = f"{s.frontend_base_url}/{'portal/' if audience == 'portal' else ''}reset-password?token={token}"
    notification_service.enqueue_direct(
        db, event="password_reset", recipient=subject.email,
        subject="Reset your password",
        body=f"A password reset was requested for your account. Use this link within {s.password_reset_token_minutes} "
             f"minutes:\n\n{link}\n\nIf you did not request this, ignore this email.",
        dedupe_key=None,
    )
    db.commit()
    return token


def confirm_password_reset(db: Session, audience: Audience, token: str, new_password: str, ip: str | None) -> None:
    row = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token),
                                                      PasswordResetToken.audience == audience).with_for_update()).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= _now():
        raise ValidationFailed("This reset link is invalid or has expired")
    _check_password(new_password)
    subject = db.get(_model(audience), row.subject_id)
    if subject is None or not subject.is_active:
        raise ValidationFailed("This reset link is invalid or has expired")
    subject.password_hash = hash_password(new_password)
    subject.failed_login_count = 0
    subject.locked_until = None
    row.used_at = _now()
    revoke_all_sessions(db, audience, subject.id, "password_reset")
    audit.record(db, audit.Actor(type="anonymous", ip=ip, label=subject.email), f"auth.{audience}.password_reset",
                 audience, subject.id, "Password reset completed")
    db.commit()


def accept_invitation(db: Session, token: str, password: str, ip: str | None) -> PortalUser:
    inv = db.execute(select(PortalInvitation).where(PortalInvitation.token_hash == hash_token(token)).with_for_update()
                     ).scalar_one_or_none()
    if inv is None or inv.accepted_at or inv.revoked_at or inv.expires_at <= _now():
        raise ValidationFailed("This invitation is invalid or has expired")
    email = inv.email.lower()
    pu = db.execute(select(PortalUser).where(PortalUser.email == email)).scalar_one_or_none()
    if pu is None:
        _check_password(password)
        pu = PortalUser(email=email, full_name=inv.full_name, password_hash=hash_password(password))
        db.add(pu)
        db.flush()
    elif not verify_password(password, pu.password_hash):
        # Existing portal user joining another organisation must prove ownership.
        raise ValidationFailed("An account with this email exists; enter its current password to accept")
    existing = db.execute(select(PortalMembership).where(PortalMembership.portal_user_id == pu.id,
                                                         PortalMembership.customer_id == inv.customer_id)).scalar_one_or_none()
    if existing is None:
        db.add(PortalMembership(portal_user_id=pu.id, customer_id=inv.customer_id, role=inv.role,
                                can_view_invoices=inv.can_view_invoices))
    else:
        existing.is_active = True
    inv.accepted_at = _now()
    audit.record(db, audit.Actor(type="portal", id=pu.id, label=pu.email, ip=ip), "portal.invitation_accepted",
                 "customer", inv.customer_id, "Portal invitation accepted")
    db.commit()
    db.refresh(pu)
    return pu
