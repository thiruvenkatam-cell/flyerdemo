"""Bookings and conversion into operational shipments."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.security import new_tracking_number
from app.models import (Booking, BookingPackage, Customer, CustomsRecord, Lead, PickupTask, Quotation, Service, Shipment,
                        ShipmentPackage, ShipmentStatusDef, ShippingTerm)
from app.services import audit, finance_service, notification_service, settings_service, tracking_service
from app.services.audit import Actor
from app.services.references import next_reference

AMENDABLE_FIELDS = ("sender", "consignee", "pickup_address", "contents_description", "declared_value", "declared_currency",
                    "pickup_instructions", "delivery_instructions", "special_handling", "preferred_pickup_date",
                    "shipping_term_id", "duties_payer", "taxes_payer", "freight_payer", "service_id")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _apply_parties(b: Booking, data: dict) -> None:
    b.sender, b.consignee = data["sender"], data["consignee"]
    b.pickup_address = data.get("pickup_address")
    b.origin_country = b.sender["address"]["country_code"]
    b.origin_city = b.sender["address"]["city"]
    b.destination_country = b.consignee["address"]["country_code"]
    b.destination_city = b.consignee["address"]["city"]


def _apply_packages(b: Booking, packages: list[dict]) -> None:
    b.packages = [BookingPackage(**p) for p in packages]
    b.package_count = sum(p["quantity"] for p in packages)
    b.actual_weight_kg = sum((Decimal(p["weight_kg"]) * p["quantity"] for p in packages), Decimal("0"))


def _apply_term(db: Session, b: Booking, data: dict) -> None:
    if b.shipping_term_id:
        term = db.get(ShippingTerm, b.shipping_term_id)
        if term is None or not term.is_active:
            raise ValidationFailed("Unknown shipping term")
        b.duties_payer = data.get("duties_payer") or term.duties_payer
        b.taxes_payer = data.get("taxes_payer") or term.taxes_payer


def create_booking(db: Session, actor: Actor, data: dict, source: str = "staff") -> Booking:
    if data.get("idempotency_key"):
        existing = db.execute(select(Booking).where(Booking.idempotency_key == data["idempotency_key"])).scalar_one_or_none()
        if existing:
            if existing.customer_id != data["customer_id"]:
                raise Conflict("Idempotency key already used")
            return existing
    cust = db.get(Customer, data["customer_id"])
    if cust is None or cust.archived_at:
        raise ValidationFailed("Unknown or archived customer")
    svc = db.get(Service, data["service_id"])
    if svc is None or not svc.is_active:
        raise ValidationFailed("Unknown or inactive service")
    q = None
    if data.get("quotation_id"):
        q = db.execute(select(Quotation).where(Quotation.id == data["quotation_id"]).with_for_update()).scalar_one_or_none()
        if q is None or q.customer_id != cust.id:
            raise ValidationFailed("Quotation not found for this customer")
        if q.status != "accepted":
            raise Conflict("Only accepted quotations can be converted into a booking")
    b = Booking(reference=next_reference(db, "booking"), customer_id=cust.id, quotation_id=q.id if q else None,
                status="requested" if source == "portal" else "draft", source=source, service_id=svc.id,
                shipping_term_id=data.get("shipping_term_id") or (q.shipping_term_id if q else None),
                freight_payer=data.get("freight_payer") or "shipper", contents_description=data["contents_description"],
                declared_value=data["declared_value"], declared_currency=data["declared_currency"],
                preferred_pickup_date=data.get("preferred_pickup_date"), pickup_instructions=data.get("pickup_instructions"),
                delivery_instructions=data.get("delivery_instructions"), special_handling=data.get("special_handling"),
                booked_by_id=actor.user_id, requested_by_portal_user_id=actor.portal_user_id,
                idempotency_key=data.get("idempotency_key"))
    _apply_parties(b, data)
    _apply_packages(b, data["packages"])
    _apply_term(db, b, data)
    if q and (b.origin_country != q.origin_country or b.destination_country != q.destination_country):
        raise ValidationFailed("Sender/consignee countries must match the accepted quotation route")
    if data.get("terms_acknowledged"):
        b.terms_acknowledged_at = _now()
        b.terms_acknowledged_by = data.get("terms_acknowledged_by") or actor.label
    db.add(b)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise Conflict("This quotation has already been converted into a booking")
    if q:
        q.status = "converted"
    audit.record(db, actor, "booking.created", "booking", b.id, f"{b.reference} ({b.status}) for {cust.code}")
    return b


def get_locked(db: Session, booking_id: uuid.UUID) -> Booking:
    b = db.execute(select(Booking).where(Booking.id == booking_id).with_for_update()).scalar_one_or_none()
    if b is None:
        raise NotFound("Booking")
    return b


def amend(db: Session, actor: Actor, b: Booking, data: dict, version: int, reason: str) -> Booking:
    if b.version != version:
        raise Conflict("This booking was changed by someone else. Reload and try again.", code="stale_record")
    shipment = db.execute(select(Shipment).where(Shipment.booking_id == b.id)).scalar_one_or_none()
    if b.status in ("cancelled", "rejected"):
        raise Conflict(f"A {b.status} booking cannot be amended")
    if shipment is not None:
        sd = db.get(ShipmentStatusDef, shipment.current_status)
        if sd is None or sd.category != "pre_transit":
            raise Conflict("The shipment is already moving; amend the shipment record instead")
    before = audit.snapshot(b)
    for k in AMENDABLE_FIELDS:
        if k in data and data[k] is not None:
            setattr(b, k, data[k])
    if "sender" in data or "consignee" in data:
        _apply_parties(b, {"sender": data.get("sender", b.sender), "consignee": data.get("consignee", b.consignee),
                           "pickup_address": data.get("pickup_address", b.pickup_address)})
    if data.get("packages"):
        _apply_packages(b, data["packages"])
    _apply_term(db, b, data)
    db.flush()
    if shipment is not None:
        for k in ("sender", "consignee", "origin_country", "origin_city", "destination_country", "destination_city",
                  "contents_description", "declared_value", "declared_currency", "shipping_term_id", "service_id"):
            setattr(shipment, k, getattr(b, k))
        if data.get("packages"):
            shipment.package_count, shipment.actual_weight_kg = b.package_count, b.actual_weight_kg
            shipment.packages = _shipment_packages(b)
    bd, ad = audit.diff(before, audit.snapshot(b))
    audit.record(db, actor, "booking.amended", "booking", b.id, f"{b.reference} amended: {reason}", before=bd, after=ad)
    return b


def _shipment_packages(b: Booking) -> list[ShipmentPackage]:
    out, n = [], 1
    for p in b.packages:
        for _ in range(p.quantity):
            out.append(ShipmentPackage(piece_number=n, length_cm=p.length_cm, width_cm=p.width_cm, height_cm=p.height_cm,
                                       weight_kg=p.weight_kg, description=p.description))
            n += 1
    return out


def confirm(db: Session, actor: Actor, b: Booking, override_credit: bool = False) -> tuple[Booking, Shipment, list[str]]:
    """Validate, then convert the booking into an operational shipment (status Booking Confirmed)."""
    warnings: list[str] = []
    if b.status not in ("draft", "requested"):
        raise Conflict(f"A {b.status} booking cannot be confirmed")
    missing = []
    for field in ("contents_description", "declared_value", "declared_currency"):
        if getattr(b, field) in (None, ""):
            missing.append(field)
    if not b.packages:
        missing.append("packages")
    if b.origin_country != b.destination_country and not b.shipping_term_id:
        missing.append("shipping_term_id")
    if not b.terms_acknowledged_at:
        missing.append("terms_acknowledged")
    if missing:
        raise ValidationFailed("Booking is incomplete", details=[{"field": f, "message": "Required before confirmation"} for f in missing])
    cust = db.get(Customer, b.customer_id)
    if cust.status in ("inactive",) or cust.archived_at:
        raise Conflict("Customer account is inactive")
    policy = settings_service.get_setting(db, "credit_policy")
    if cust.credit_hold:
        if policy == "block" and not (override_credit and actor.has("credit.manage")):
            raise Conflict("Customer is on credit hold. A finance user must override or release the hold.", code="credit_hold")
        warnings.append("Customer is on credit hold")
    if cust.credit_limit is not None:
        exposure = finance_service.customer_outstanding(db, cust.id)
        if exposure["total_outstanding"] is not None and Decimal(exposure["total_outstanding"]) > cust.credit_limit:
            if policy == "block" and not (override_credit and actor.has("credit.manage")):
                raise Conflict("Outstanding balance exceeds the customer's credit limit", code="credit_limit")
            if policy != "none":
                warnings.append("Outstanding balance exceeds credit limit")
    if override_credit and actor.has("credit.manage") and warnings:
        audit.record(db, actor, "booking.credit_override", "booking", b.id, f"Credit override: {'; '.join(warnings)}")

    svc = db.get(Service, b.service_id)
    q = db.get(Quotation, b.quotation_id) if b.quotation_id else None
    tmin = (q.transit_days_min if q else None) or svc.default_transit_days_min
    tmax = (q.transit_days_max if q else None) or svc.default_transit_days_max
    start = b.preferred_pickup_date if b.preferred_pickup_date and b.preferred_pickup_date > date.today() else date.today()
    eta_from, eta_to = tracking_service.eta_window(tmin, tmax, start)
    now = _now()
    s = Shipment(reference=next_reference(db, "shipment"), tracking_number=new_tracking_number(), booking_id=b.id,
                 customer_id=b.customer_id, sender=b.sender, consignee=b.consignee, origin_country=b.origin_country,
                 origin_city=b.origin_city, destination_country=b.destination_country, destination_city=b.destination_city,
                 service_id=b.service_id, shipping_term_id=b.shipping_term_id, carrier_id=svc.carrier_id if svc else None,
                 contents_description=b.contents_description, declared_value=b.declared_value,
                 declared_currency=b.declared_currency, package_count=b.package_count, actual_weight_kg=b.actual_weight_kg,
                 chargeable_weight_kg=q.chargeable_weight_kg if q else None, current_status="booking_confirmed",
                 status_updated_at=now, estimated_delivery_from=eta_from, estimated_delivery_to=eta_to,
                 customs_status="documents_pending" if b.origin_country != b.destination_country else "not_required",
                 packages=_shipment_packages(b))
    db.add(s)
    db.flush()
    if b.origin_country != b.destination_country:
        db.add(CustomsRecord(shipment_id=s.id, status="documents_pending"))
    b.status, b.confirmed_at, b.confirmed_by_id = "confirmed", now, actor.user_id
    tracking_service.record_event(db, actor, s, status_code="booking_confirmed", event_time=now, source="system",
                                  customer_message="Booking confirmed", internal_note=f"Booking {b.reference} confirmed")
    if b.quotation_id and q and q.lead_id:
        db.execute(update(Lead).where(Lead.id == q.lead_id).values(status="converted", converted_at=now))
    audit.record(db, actor, "booking.confirmed", "booking", b.id, f"{b.reference} confirmed → shipment {s.reference}")
    return b, s, warnings


def cancel(db: Session, actor: Actor, b: Booking, reason: str) -> Booking:
    if b.status in ("cancelled", "rejected"):
        raise Conflict(f"Booking is already {b.status}")
    s = db.execute(select(Shipment).where(Shipment.booking_id == b.id)).scalar_one_or_none()
    if s is not None:
        sd = db.get(ShipmentStatusDef, s.current_status)
        if sd and sd.category != "pre_transit":
            raise Conflict("Shipment is already in progress and cannot be cancelled from the booking")
        tracking_service.record_event(db, actor, s, status_code="cancelled", source="manual", internal_note=reason,
                                      customer_message="Shipment cancelled")
        s.closed_at = _now()
        for t in db.execute(select(PickupTask).where(PickupTask.shipment_id == s.id,
                                                     PickupTask.status.in_(["requested", "scheduled", "assigned", "en_route"]))).scalars():
            t.status = "cancelled"
    b.status, b.cancelled_at, b.cancel_reason = "cancelled", _now(), reason
    audit.record(db, actor, "booking.cancelled", "booking", b.id, f"{b.reference} cancelled: {reason}")
    return b


def reject_request(db: Session, actor: Actor, b: Booking, reason: str) -> Booking:
    if b.status != "requested":
        raise Conflict("Only customer booking requests can be rejected")
    b.status, b.cancel_reason, b.cancelled_at = "rejected", reason, _now()
    audit.record(db, actor, "booking.rejected", "booking", b.id, f"{b.reference} request rejected: {reason}")
    return b


def notify_confirmed(db: Session, actor: Actor, b: Booking, s: Shipment) -> None:
    cust = db.get(Customer, b.customer_id)
    notification_service.enqueue_event(db, "booking_confirmed", cust, {
        "booking_ref": b.reference, "shipment_ref": s.reference, "tracking_number": s.tracking_number,
        "destination": f"{s.destination_city}, {s.destination_country}"}, "booking", b.id, "", actor)
