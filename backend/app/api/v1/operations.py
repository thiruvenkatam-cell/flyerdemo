"""Pickup management, delivery / proof of delivery, and field-agent task views."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_staff_actor, require
from app.api.v1._util import PageParams, get_or_404, page_params, paginate
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.models import Customer, DeliveryRecord, Document, PickupTask, Shipment, ShipmentStatusDef, User
from app.services import audit, notification_service, tracking_service
from app.services.audit import Actor
from app.services.references import next_reference

router = APIRouter(tags=["operations"])

PICKUP_FLOW = {
    "requested": {"scheduled", "assigned", "cancelled"},
    "scheduled": {"assigned", "en_route", "collected", "failed", "cancelled"},
    "assigned": {"en_route", "collected", "failed", "cancelled", "scheduled"},
    "en_route": {"collected", "failed"},
    "failed": set(),
    "collected": set(),
    "rescheduled": set(),
    "cancelled": set(),
}
DELIVERY_RESULTS = ("delivered", "attempted", "recipient_unavailable", "address_issue", "refused", "rescheduled", "other")


class PickupIn(BaseModel):
    shipment_id: uuid.UUID
    scheduled_date: date
    window_start: time | None = None
    window_end: time | None = None
    contact_name: str | None = Field(default=None, max_length=150)
    contact_phone: str | None = Field(default=None, max_length=40)
    assigned_user_id: uuid.UUID | None = None
    assigned_partner_id: uuid.UUID | None = None
    expected_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=3)
    instructions: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _window(self):
        if self.window_start and self.window_end and self.window_start >= self.window_end:
            raise ValueError("Pickup window start must be before end")
        return self


class PickupUpdate(BaseModel):
    version: int
    status: Literal["scheduled", "assigned", "en_route", "collected", "failed", "cancelled"] | None = None
    assigned_user_id: uuid.UUID | None = None
    assigned_partner_id: uuid.UUID | None = None
    collected_package_count: int | None = Field(default=None, ge=0, le=9999)
    failure_reason: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=2000)
    event_time: datetime | None = None


class RescheduleIn(BaseModel):
    scheduled_date: date
    window_start: time | None = None
    window_end: time | None = None
    reason: str = Field(min_length=3, max_length=255)


class DeliveryIn(BaseModel):
    result: Literal["delivered", "attempted", "recipient_unavailable", "address_issue", "refused", "rescheduled", "other"]
    attempted_at: datetime | None = None
    recipient_name: str | None = Field(default=None, max_length=150)
    failure_reason: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=2000)
    carrier_reference: str | None = Field(default=None, max_length=60)
    signature_document_id: uuid.UUID | None = None
    photo_document_id: uuid.UUID | None = None
    location: str | None = Field(default=None, max_length=150)

    @model_validator(mode="after")
    def _check(self):
        if self.result == "delivered" and not self.recipient_name:
            raise ValueError("Recipient name is required for a delivered result")
        if self.result != "delivered" and not self.failure_reason:
            raise ValueError("A failure reason is required for unsuccessful attempts")
        return self


def pickup_out(t: PickupTask, names: dict, refs: dict) -> dict:
    d = {c.key: getattr(t, c.key) for c in PickupTask.__table__.columns}
    d["assigned_user_name"] = names.get(t.assigned_user_id)
    d["shipment_reference"] = refs.get(t.shipment_id)
    return d


def _field_scope(actor: Actor, t: PickupTask) -> None:
    """Field agents may only touch tasks assigned to them."""
    if actor.has("pickups.manage"):
        return
    if actor.has("tasks.field") and t.assigned_user_id == actor.id:
        return
    raise NotFound("Pickup")


@router.get("/pickups")
def list_pickups(on: date | None = None, date_from: date | None = None, date_to: date | None = None, status: str | None = None,
                 assigned_user_id: uuid.UUID | None = None, unassigned: bool = False, p: PageParams = Depends(page_params),
                 actor: Actor = Depends(require("pickups.view")), db: Session = Depends(get_db)):
    stmt = select(PickupTask)
    if on:
        stmt = stmt.where(PickupTask.scheduled_date == on)
    if date_from:
        stmt = stmt.where(PickupTask.scheduled_date >= date_from)
    if date_to:
        stmt = stmt.where(PickupTask.scheduled_date <= date_to)
    if status:
        stmt = stmt.where(PickupTask.status.in_(status.split(",")))
    if assigned_user_id:
        stmt = stmt.where(PickupTask.assigned_user_id == assigned_user_id)
    if unassigned:
        stmt = stmt.where(PickupTask.assigned_user_id.is_(None), PickupTask.assigned_partner_id.is_(None))
    stmt = stmt.order_by(PickupTask.scheduled_date, PickupTask.window_start.nulls_last(), PickupTask.id)
    names = dict(db.execute(select(User.id, User.full_name)).all())
    refs = dict(db.execute(select(Shipment.id, Shipment.reference)).all())
    return paginate(db, stmt, p, lambda t: pickup_out(t, names, refs))


@router.post("/pickups", status_code=201)
def create_pickup(body: PickupIn, actor: Actor = Depends(require("pickups.manage")), db: Session = Depends(get_db)):
    s = db.execute(select(Shipment).where(Shipment.id == body.shipment_id).with_for_update()).scalar_one_or_none()
    if s is None:
        raise NotFound("Shipment")
    sd = db.get(ShipmentStatusDef, s.current_status)
    if sd.category != "pre_transit":
        raise Conflict("Pickups can only be scheduled before the shipment is collected")
    active = db.execute(select(PickupTask).where(PickupTask.shipment_id == s.id,
                                                 PickupTask.status.in_(["requested", "scheduled", "assigned", "en_route"]))).scalars().first()
    if active:
        raise Conflict(f"Pickup {active.reference} is already active for this shipment")
    if body.scheduled_date < date.today():
        raise ValidationFailed("Pickup date cannot be in the past")
    from app.models import Booking

    b = db.get(Booking, s.booking_id)
    addr = b.pickup_address or s.sender["address"]
    t = PickupTask(reference=next_reference(db, "pickup"), shipment_id=s.id, address=addr, package_count=s.package_count,
                   status="assigned" if (body.assigned_user_id or body.assigned_partner_id) else "scheduled",
                   contact_name=body.contact_name or s.sender.get("name"), contact_phone=body.contact_phone or s.sender.get("phone"),
                   **body.model_dump(exclude={"shipment_id", "contact_name", "contact_phone"}))
    db.add(t)
    db.flush()
    tracking_service.record_event(db, actor, s, status_code="pickup_scheduled", source="system",
                                  customer_message=f"Pickup scheduled for {body.scheduled_date.isoformat()}",
                                  internal_note=f"Pickup {t.reference}")
    audit.record(db, actor, "pickup.created", "shipment", s.id, f"{t.reference} on {t.scheduled_date}")
    db.commit()
    return {"id": t.id, "reference": t.reference}


@router.get("/pickups/{pid}")
def get_pickup(pid: uuid.UUID, actor: Actor = Depends(require("pickups.view", "tasks.field", any_of=True)), db: Session = Depends(get_db)):
    t = get_or_404(db, PickupTask, pid, "Pickup")
    _field_scope(actor, t) if not actor.has("pickups.view") else None
    names = dict(db.execute(select(User.id, User.full_name)).all())
    s = db.get(Shipment, t.shipment_id)
    out = pickup_out(t, names, {s.id: s.reference})
    out["shipment"] = {"reference": s.reference, "package_count": s.package_count, "contents_description": s.contents_description,
                       "destination": f"{s.destination_city}, {s.destination_country}"}
    return out


@router.patch("/pickups/{pid}")
def update_pickup(pid: uuid.UUID, body: PickupUpdate, actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    t = db.execute(select(PickupTask).where(PickupTask.id == pid).with_for_update()).scalar_one_or_none()
    if t is None:
        raise NotFound("Pickup")
    if not (actor.has("pickups.manage") or actor.has("tasks.field")):
        raise Forbidden()
    _field_scope(actor, t)
    if t.version != body.version:
        raise Conflict("Pickup changed by someone else. Reload and try again.", code="stale_record")
    data = body.model_dump(exclude_unset=True, exclude={"version", "event_time"})
    if not actor.has("pickups.manage") and ({"assigned_user_id", "assigned_partner_id"} & set(data) or data.get("status") in ("cancelled", "scheduled", "assigned")):
        raise Forbidden("Field agents can only update progress on their own tasks")
    before = audit.snapshot(t)
    new_status = data.pop("status", None)
    for k, v in data.items():
        setattr(t, k, v)
    if ("assigned_user_id" in data or "assigned_partner_id" in data) and not new_status and t.status in ("scheduled", "requested"):
        new_status = "assigned"
    s = db.execute(select(Shipment).where(Shipment.id == t.shipment_id).with_for_update()).scalar_one()
    if new_status and new_status != t.status:
        if new_status not in PICKUP_FLOW.get(t.status, set()):
            raise Conflict(f"Cannot move pickup from {t.status} to {new_status}")
        if new_status == "failed" and not (t.failure_reason or data.get("failure_reason")):
            raise ValidationFailed("A failure reason is required")
        t.status = new_status
        when = body.event_time or datetime.now(timezone.utc)
        if new_status == "collected":
            t.completed_at = when
            if t.collected_package_count is None:
                t.collected_package_count = t.package_count
            tracking_service.record_event(db, actor, s, status_code="picked_up", event_time=when, source="manual",
                                          location=f"{t.address.get('city', '')}, {t.address.get('country_code', '')}",
                                          customer_message="Shipment collected", internal_note=f"Pickup {t.reference} collected "
                                          f"({t.collected_package_count}/{t.package_count} pcs)")
            if t.collected_package_count != t.package_count:
                tracking_service.open_exception(db, s, "other", "medium",
                                                f"Collected {t.collected_package_count} of {t.package_count} pieces at pickup")
        elif new_status == "failed":
            tracking_service.record_event(db, actor, s, status_code=None, event_time=when, source="manual",
                                          internal_note=f"Pickup {t.reference} failed: {t.failure_reason}")
    db.flush()
    b, a = audit.diff(before, audit.snapshot(t))
    audit.record(db, actor, "pickup.updated", "shipment", t.shipment_id, f"{t.reference} → {t.status}", before=b, after=a)
    db.commit()
    return {"id": t.id, "status": t.status, "version": t.version}


@router.post("/pickups/{pid}/reschedule", status_code=201)
def reschedule(pid: uuid.UUID, body: RescheduleIn, actor: Actor = Depends(require("pickups.manage")), db: Session = Depends(get_db)):
    t = db.execute(select(PickupTask).where(PickupTask.id == pid).with_for_update()).scalar_one_or_none()
    if t is None:
        raise NotFound("Pickup")
    if t.status in ("collected", "cancelled", "rescheduled"):
        raise Conflict(f"A {t.status} pickup cannot be rescheduled")
    if body.scheduled_date < date.today():
        raise ValidationFailed("Pickup date cannot be in the past")
    t.status = "rescheduled"
    t.notes = ((t.notes or "") + f"\nRescheduled: {body.reason}").strip()
    n = PickupTask(reference=next_reference(db, "pickup"), shipment_id=t.shipment_id, scheduled_date=body.scheduled_date,
                   window_start=body.window_start, window_end=body.window_end, address=t.address, contact_name=t.contact_name,
                   contact_phone=t.contact_phone, assigned_user_id=t.assigned_user_id, assigned_partner_id=t.assigned_partner_id,
                   package_count=t.package_count, expected_weight_kg=t.expected_weight_kg, instructions=t.instructions,
                   status="assigned" if t.assigned_user_id else "scheduled", rescheduled_from_id=t.id)
    db.add(n)
    db.flush()
    s = db.get(Shipment, t.shipment_id)
    tracking_service.record_event(db, actor, s, status_code=None, source="manual",
                                  customer_message=f"Pickup rescheduled to {body.scheduled_date.isoformat()}",
                                  internal_note=f"{t.reference} → {n.reference}: {body.reason}")
    audit.record(db, actor, "pickup.rescheduled", "shipment", t.shipment_id, f"{t.reference} → {n.reference} ({body.reason})")
    db.commit()
    return {"id": n.id, "reference": n.reference}


# ---------------- Delivery & POD ----------------

@router.post("/shipments/{sid}/delivery-attempts", status_code=201)
def record_delivery(sid: uuid.UUID, body: DeliveryIn, actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    s = db.execute(select(Shipment).where(Shipment.id == sid).with_for_update()).scalar_one_or_none()
    if s is None:
        raise NotFound("Shipment")
    if not actor.has("delivery.manage"):
        if not (actor.has("tasks.field") and s.delivery_agent_id == actor.id):
            raise NotFound("Shipment")
    sd = db.get(ShipmentStatusDef, s.current_status)
    if sd.is_terminal:
        raise Conflict(f"Shipment is already {sd.label}")
    for did in (body.signature_document_id, body.photo_document_id):
        if did:
            d = db.get(Document, did)
            if d is None or d.shipment_id != s.id:
                raise ValidationFailed("Evidence documents must belong to this shipment")
    when = body.attempted_at or datetime.now(timezone.utc)
    rec = DeliveryRecord(shipment_id=s.id, attempted_at=when, result=body.result, recipient_name=body.recipient_name,
                         failure_reason=body.failure_reason, notes=body.notes, carrier_reference=body.carrier_reference,
                         signature_document_id=body.signature_document_id, photo_document_id=body.photo_document_id,
                         recorded_by_id=actor.id, recorded_at=datetime.now(timezone.utc))
    db.add(rec)
    db.flush()
    if body.result == "delivered":
        tracking_service.record_event(db, actor, s, status_code="delivered", event_time=when, location=body.location, source="manual",
                                      customer_message=f"Delivered — received by {body.recipient_name}",
                                      internal_note=body.notes, evidence_document_id=body.photo_document_id or body.signature_document_id,
                                      allow_delivered=True)
    else:
        tracking_service.record_event(db, actor, s, status_code="delivery_attempted", event_time=when, location=body.location,
                                      source="manual", customer_message="Delivery attempted",
                                      internal_note=f"{body.result}: {body.failure_reason}")
    audit.record(db, actor, "delivery.recorded", "shipment", s.id, f"{s.reference}: {body.result}")
    db.commit()
    return {"id": rec.id, "current_status": s.current_status}


# ---------------- Field agent views ----------------

@router.get("/tasks/my")
def my_tasks(on: date | None = Query(None), actor: Actor = Depends(require("tasks.field", "pickups.view", any_of=True)),
             db: Session = Depends(get_db)):
    """Only the caller's own assignments — never other customers' data."""
    pickups = db.execute(select(PickupTask).where(PickupTask.assigned_user_id == actor.id,
                                                  PickupTask.status.in_(["scheduled", "assigned", "en_route"]),
                                                  *( [PickupTask.scheduled_date == on] if on else []))
                         .order_by(PickupTask.scheduled_date, PickupTask.window_start)).scalars().all()
    deliveries = db.execute(select(Shipment).where(Shipment.delivery_agent_id == actor.id,
                                                   Shipment.current_status.in_(["out_for_delivery", "delivery_attempted",
                                                                                "arrived_destination_facility", "customs_cleared"]))
                            ).scalars().all()
    return {
        "pickups": [{"id": t.id, "reference": t.reference, "scheduled_date": t.scheduled_date, "window_start": t.window_start,
                     "window_end": t.window_end, "address": t.address, "contact_name": t.contact_name,
                     "contact_phone": t.contact_phone, "package_count": t.package_count, "instructions": t.instructions,
                     "status": t.status, "version": t.version} for t in pickups],
        "deliveries": [{"id": s.id, "reference": s.reference, "consignee": {"name": s.consignee.get("name"),
                        "phone": s.consignee.get("phone"), "address": s.consignee.get("address")},
                        "package_count": s.package_count, "status": s.current_status} for s in deliveries],
    }


_ = (Customer, notification_service, DELIVERY_RESULTS)
