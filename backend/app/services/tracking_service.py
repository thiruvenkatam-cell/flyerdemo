"""Shipment tracking events, status transitions and exception detection.

Rules:
* Events are append-only; history is never overwritten.
* Duplicate events (same carrier event id, or same status/time/location/source) are ignored.
* An older event never regresses the current status (out-of-order carrier data).
* Terminal statuses (delivered, returned, cancelled) can only be left with an explicit override.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.models import Customer, Shipment, ShipmentEvent, ShipmentException, ShipmentStatusDef
from app.services import audit, notification_service, settings_service
from app.services.audit import Actor

CUSTOMS_STATUS_MAP = {
    "customs_clearance_required": "documents_pending",
    "customs_hold": "hold",
    "customs_cleared": "cleared",
}
EXCEPTION_ON_STATUS = {
    "customs_hold": ("customs_hold", "high", "Shipment placed on customs hold"),
    "delivery_attempted": ("failed_delivery", "medium", "Delivery attempt failed"),
    "delivery_exception": ("failed_delivery", "high", "Delivery exception reported"),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def dedupe_key(status_code: str | None, event_time: datetime, location: str | None, source: str,
               external_event_id: str | None, integration_code: str | None, note: str | None = None) -> str:
    if external_event_id:
        raw = f"ext|{integration_code or ''}|{external_event_id}"
    else:
        raw = f"{status_code or ''}|{event_time.astimezone(timezone.utc).isoformat(timespec='seconds')}|" \
              f"{(location or '').strip().lower()}|{source}|{(note or '').strip().lower()[:100] if not status_code else ''}"
    return hashlib.sha256(raw.encode()).hexdigest()


def statuses(db: Session) -> dict[str, ShipmentStatusDef]:
    return {s.code: s for s in db.execute(select(ShipmentStatusDef)).scalars()}


def open_exception(db: Session, shipment: Shipment, kind: str, severity: str, detail: str, source: str = "system") -> bool:
    """Create an exception unless one of the same kind is already open. Returns True if created."""
    stmt = insert(ShipmentException).values(
        id=uuid.uuid4(), shipment_id=shipment.id, kind=kind, severity=severity, status="open", detail=detail,
        source=source, detected_at=_now(), created_at=_now(), updated_at=_now(),
    ).on_conflict_do_nothing(index_elements=["shipment_id", "kind"],
                             index_where=text("status in ('open','in_progress')")).returning(ShipmentException.id)
    return bool(db.execute(stmt).all())


def auto_resolve(db: Session, shipment_id: uuid.UUID, kinds: list[str], note: str) -> None:
    for ex in db.execute(select(ShipmentException).where(ShipmentException.shipment_id == shipment_id,
                                                         ShipmentException.kind.in_(kinds),
                                                         ShipmentException.status.in_(["open", "in_progress"]))).scalars():
        ex.status, ex.resolved_at, ex.resolution_note = "resolved", _now(), note


def record_event(
    db: Session,
    actor: Actor,
    shipment: Shipment,
    *,
    status_code: str | None,
    event_time: datetime | None = None,
    location: str | None = None,
    source: str = "manual",
    customer_message: str | None = None,
    internal_note: str | None = None,
    customer_visible: bool = True,
    external_event_id: str | None = None,
    external_status_code: str | None = None,
    integration_code: str | None = None,
    evidence_document_id: uuid.UUID | None = None,
    force: bool = False,
    allow_delivered: bool = False,
) -> tuple[ShipmentEvent | None, bool]:
    """Returns (event, created). created=False means duplicate (idempotent no-op)."""
    defs = statuses(db)
    now = _now()
    event_time = event_time or now
    if event_time.tzinfo is None:
        raise ValidationFailed("event_time must include a timezone")
    if event_time > now + timedelta(minutes=10):
        raise ValidationFailed("Event time cannot be in the future")
    if status_code is not None:
        sd = defs.get(status_code)
        if sd is None or not sd.is_active:
            raise ValidationFailed(f"Unknown or inactive status '{status_code}'")
        if status_code == "delivered" and source == "manual" and not allow_delivered:
            raise ValidationFailed("Record deliveries through the proof-of-delivery form so recipient details are captured")
    elif not (internal_note or customer_message):
        raise ValidationFailed("A note is required for non-status events")

    key = dedupe_key(status_code, event_time, location, source, external_event_id, integration_code,
                     internal_note or customer_message)
    existing = db.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == shipment.id,
                                                      ShipmentEvent.dedupe_key == key)).scalar_one_or_none()
    if existing:
        return existing, False

    current_def = defs.get(shipment.current_status)
    # Latest status event time determines whether this event changes the current status.
    latest_status_time = db.execute(select(func.max(ShipmentEvent.event_time)).where(
        ShipmentEvent.shipment_id == shipment.id, ShipmentEvent.status_code.is_not(None))).scalar_one_or_none()
    changes_status = status_code is not None and (latest_status_time is None or event_time >= latest_status_time)

    if changes_status and current_def and current_def.is_terminal and status_code != shipment.current_status:
        if source != "manual":
            # Carrier reports movement after a terminal status: keep history, flag conflict, don't change status.
            changes_status = False
            open_exception(db, shipment, "conflicting_events", "high",
                           f"{source} reported '{status_code}' after terminal status '{shipment.current_status}'", source)
        elif not force:
            raise Conflict(f"Shipment is {current_def.label}. Use override (with a note) to change a final status.")
        elif not actor.has("shipments.manage") or not internal_note:
            raise ValidationFailed("Overriding a final status requires shipments.manage and an internal note")

    ev = ShipmentEvent(
        shipment_id=shipment.id, status_code=status_code, event_type="status" if status_code else "note",
        event_time=event_time, recorded_at=now, location=location, source=source, actor_user_id=actor.user_id,
        integration_code=integration_code, external_event_id=external_event_id, external_status_code=external_status_code,
        customer_message=customer_message, internal_note=internal_note,
        customer_visible=customer_visible and (defs[status_code].customer_visible if status_code else bool(customer_message)),
        evidence_document_id=evidence_document_id, dedupe_key=key,
    )
    db.add(ev)
    shipment.last_event_at = max(shipment.last_event_at or event_time, event_time)
    auto_resolve(db, shipment.id, ["stale_tracking"], "New tracking event received")

    if changes_status and status_code != shipment.current_status:
        old = shipment.current_status
        shipment.current_status = status_code
        shipment.status_updated_at = now
        if status_code in CUSTOMS_STATUS_MAP:
            shipment.customs_status = CUSTOMS_STATUS_MAP[status_code]
            from app.models import CustomsRecord

            cr = db.execute(select(CustomsRecord).where(CustomsRecord.shipment_id == shipment.id)).scalar_one_or_none()
            if cr:
                cr.status = CUSTOMS_STATUS_MAP[status_code]
                if status_code == "customs_cleared":
                    cr.cleared_at = event_time
        if status_code == "customs_cleared":
            auto_resolve(db, shipment.id, ["customs_hold"], "Customs cleared")
        if status_code == "delivered":
            shipment.actual_delivery_at = event_time
            auto_resolve(db, shipment.id, ["failed_delivery", "eta_exceeded", "stale_tracking"], "Delivered")
        if status_code in EXCEPTION_ON_STATUS:
            kind, sev, msg = EXCEPTION_ON_STATUS[status_code]
            open_exception(db, shipment, kind, sev, f"{msg}{': ' + internal_note if internal_note else ''}", source)
        sd = defs[status_code]
        if sd.notify_event:
            cust = db.get(Customer, shipment.customer_id)
            notification_service.enqueue_event(
                db, sd.notify_event, cust,
                {"shipment_ref": shipment.reference, "tracking_number": shipment.tracking_number, "status": sd.customer_label,
                 "location": location or "", "destination": f"{shipment.destination_city}, {shipment.destination_country}"},
                "shipment", shipment.id, status_code, actor)
        audit.record(db, actor, "shipment.status_changed", "shipment", shipment.id,
                     f"{shipment.reference}: {old} → {status_code} ({source})", before={"status": old},
                     after={"status": status_code, "event_time": event_time})
    else:
        audit.record(db, actor, "shipment.event_recorded", "shipment", shipment.id,
                     f"{shipment.reference}: event {status_code or 'note'} ({source})")
    db.flush()
    return ev, True


def scan_exceptions(db: Session) -> dict:
    """Detect stale tracking, ETA breaches and missing carrier references. Idempotent."""
    defs = statuses(db)
    terminal = [c for c, d in defs.items() if d.is_terminal]
    pre = [c for c, d in defs.items() if d.category == "pre_transit"]
    stale_hours = int(settings_service.get_setting(db, "stale_tracking_hours"))
    cutoff = _now() - timedelta(hours=stale_hours)
    created = {"stale_tracking": 0, "eta_exceeded": 0, "missing_carrier_reference": 0}
    active = select(Shipment).where(Shipment.current_status.notin_(terminal))
    for s in db.execute(active.where(Shipment.current_status.notin_(pre),
                                     func.coalesce(Shipment.last_event_at, Shipment.created_at) < cutoff)).scalars():
        created["stale_tracking"] += open_exception(db, s, "stale_tracking", "medium",
                                                    f"No tracking update for more than {stale_hours} hours")
    for s in db.execute(active.where(Shipment.estimated_delivery_to < date.today())).scalars():
        if open_exception(db, s, "eta_exceeded", "medium", f"Estimated delivery date {s.estimated_delivery_to} has passed"):
            created["eta_exceeded"] += 1
            cust = db.get(Customer, s.customer_id)
            notification_service.enqueue_event(db, "delivery_estimate_exceeded", cust,
                                               {"shipment_ref": s.reference, "tracking_number": s.tracking_number},
                                               "shipment", s.id, str(s.estimated_delivery_to))
    for s in db.execute(active.where(Shipment.current_status.notin_(pre), Shipment.carrier_id.is_not(None),
                                     Shipment.carrier_tracking_number.is_(None))).scalars():
        created["missing_carrier_reference"] += open_exception(db, s, "missing_carrier_reference", "low",
                                                               "Shipment is moving but has no carrier tracking number")
    db.commit()
    return created


def eta_window(service_min: int | None, service_max: int | None, start: date) -> tuple[date | None, date | None]:
    """Business-day estimate (Mon–Fri). An estimate only — never a guarantee."""
    if not service_min or not service_max:
        return None, None

    def add_bd(d: date, n: int) -> date:
        while n > 0:
            d += timedelta(days=1)
            if d.weekday() < 5:
                n -= 1
        return d

    return add_bd(start, service_min), add_bd(start, service_max)


_ = and_
