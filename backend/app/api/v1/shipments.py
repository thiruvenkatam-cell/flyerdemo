"""Shipments, tracking events, exceptions, customs, document requests, costs."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, get_or_404, like, page_params, paginate
from app.core.db import get_db
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import (Carrier, Claim, Customer, CustomsRecord, DeliveryRecord, Document, DocumentRequest, Invoice, InvoiceItem,
                        PickupTask, Service, Shipment, ShipmentCost, ShipmentEvent, ShipmentException, ShipmentStatusDef,
                        ShippingTerm, SupportTicket, User)
from app.schemas.common import CurrencyCode
from app.services import audit, document_service, finance_service, notification_service, tracking_service
from app.services.audit import Actor

router = APIRouter(tags=["shipments"])


class ShipmentPatch(BaseModel):
    version: int
    carrier_id: uuid.UUID | None = None
    carrier_tracking_number: str | None = Field(default=None, max_length=60)
    partner_reference: str | None = Field(default=None, max_length=60)
    estimated_delivery_from: date | None = None
    estimated_delivery_to: date | None = None
    delivery_agent_id: uuid.UUID | None = None
    chargeable_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=3)
    internal_notes: str | None = Field(default=None, max_length=5000)


class EventIn(BaseModel):
    status_code: str | None = Field(default=None, max_length=40)
    event_time: datetime | None = None
    location: str | None = Field(default=None, max_length=150)
    customer_message: str | None = Field(default=None, max_length=500)
    internal_note: str | None = Field(default=None, max_length=2000)
    customer_visible: bool = True
    evidence_document_id: uuid.UUID | None = None
    force: bool = False


class ExceptionIn(BaseModel):
    shipment_id: uuid.UUID
    kind: Literal["stale_tracking", "carrier_api_failure", "eta_exceeded", "customs_hold", "failed_delivery",
                  "missing_carrier_reference", "conflicting_events", "damage", "other"]
    severity: Literal["low", "medium", "high"] = "medium"
    detail: str = Field(min_length=3, max_length=2000)
    assigned_to_id: uuid.UUID | None = None


class ExceptionPatch(BaseModel):
    status: Literal["open", "in_progress", "resolved", "dismissed"] | None = None
    assigned_to_id: uuid.UUID | None = None
    severity: Literal["low", "medium", "high"] | None = None
    resolution_note: str | None = Field(default=None, max_length=2000)


class CustomsPatch(BaseModel):
    version: int
    status: Literal["not_required", "documents_pending", "documents_submitted", "info_requested", "under_review", "hold",
                    "cleared", "rejected"] | None = None
    broker_name: str | None = Field(default=None, max_length=150)
    broker_reference: str | None = Field(default=None, max_length=60)
    estimated_duties: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    estimated_taxes: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    estimate_currency: CurrencyCode | None = None
    estimate_source: str | None = Field(default=None, max_length=150)
    assessed_duties: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    assessed_taxes: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    assessed_currency: CurrencyCode | None = None
    assessment_source: str | None = Field(default=None, max_length=150)
    duties_collected_by: Literal["courier", "authority", "partner", "consignee_direct"] | None = None
    hold_reason: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=5000)


class DocRequestIn(BaseModel):
    document_type_code: str = Field(max_length=40)
    message: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    notify_customer: bool = True


class CostIn(BaseModel):
    cost_type: Literal["carrier", "pickup", "partner", "handling", "surcharge", "refund", "claim_compensation", "other"]
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    currency: CurrencyCode
    vendor_carrier_id: uuid.UUID | None = None
    vendor_reference: str | None = Field(default=None, max_length=100)
    incurred_on: date
    is_estimate: bool = False
    notes: str | None = Field(default=None, max_length=2000)


CUSTOMS_EVENT = {"hold": "customs_hold", "cleared": "customs_cleared", "documents_pending": "customs_clearance_required"}


def _names(db: Session) -> dict:
    return dict(db.execute(select(User.id, User.full_name)).all())


def shipment_row(s: Shipment, cust_names: dict, status_defs: dict) -> dict:
    sd = status_defs.get(s.current_status)
    return {"id": s.id, "reference": s.reference, "tracking_number": s.tracking_number, "customer_id": s.customer_id,
            "customer_name": cust_names.get(s.customer_id), "origin": f"{s.origin_city}, {s.origin_country}",
            "destination": f"{s.destination_city}, {s.destination_country}", "destination_country": s.destination_country,
            "current_status": s.current_status, "status_label": sd.label if sd else s.current_status,
            "status_category": sd.category if sd else None, "customs_status": s.customs_status, "carrier_id": s.carrier_id,
            "carrier_tracking_number": s.carrier_tracking_number, "package_count": s.package_count,
            "actual_weight_kg": s.actual_weight_kg, "estimated_delivery_to": s.estimated_delivery_to,
            "last_event_at": s.last_event_at, "created_at": s.created_at, "actual_delivery_at": s.actual_delivery_at}


@router.get("/shipments")
def list_shipments(q: str | None = Query(None, max_length=100), status: str | None = None, category: str | None = None,
                   customer_id: uuid.UUID | None = None, destination_country: str | None = Query(None, max_length=2),
                   destination_city: str | None = Query(None, max_length=100), carrier_id: uuid.UUID | None = None,
                   overdue: bool = False, created_from: date | None = None, created_to: date | None = None,
                   p: PageParams = Depends(page_params), actor: Actor = Depends(require("shipments.view")), db: Session = Depends(get_db)):
    defs = tracking_service.statuses(db)
    stmt = select(Shipment).join(Customer, Customer.id == Shipment.customer_id)
    if q:
        stmt = stmt.where(or_(Shipment.reference.ilike(like(q)), Shipment.tracking_number.ilike(like(q)),
                              Shipment.carrier_tracking_number.ilike(like(q)), Customer.display_name.ilike(like(q)),
                              Shipment.destination_city.ilike(like(q))))
    if status:
        stmt = stmt.where(Shipment.current_status.in_(status.split(",")))
    if category:
        stmt = stmt.where(Shipment.current_status.in_([c for c, d in defs.items() if d.category in category.split(",")]))
    if customer_id:
        stmt = stmt.where(Shipment.customer_id == customer_id)
    if destination_country:
        stmt = stmt.where(Shipment.destination_country == destination_country.upper())
    if destination_city:
        stmt = stmt.where(Shipment.destination_city.ilike(like(destination_city)))
    if carrier_id:
        stmt = stmt.where(Shipment.carrier_id == carrier_id)
    if overdue:
        stmt = stmt.where(Shipment.estimated_delivery_to < date.today(),
                          Shipment.current_status.notin_([c for c, d in defs.items() if d.is_terminal]))
    if created_from:
        stmt = stmt.where(Shipment.created_at >= created_from)
    if created_to:
        stmt = stmt.where(func.date(Shipment.created_at) <= created_to)
    stmt = apply_sort(stmt, Shipment, p.sort, {"created_at", "reference", "current_status", "estimated_delivery_to", "last_event_at"},
                      Shipment.created_at.desc())
    names = dict(db.execute(select(Customer.id, Customer.display_name)).all())
    return paginate(db, stmt, p, lambda s: shipment_row(s, names, defs))


@router.get("/shipments/{sid}")
def get_shipment(sid: uuid.UUID, actor: Actor = Depends(require("shipments.view")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, sid, "Shipment")
    defs = tracking_service.statuses(db)
    names = _names(db)
    d = {c.key: getattr(s, c.key) for c in Shipment.__table__.columns}
    cust = db.get(Customer, s.customer_id)
    d["customer"] = {"id": cust.id, "code": cust.code, "name": cust.display_name}
    d["service_name"] = (db.get(Service, s.service_id) or Service(name="")).name
    term = db.get(ShippingTerm, s.shipping_term_id) if s.shipping_term_id else None
    d["shipping_term"] = {"code": term.code, "name": term.name, "duties_payer": term.duties_payer, "taxes_payer": term.taxes_payer} if term else None
    car = db.get(Carrier, s.carrier_id) if s.carrier_id else None
    d["carrier"] = {"id": car.id, "name": car.name, "adapter": car.adapter} if car else None
    d["status_label"] = defs[s.current_status].label
    d["is_terminal"] = defs[s.current_status].is_terminal
    d["delivery_agent_name"] = names.get(s.delivery_agent_id)
    d["packages"] = [{"piece_number": p.piece_number, "length_cm": p.length_cm, "width_cm": p.width_cm, "height_cm": p.height_cm,
                      "weight_kg": p.weight_kg, "description": p.description, "condition_note": p.condition_note} for p in s.packages]
    d["pickups"] = [{"id": t.id, "reference": t.reference, "scheduled_date": t.scheduled_date, "status": t.status,
                     "assigned_user_name": names.get(t.assigned_user_id), "failure_reason": t.failure_reason}
                    for t in db.execute(select(PickupTask).where(PickupTask.shipment_id == s.id).order_by(PickupTask.created_at)).scalars()]
    d["delivery_attempts"] = [{"id": r.id, "attempted_at": r.attempted_at, "result": r.result, "recipient_name": r.recipient_name,
                               "failure_reason": r.failure_reason, "notes": r.notes, "recorded_by_name": names.get(r.recorded_by_id),
                               "signature_document_id": r.signature_document_id, "photo_document_id": r.photo_document_id}
                              for r in db.execute(select(DeliveryRecord).where(DeliveryRecord.shipment_id == s.id)
                                                  .order_by(DeliveryRecord.attempted_at)).scalars()]
    d["exceptions"] = [{"id": e.id, "kind": e.kind, "severity": e.severity, "status": e.status, "detail": e.detail,
                        "detected_at": e.detected_at, "assigned_to_name": names.get(e.assigned_to_id)}
                       for e in db.execute(select(ShipmentException).where(ShipmentException.shipment_id == s.id)
                                           .order_by(ShipmentException.detected_at.desc())).scalars()]
    cr = db.execute(select(CustomsRecord).where(CustomsRecord.shipment_id == s.id)).scalar_one_or_none()
    d["customs"] = {c.key: getattr(cr, c.key) for c in CustomsRecord.__table__.columns} if cr else None
    d["claims"] = [{"id": c.id, "reference": c.reference, "status": c.status} for c in
                   db.execute(select(Claim).where(Claim.shipment_id == s.id)).scalars()] if actor.has("claims.view") else None
    d["tickets"] = [{"id": t.id, "reference": t.reference, "subject": t.subject, "status": t.status} for t in
                    db.execute(select(SupportTicket).where(SupportTicket.shipment_id == s.id)).scalars()] if actor.has("tickets.view") else None
    if actor.has("invoices.view"):
        d["invoices"] = [{"id": i.id, "number": i.number, "status": i.status, "total": i.total, "currency": i.currency}
                         for i in db.execute(select(Invoice).join(InvoiceItem, InvoiceItem.invoice_id == Invoice.id)
                                             .where(InvoiceItem.shipment_id == s.id).distinct()).scalars()]
    else:
        d["invoices"] = None
    d["profitability"] = finance_service.shipment_profitability(db, s.id) if actor.has("costs.view") else None
    if not actor.has("shipments.manage"):
        d.pop("internal_notes", None)
    return d


@router.patch("/shipments/{sid}")
def patch_shipment(sid: uuid.UUID, body: ShipmentPatch, actor: Actor = Depends(require("shipments.manage")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, sid, "Shipment")
    if s.version != body.version:
        raise Conflict("Shipment changed by someone else. Reload and try again.", code="stale_record")
    before = audit.snapshot(s)
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    if data.get("estimated_delivery_from") and data.get("estimated_delivery_to") and data["estimated_delivery_from"] > data["estimated_delivery_to"]:
        raise ValidationFailed("Estimated delivery start must be before the end")
    for k, v in data.items():
        setattr(s, k, v)
    if data.get("carrier_tracking_number"):
        tracking_service.auto_resolve(db, s.id, ["missing_carrier_reference"], "Carrier tracking number added")
    db.flush()
    b, a = audit.diff(before, audit.snapshot(s))
    audit.record(db, actor, "shipment.updated", "shipment", s.id, f"{s.reference} updated", before=b, after=a)
    db.commit()
    return {"id": s.id, "version": s.version}


@router.get("/shipments/{sid}/events")
def events(sid: uuid.UUID, actor: Actor = Depends(require("shipments.view")), db: Session = Depends(get_db)):
    get_or_404(db, Shipment, sid, "Shipment")
    names = _names(db)
    defs = tracking_service.statuses(db)
    rows = db.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == sid)
                      .order_by(ShipmentEvent.event_time.desc(), ShipmentEvent.recorded_at.desc())).scalars()
    return [{"id": e.id, "status_code": e.status_code, "status_label": defs[e.status_code].label if e.status_code else None,
             "event_type": e.event_type, "event_time": e.event_time, "recorded_at": e.recorded_at, "location": e.location,
             "source": e.source, "actor_name": names.get(e.actor_user_id), "integration_code": e.integration_code,
             "external_event_id": e.external_event_id, "customer_message": e.customer_message, "internal_note": e.internal_note,
             "customer_visible": e.customer_visible, "evidence_document_id": e.evidence_document_id} for e in rows]


@router.post("/shipments/{sid}/events", status_code=201)
def add_event(sid: uuid.UUID, body: EventIn, actor: Actor = Depends(require("shipments.update_status")), db: Session = Depends(get_db)):
    s = db.execute(select(Shipment).where(Shipment.id == sid).with_for_update()).scalar_one_or_none()
    if s is None:
        raise NotFound("Shipment")
    ev, created = tracking_service.record_event(
        db, actor, s, status_code=body.status_code, event_time=body.event_time, location=body.location, source="manual",
        customer_message=body.customer_message, internal_note=body.internal_note, customer_visible=body.customer_visible,
        evidence_document_id=body.evidence_document_id, force=body.force)
    db.commit()
    return {"id": ev.id, "created": created, "current_status": s.current_status}


@router.post("/shipments/{sid}/close")
def close(sid: uuid.UUID, actor: Actor = Depends(require("shipments.manage")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, sid, "Shipment")
    sd = db.get(ShipmentStatusDef, s.current_status)
    if not sd.is_terminal:
        raise Conflict("Only delivered, returned or cancelled shipments can be closed")
    open_claims = db.scalar(select(func.count()).where(Claim.shipment_id == s.id, Claim.status.notin_(["closed", "rejected", "withdrawn", "paid"])))
    if open_claims:
        raise Conflict("Resolve open claims before closing the shipment")
    s.closed_at = datetime.now(timezone.utc)
    audit.record(db, actor, "shipment.closed", "shipment", s.id, f"{s.reference} closed")
    db.commit()
    return {"closed_at": s.closed_at}


@router.get("/shipments/{sid}/audit")
def shipment_audit(sid: uuid.UUID, actor: Actor = Depends(require("audit.view")), db: Session = Depends(get_db)):
    from app.models import AuditLog

    rows = db.execute(select(AuditLog).where(AuditLog.entity_type == "shipment", AuditLog.entity_id == str(sid))
                      .order_by(AuditLog.at.desc()).limit(200)).scalars()
    return [{"at": r.at, "actor": r.actor_label, "action": r.action, "summary": r.summary, "before": r.before, "after": r.after} for r in rows]


# ---------------- Exceptions ----------------

@router.get("/exceptions")
def list_exceptions(status: str | None = "open,in_progress", kind: str | None = None, assigned_to_id: uuid.UUID | None = None,
                    p: PageParams = Depends(page_params), actor: Actor = Depends(require("exceptions.view")), db: Session = Depends(get_db)):
    stmt = select(ShipmentException)
    if status:
        stmt = stmt.where(ShipmentException.status.in_(status.split(",")))
    if kind:
        stmt = stmt.where(ShipmentException.kind.in_(kind.split(",")))
    if assigned_to_id:
        stmt = stmt.where(ShipmentException.assigned_to_id == assigned_to_id)
    stmt = apply_sort(stmt, ShipmentException, p.sort, {"detected_at", "severity", "kind"}, ShipmentException.detected_at.desc())
    names = _names(db)
    refs = dict(db.execute(select(Shipment.id, Shipment.reference)).all())

    def out(e: ShipmentException) -> dict:
        d = {c.key: getattr(e, c.key) for c in ShipmentException.__table__.columns}
        d["shipment_reference"] = refs.get(e.shipment_id)
        d["assigned_to_name"] = names.get(e.assigned_to_id)
        return d

    return paginate(db, stmt, p, out)


@router.post("/exceptions", status_code=201)
def create_exception(body: ExceptionIn, actor: Actor = Depends(require("exceptions.manage")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, body.shipment_id, "Shipment")
    created = tracking_service.open_exception(db, s, body.kind, body.severity, body.detail, source="manual")
    if not created:
        raise Conflict("An open exception of this kind already exists for the shipment")
    db.flush()
    ex = db.execute(select(ShipmentException).where(ShipmentException.shipment_id == s.id, ShipmentException.kind == body.kind,
                                                    ShipmentException.status == "open")).scalar_one()
    ex.assigned_to_id = body.assigned_to_id
    audit.record(db, actor, "exception.created", "shipment", s.id, f"{body.kind}: {body.detail[:100]}")
    db.commit()
    return {"id": ex.id}


@router.patch("/exceptions/{eid}")
def update_exception(eid: uuid.UUID, body: ExceptionPatch, actor: Actor = Depends(require("exceptions.manage")), db: Session = Depends(get_db)):
    ex = get_or_404(db, ShipmentException, eid, "Exception")
    before = audit.snapshot(ex)
    data = body.model_dump(exclude_unset=True)
    if data.get("status") in ("resolved", "dismissed"):
        if not (data.get("resolution_note") or ex.resolution_note):
            raise ValidationFailed("A resolution note is required")
        ex.resolved_at, ex.resolved_by_id = datetime.now(timezone.utc), actor.id
    for k, v in data.items():
        setattr(ex, k, v)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(ex))
    audit.record(db, actor, "exception.updated", "shipment", ex.shipment_id, f"Exception {ex.kind} → {ex.status}", before=b, after=a)
    db.commit()
    return {"id": ex.id, "status": ex.status}


@router.post("/exceptions/scan")
def scan(actor: Actor = Depends(require("exceptions.manage")), db: Session = Depends(get_db)):
    return tracking_service.scan_exceptions(db)


# ---------------- Customs ----------------

@router.get("/customs")
def customs_queue(status: str | None = "documents_pending,documents_submitted,info_requested,under_review,hold,rejected",
                  p: PageParams = Depends(page_params), actor: Actor = Depends(require("customs.view")), db: Session = Depends(get_db)):
    stmt = select(CustomsRecord).join(Shipment, Shipment.id == CustomsRecord.shipment_id)
    if status:
        stmt = stmt.where(CustomsRecord.status.in_(status.split(",")))
    stmt = stmt.order_by(CustomsRecord.updated_at.desc())
    ships = {s.id: s for s in db.execute(select(Shipment).where(Shipment.id.in_(select(CustomsRecord.shipment_id)))).scalars()}
    cust = dict(db.execute(select(Customer.id, Customer.display_name)).all())

    def out(c: CustomsRecord) -> dict:
        s = ships.get(c.shipment_id)
        open_reqs = db.scalar(select(func.count()).where(DocumentRequest.shipment_id == c.shipment_id, DocumentRequest.status == "open"))
        return {"shipment_id": c.shipment_id, "shipment_reference": s.reference if s else None,
                "customer_name": cust.get(s.customer_id) if s else None,
                "destination": f"{s.destination_city}, {s.destination_country}" if s else None, "status": c.status,
                "hold_reason": c.hold_reason, "open_document_requests": open_reqs, "updated_at": c.updated_at}

    return paginate(db, stmt, p, out)


@router.get("/shipments/{sid}/customs")
def get_customs(sid: uuid.UUID, actor: Actor = Depends(require("customs.view")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, sid, "Shipment")
    cr = db.execute(select(CustomsRecord).where(CustomsRecord.shipment_id == sid)).scalar_one_or_none()
    return {"record": {c.key: getattr(cr, c.key) for c in CustomsRecord.__table__.columns} if cr else None,
            "checklist": document_service.checklist(db, s),
            "requests": [{c.key: getattr(r, c.key) for c in DocumentRequest.__table__.columns}
                         for r in db.execute(select(DocumentRequest).where(DocumentRequest.shipment_id == sid)
                                             .order_by(DocumentRequest.created_at.desc())).scalars()]}


@router.patch("/shipments/{sid}/customs")
def patch_customs(sid: uuid.UUID, body: CustomsPatch, actor: Actor = Depends(require("customs.manage")), db: Session = Depends(get_db)):
    s = db.execute(select(Shipment).where(Shipment.id == sid).with_for_update()).scalar_one_or_none()
    if s is None:
        raise NotFound("Shipment")
    cr = db.execute(select(CustomsRecord).where(CustomsRecord.shipment_id == sid)).scalar_one_or_none()
    if cr is None:
        cr = CustomsRecord(shipment_id=sid, status="documents_pending")
        db.add(cr)
        db.flush()
    elif cr.version != body.version:
        raise Conflict("Customs record changed by someone else. Reload and try again.", code="stale_record")
    before = audit.snapshot(cr)
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    now = datetime.now(timezone.utc)
    if any(k in data for k in ("estimated_duties", "estimated_taxes")):
        if not (data.get("estimate_source") or cr.estimate_source):
            raise ValidationFailed("Record the source of the duty/tax estimate")
        cr.estimate_recorded_at = now
    if any(k in data for k in ("assessed_duties", "assessed_taxes")):
        if not (data.get("assessment_source") or cr.assessment_source):
            raise ValidationFailed("Record the source of the actual assessment (e.g. customs notice number)")
        cr.assessed_at = now
    if data.get("status") == "hold" and not (data.get("hold_reason") or cr.hold_reason):
        raise ValidationFailed("A hold reason is required")
    old_status = cr.status
    for k, v in data.items():
        setattr(cr, k, v)
    s.customs_status = cr.status
    if "status" in data and data["status"] != old_status and data["status"] in CUSTOMS_EVENT:
        tracking_service.record_event(db, actor, s, status_code=CUSTOMS_EVENT[data["status"]], source="manual",
                                      internal_note=data.get("hold_reason") or data.get("notes") or f"Customs status {data['status']}")
    if data.get("status") == "cleared":
        cr.cleared_at = now
    db.flush()
    b, a = audit.diff(before, audit.snapshot(cr))
    audit.record(db, actor, "customs.updated", "shipment", sid, f"Customs {old_status} → {cr.status}", before=b, after=a)
    db.commit()
    return {c.key: getattr(cr, c.key) for c in CustomsRecord.__table__.columns}


@router.post("/shipments/{sid}/document-requests", status_code=201)
def request_document(sid: uuid.UUID, body: DocRequestIn, actor: Actor = Depends(require("documents.review")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, sid, "Shipment")
    from app.models import DocumentType

    dt = db.get(DocumentType, body.document_type_code)
    if dt is None:
        raise ValidationFailed("Unknown document type")
    r = DocumentRequest(shipment_id=sid, document_type_code=dt.code, message=body.message, due_date=body.due_date, requested_by_id=actor.id)
    db.add(r)
    db.flush()
    if s.customs_status in ("documents_pending", "not_started"):
        cr = db.execute(select(CustomsRecord).where(CustomsRecord.shipment_id == sid)).scalar_one_or_none()
        if cr and cr.status == "documents_pending":
            cr.status = "info_requested"
            s.customs_status = "info_requested"
    if body.notify_customer:
        notification_service.enqueue_event(db, "customs_documents_missing", db.get(Customer, s.customer_id),
                                           {"shipment_ref": s.reference, "tracking_number": s.tracking_number,
                                            "document": dt.name, "message": body.message or "",
                                            "due_date": body.due_date.isoformat() if body.due_date else "as soon as possible"},
                                           "document_request", r.id, "", actor)
    audit.record(db, actor, "document.requested", "shipment", sid, f"Requested {dt.code}")
    db.commit()
    return {"id": r.id}


@router.post("/document-requests/{rid}/cancel")
def cancel_request(rid: uuid.UUID, actor: Actor = Depends(require("documents.review")), db: Session = Depends(get_db)):
    r = get_or_404(db, DocumentRequest, rid, "Document request")
    if r.status != "open":
        raise Conflict("Request is not open")
    r.status = "cancelled"
    audit.record(db, actor, "document.request_cancelled", "shipment", r.shipment_id, f"Cancelled request {r.document_type_code}")
    db.commit()
    return {"status": r.status}


# ---------------- Costs ----------------

@router.get("/shipments/{sid}/costs")
def list_costs(sid: uuid.UUID, actor: Actor = Depends(require("costs.view")), db: Session = Depends(get_db)):
    get_or_404(db, Shipment, sid, "Shipment")
    rows = db.execute(select(ShipmentCost).where(ShipmentCost.shipment_id == sid).order_by(ShipmentCost.incurred_on)).scalars()
    return {"costs": [{c.key: getattr(x, c.key) for c in ShipmentCost.__table__.columns} for x in rows],
            "profitability": finance_service.shipment_profitability(db, sid)}


@router.post("/shipments/{sid}/costs", status_code=201)
def add_cost(sid: uuid.UUID, body: CostIn, actor: Actor = Depends(require("costs.manage")), db: Session = Depends(get_db)):
    get_or_404(db, Shipment, sid, "Shipment")
    c = ShipmentCost(shipment_id=sid, recorded_by_id=actor.id, **body.model_dump())
    db.add(c)
    db.flush()
    audit.record(db, actor, "cost.recorded", "shipment", sid, f"{c.cost_type} {c.amount} {c.currency}", after=audit.snapshot(c))
    db.commit()
    return {"id": c.id}


@router.delete("/shipments/{sid}/costs/{cid}")
def delete_cost(sid: uuid.UUID, cid: uuid.UUID, actor: Actor = Depends(require("costs.manage")), db: Session = Depends(get_db)):
    c = db.get(ShipmentCost, cid)
    if c is None or c.shipment_id != sid:
        raise NotFound("Cost")
    audit.record(db, actor, "cost.deleted", "shipment", sid, f"Removed {c.cost_type} {c.amount} {c.currency}", before=audit.snapshot(c))
    db.delete(c)
    db.commit()
    return {"message": "Removed"}


_ = Document
