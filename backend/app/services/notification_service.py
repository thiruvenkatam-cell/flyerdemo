"""Event-driven notifications with templates, preferences, dedupe, approval and retries."""
from __future__ import annotations

import string
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.integrations.email.providers import get_provider
from app.models import Customer, Notification, NotificationDeliveryLog, NotificationTemplate, PortalMembership, PortalUser
from app.services import audit

MAX_ATTEMPTS = 5

EVENTS = {
    "booking_confirmed": "Booking confirmed",
    "pickup_scheduled": "Pickup scheduled",
    "shipment_collected": "Shipment collected",
    "shipment_dispatched": "Shipment dispatched",
    "customs_documents_missing": "Customs documents requested",
    "customs_clearance_required": "Customs clearance required",
    "delivery_estimate_exceeded": "Delivery estimate exceeded",
    "out_for_delivery": "Out for delivery",
    "delivered": "Delivered",
    "invoice_issued": "Invoice issued",
    "payment_overdue": "Payment overdue",
    "claim_updated": "Claim updated",
    "ticket_response": "Support ticket response",
    "quotation_sent": "Quotation sent",
    "portal_invitation": "Portal invitation",
    "password_reset": "Password reset",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def render(template: str, context: dict) -> str:
    return string.Template(template).safe_substitute({k: ("" if v is None else str(v)) for k, v in context.items()})


def _recipients(db: Session, customer: Customer) -> list[str]:
    emails: list[str] = []
    if customer.email:
        emails.append(customer.email.lower())
    rows = db.execute(
        select(PortalUser.email).join(PortalMembership, PortalMembership.portal_user_id == PortalUser.id)
        .where(PortalMembership.customer_id == customer.id, PortalMembership.is_active.is_(True),
               PortalUser.is_active.is_(True), PortalUser.email_notifications.is_(True))
    ).scalars()
    for e in rows:
        if e.lower() not in emails:
            emails.append(e.lower())
    return emails


def enqueue_event(db: Session, event: str, customer: Customer, context: dict, entity_type: str, entity_id: uuid.UUID,
                  dedupe_suffix: str = "", actor: audit.Actor | None = None) -> int:
    """Queue customer notifications for an event. Returns number queued (0 if suppressed/opted out/no template)."""
    tpl = db.execute(select(NotificationTemplate).where(NotificationTemplate.event == event,
                                                        NotificationTemplate.channel == "email",
                                                        NotificationTemplate.is_active.is_(True))).scalar_one_or_none()
    if tpl is None or not customer.email_opt_in:
        return 0
    ctx = {"customer_name": customer.display_name, **context}
    subject, body = render(tpl.subject, ctx), render(tpl.body, ctx)
    queued = 0
    for email in _recipients(db, customer):
        dedupe = f"{event}:{entity_id}:{email}:{dedupe_suffix}"[:150]
        stmt = insert(Notification).values(
            id=uuid.uuid4(), event=event, channel="email", recipient=email, customer_id=customer.id,
            entity_type=entity_type, entity_id=entity_id, subject=subject[:200], body=body,
            status="pending_approval" if tpl.requires_approval else "queued", attempts=0,
            next_attempt_at=_now(), dedupe_key=dedupe, created_at=_now(),
            created_by_id=actor.user_id if actor else None, delivery_confirmed=False,
        ).on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(Notification.id)
        queued += len(db.execute(stmt).all())
    return queued


def enqueue_direct(db: Session, event: str, recipient: str, subject: str, body: str, dedupe_key: str | None,
                   customer_id: uuid.UUID | None = None, actor: audit.Actor | None = None) -> None:
    db.add(Notification(event=event, channel="email", recipient=recipient, customer_id=customer_id, subject=subject[:200],
                        body=body, status="queued", attempts=0, next_attempt_at=_now(), dedupe_key=dedupe_key,
                        created_at=_now(), created_by_id=actor.user_id if actor else None))


def approve(db: Session, notification_id: uuid.UUID, actor: audit.Actor) -> Notification:
    n = db.get(Notification, notification_id)
    if n is None:
        raise NotFound("Notification")
    if n.status != "pending_approval":
        raise Conflict("Only notifications awaiting approval can be approved")
    n.status, n.approved_by_id, n.next_attempt_at = "queued", actor.user_id, _now()
    audit.record(db, actor, "notification.approved", "notification", n.id, f"Approved {n.event} to {n.recipient}")
    db.commit()
    return n


def cancel(db: Session, notification_id: uuid.UUID, actor: audit.Actor) -> Notification:
    n = db.get(Notification, notification_id)
    if n is None:
        raise NotFound("Notification")
    if n.status not in ("pending_approval", "queued", "failed"):
        raise Conflict("This notification can no longer be cancelled")
    n.status = "cancelled"
    audit.record(db, actor, "notification.cancelled", "notification", n.id, f"Cancelled {n.event}")
    db.commit()
    return n


def process_queue(db: Session, limit: int = 50) -> dict:
    """Send due notifications. Safe to run concurrently (SKIP LOCKED) and idempotent per row."""
    provider = get_provider()
    rows = db.execute(
        select(Notification).where(Notification.status == "queued", Notification.next_attempt_at <= _now())
        .order_by(Notification.created_at).limit(limit).with_for_update(skip_locked=True)
    ).scalars().all()
    stats = {"accepted": 0, "failed": 0, "logged_only": 0, "suppressed": 0}
    for n in rows:
        n.attempts += 1
        res = provider.send(n.recipient, n.subject, n.body)
        n.provider = res.provider
        db.add(NotificationDeliveryLog(notification_id=n.id, attempt=n.attempts, outcome=res.outcome, detail=res.detail, at=_now()))
        if res.outcome == "accepted":
            n.status, n.sent_at, n.provider_message_id, n.last_error = "sent", _now(), res.provider_message_id, None
        elif res.outcome == "logged_only":
            n.status, n.sent_at, n.provider_message_id = "logged_only", _now(), res.provider_message_id
        elif res.outcome == "suppressed":
            n.status = "suppressed"
        else:
            n.last_error = res.detail
            if n.attempts >= MAX_ATTEMPTS:
                n.status = "failed"
            else:
                n.next_attempt_at = _now() + timedelta(minutes=2 ** n.attempts)
        stats[res.outcome] = stats.get(res.outcome, 0) + 1
    db.commit()
    return stats
