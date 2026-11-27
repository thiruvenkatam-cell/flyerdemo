"""Audit logging helpers. Sensitive values are stripped before persisting."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models import AuditLog

_SENSITIVE_FIELDS = {"password_hash", "token_hash", "refresh_token_hash", "previous_token_hash", "storage_key"}


@dataclass
class Actor:
    type: str  # staff | portal | system | anonymous
    id: uuid.UUID | None = None
    label: str | None = None
    permissions: frozenset[str] = frozenset()
    customer_ids: frozenset[uuid.UUID] = frozenset()  # portal only
    invoice_customer_ids: frozenset[uuid.UUID] = frozenset()  # portal: memberships allowed to see invoices
    booking_customer_ids: frozenset[uuid.UUID] = frozenset()
    ip: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    session_id: uuid.UUID | None = None
    extra: dict = field(default_factory=dict)

    def has(self, perm: str) -> bool:
        return self.type == "staff" and perm in self.permissions

    @property
    def user_id(self) -> uuid.UUID | None:
        return self.id if self.type == "staff" else None

    @property
    def portal_user_id(self) -> uuid.UUID | None:
        return self.id if self.type == "portal" else None


SYSTEM = Actor(type="system", label="system")


def _jsonable(v: Any) -> Any:
    if isinstance(v, (uuid.UUID, Decimal)):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [_jsonable(x) for x in v]
    return v


def snapshot(obj: Any, fields: list[str] | None = None) -> dict:
    """Column values of an ORM object, minus secrets."""
    if obj is None:
        return {}
    mapper = inspect(obj).mapper
    out = {}
    for col in mapper.column_attrs:
        key = col.key
        if key in _SENSITIVE_FIELDS or (fields and key not in fields):
            continue
        out[key] = _jsonable(getattr(obj, key))
    return out


def diff(before: dict, after: dict) -> tuple[dict, dict]:
    keys = {k for k in set(before) | set(after) if before.get(k) != after.get(k) and k not in ("updated_at", "version")}
    return {k: before.get(k) for k in keys}, {k: after.get(k) for k in keys}


def record(
    db: Session,
    actor: Actor,
    action: str,
    entity_type: str | None = None,
    entity_id: Any = None,
    summary: str | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            at=datetime.now(timezone.utc),
            actor_type=actor.type,
            actor_id=actor.id,
            actor_label=actor.label,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            summary=(summary or "")[:255] or None,
            before=_jsonable(before) if before else None,
            after=_jsonable(after) if after else None,
            ip=actor.ip,
            user_agent=(actor.user_agent or "")[:255] or None,
            request_id=actor.request_id,
        )
    )
