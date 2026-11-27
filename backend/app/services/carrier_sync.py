"""Carrier tracking synchronisation (polling). Idempotent: duplicate events are skipped by dedupe keys."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.carriers.base import CarrierError, get_adapter
from app.models import Carrier, CarrierStatusMapping, Shipment, ShipmentStatusDef
from app.services import tracking_service
from app.services.audit import Actor

SYNC_ACTOR = Actor(type="system", label="carrier-sync")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def sync_shipment(db: Session, shipment: Shipment, carrier: Carrier) -> dict:
    adapter = get_adapter(carrier.adapter)
    result = {"shipment": shipment.reference, "created": 0, "duplicates": 0, "unmapped": 0, "error": None}
    if not adapter.supports_polling or not adapter.is_configured():
        result["error"] = "integration not configured"
        return result
    if not shipment.carrier_tracking_number:
        tracking_service.open_exception(db, shipment, "missing_carrier_reference", "low", "Cannot sync: no carrier tracking number")
        result["error"] = "missing carrier tracking number"
        return result
    mappings = {m.external_code: m.status_code for m in db.execute(select(CarrierStatusMapping)
                                                                    .where(CarrierStatusMapping.carrier_id == carrier.id)).scalars()}
    try:
        events = adapter.fetch_events(shipment.carrier_tracking_number)
    except CarrierError as e:
        carrier.last_sync_error = str(e)[:500]
        carrier.consecutive_failures += 1
        tracking_service.open_exception(db, shipment, "carrier_api_failure", "medium",
                                        f"{carrier.name} tracking request failed: {str(e)[:200]}", source="carrier_api")
        result["error"] = str(e)
        return result
    for ev in sorted(events, key=lambda e: e.event_time):
        status = mappings.get(ev.external_status_code)
        if status is None:
            result["unmapped"] += 1
        _, created = tracking_service.record_event(
            db, SYNC_ACTOR, shipment, status_code=status, event_time=ev.event_time, location=ev.location, source="carrier_api",
            customer_message=ev.description if status else None,
            internal_note=None if status else f"Unmapped carrier status '{ev.external_status_code}': {ev.description or ''}",
            customer_visible=status is not None, external_event_id=ev.external_event_id,
            external_status_code=ev.external_status_code, integration_code=carrier.code)
        result["created" if created else "duplicates"] += 1
    shipment.last_carrier_sync_at = _now()
    carrier.last_sync_success_at = _now()
    carrier.consecutive_failures = 0
    carrier.last_sync_error = None
    tracking_service.auto_resolve(db, shipment.id, ["carrier_api_failure"], "Carrier sync succeeded")
    return result


def sync_due(db: Session, interval_minutes: int, limit: int = 100) -> list[dict]:
    terminal = [s.code for s in db.execute(select(ShipmentStatusDef).where(ShipmentStatusDef.is_terminal.is_(True))).scalars()]
    cutoff = _now() - timedelta(minutes=interval_minutes)
    out = []
    carriers = {c.id: c for c in db.execute(select(Carrier).where(Carrier.sync_enabled.is_(True), Carrier.is_active.is_(True))).scalars()}
    if not carriers:
        return out
    rows = db.execute(select(Shipment).where(Shipment.carrier_id.in_(list(carriers)), Shipment.current_status.notin_(terminal),
                                             (Shipment.last_carrier_sync_at.is_(None)) | (Shipment.last_carrier_sync_at < cutoff))
                      .limit(limit).with_for_update(skip_locked=True)).scalars().all()
    for s in rows:
        c = carriers[s.carrier_id]
        c.last_sync_at = _now()
        out.append(sync_shipment(db, s, c))
        db.commit()
    return out
