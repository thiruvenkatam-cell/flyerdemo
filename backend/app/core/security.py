"""Password hashing, token creation and verification."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

Audience = Literal["staff", "portal"]

_ph = PasswordHasher()  # Argon2id with library defaults (memory-hard)
_DUMMY_HASH = _ph.hash("dummy-password-for-timing")

JWT_ALG = "HS256"


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Constant-ish time verification; runs a dummy verify when user is unknown."""
    try:
        return _ph.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _ph.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def validate_password_strength(password: str) -> list[str]:
    problems = []
    if len(password) < 12:
        problems.append("Password must be at least 12 characters long")
    if len(password) > 128:
        problems.append("Password must be at most 128 characters long")
    classes = sum([any(c.islower() for c in password), any(c.isupper() for c in password),
                   any(c.isdigit() for c in password), any(not c.isalnum() for c in password)])
    if classes < 3:
        problems.append("Password must contain at least three of: lowercase, uppercase, digit, symbol")
    return problems


def create_access_token(subject_id: uuid.UUID, audience: Audience, session_id: uuid.UUID) -> tuple[str, datetime]:
    s = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=s.auth_access_token_minutes)
    payload = {
        "sub": str(subject_id),
        "aud": audience,
        "sid": str(session_id),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": uuid.uuid4().hex,
        "iss": "flyer-crm",
    }
    return jwt.encode(payload, s.auth_secret_key, algorithm=JWT_ALG), exp


def decode_access_token(token: str, audience: Audience) -> dict:
    s = get_settings()
    return jwt.decode(token, s.auth_secret_key, algorithms=[JWT_ALG], audience=audience, issuer="flyer-crm",
                      options={"require": ["exp", "sub", "aud", "sid"]})


def new_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Opaque tokens (refresh, reset, invite) are stored only as keyed hashes."""
    key = get_settings().auth_secret_key.encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


_TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I ambiguity


def new_tracking_number() -> str:
    """Unpredictable public tracking number, e.g. FW7K3QH9M2XA (~50 bits of entropy)."""
    return "FW" + "".join(secrets.choice(_TRACKING_ALPHABET) for _ in range(10))
