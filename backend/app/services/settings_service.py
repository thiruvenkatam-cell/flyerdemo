"""Typed access to configurable business settings stored in system_settings."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.models import SystemSetting
from app.services import audit

# key -> (default, description, type)
DEFAULT_SETTINGS: dict[str, tuple[Any, str, type]] = {
    "quote_validity_days": (14, "Default number of days a quotation remains valid", int),
    "quote_discount_approval_percent": (10, "Discounts above this percent of the subtotal require approval", int),
    "default_tax_rate_code": ("", "Tax rate code applied to new quotations/invoices (blank = none)", str),
    "invoice_payment_terms_days": (15, "Default invoice due period for customers without credit terms", int),
    "stale_tracking_hours": (48, "Raise an exception when an in-transit shipment has no event for this many hours", int),
    "eta_warning_days": (1, "Flag shipments this many days before their latest estimated delivery date", int),
    "credit_policy": ("warn", "What happens when a booking would exceed credit: none | warn | block", str),
    "public_tracking_show_city": (True, "Public tracking shows origin/destination city (never street addresses)", bool),
    "public_tracking_show_events": (True, "Public tracking shows customer-visible event history", bool),
    "ticket_default_due_hours": (48, "Default support ticket response window in hours", int),
    "payment_reminder_days_after_due": (3, "Send an overdue reminder this many days after the due date", int),
    "company_display_name": ("Flyer Worldwide Express", "Name shown on documents and emails", str),
    "company_address": ("", "Address printed on quotations and invoices", str),
    "company_tax_id": ("", "Company tax registration printed on invoices", str),
    "booking_terms_text": ("", "Terms the customer must acknowledge when booking (company-approved wording)", str),
    "upload_allowed_types": (["application/pdf", "image/jpeg", "image/png", "image/webp"], "Allowed upload MIME types", list),
}

CREDIT_POLICIES = {"none", "warn", "block"}


def get_setting(db: Session, key: str) -> Any:
    default, _, _ = DEFAULT_SETTINGS[key]
    row = db.get(SystemSetting, key)
    return default if row is None or row.value is None else row.value


def all_settings(db: Session) -> list[dict]:
    rows = {r.key: r for r in db.query(SystemSetting).all()}
    out = []
    for key, (default, desc, typ) in DEFAULT_SETTINGS.items():
        r = rows.get(key)
        out.append({"key": key, "value": r.value if r and r.value is not None else default, "default": default,
                    "description": desc, "type": typ.__name__, "updated_at": r.updated_at if r else None})
    return out


def set_setting(db: Session, actor: audit.Actor, key: str, value: Any) -> None:
    if key not in DEFAULT_SETTINGS:
        raise ValidationFailed(f"Unknown setting '{key}'")
    _, desc, typ = DEFAULT_SETTINGS[key]
    if typ is int and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
        raise ValidationFailed(f"'{key}' must be a non-negative integer")
    if typ is bool and not isinstance(value, bool):
        raise ValidationFailed(f"'{key}' must be true or false")
    if typ is str and not isinstance(value, str):
        raise ValidationFailed(f"'{key}' must be text")
    if typ is list and not (isinstance(value, list) and all(isinstance(x, str) for x in value)):
        raise ValidationFailed(f"'{key}' must be a list of strings")
    if key == "credit_policy" and value not in CREDIT_POLICIES:
        raise ValidationFailed("credit_policy must be one of none, warn, block")
    row = db.get(SystemSetting, key)
    before = row.value if row else None
    if row is None:
        row = SystemSetting(key=key, description=desc)
        db.add(row)
    row.value = value
    row.updated_at = datetime.now(timezone.utc)
    row.updated_by_id = actor.user_id
    audit.record(db, actor, "settings.update", "system_setting", key, f"Setting {key} changed",
                 before={"value": before}, after={"value": value})
