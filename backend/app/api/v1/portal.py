"""Customer portal API. Every query is scoped to the caller's verified customer memberships.
Records outside that scope return 404 (never 403) so their existence is not revealed."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import anonymous_actor, get_portal_actor
from app.api.v1._util import PageParams, like, page_params, paginate
from app.api.v1.bookings import BookingIn
from app.api.v1.documents import stream_document
from app.api.v1.quotations import company_info
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.core.ratelimit import enforce
from app.models import (Booking, Claim, Customer, CustomsRecord, DeliveryRecord, Document, DocumentRequest, DocumentType, Invoice,
                        Lead, PortalUser, Quotation, Service, Shipment, ShipmentEvent, ShipmentStatusDef, ShippingTerm,
                        SupportTicket, TicketMessage, User)
from app.schemas.common import CountryCode, CurrencyCode, PackageIn, Phone
from app.services import (audit, booking_service, document_service, finance_service, pdf_service, quotation_service,
                          settings_service, support_service)
from app.services.audit import Actor
from app.services.references import next_reference

router = APIRouter(prefix="/portal", tags=["portal"])
public = APIRouter(prefix="/public", tags=["public"])


def _scope(actor: Actor, customer_id: uuid.UUID | None) -> list[uuid.UUID]:
    if customer_id:
        if customer_id not in actor.customer_ids:
            raise NotFound("Account")
        return [customer_id]
    return list(actor.customer_ids)


def _shipment(db: Session, actor: Actor, sid: uuid.UUID) -> Shipment:
    s = db.get(Shipment, sid)
    if s is None or s.customer_id not in actor.customer_ids:
        raise NotFound("Shipment")
    return s


def _status_labels(db: Session) -> dict:
    return {s.code: s for s in db.execute(select(ShipmentStatusDef)).scalars()}


def _customer_events(db: Session, s: Shipment, defs: dict) -> list[dict]:
    rows = db.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == s.id, ShipmentEvent.customer_visible.is_(True))
                      .order_by(ShipmentEvent.event_time.desc())).scalars()
    return [{"time": e.event_time, "status": defs[e.status_code].customer_label if e.status_code else None,
             "message": e.customer_message, "location": e.location} for e in rows]


def portal_shipment_summary(s: Shipment, defs: dict) -> dict:
    return {"id": s.id, "reference": s.reference, "tracking_number": s.tracking_number, "customer_id": s.customer_id,
            "status": defs[s.current_status].customer_label, "status_category": defs[s.current_status].category, "status_code": s.current_status,
            "origin": f"{s.origin_city}, {s.origin_country}", "destination": f"{s.destination_city}, {s.destination_country}",
            "consignee_name": s.consignee.get("name"), "package_count": s.package_count,
            "estimated_delivery_from": s.estimated_delivery_from, "estimated_delivery_to": s.estimated_delivery_to,
            "delivered_at": s.actual_delivery_at, "created_at": s.created_at}


# ---------------- Shipments ----------------

@router.get("/shipments")
def shipments(customer_id: uuid.UUID | None = None, q: str | None = Query(None, max_length=100), active_only: bool = False,
              p: PageParams = Depends(page_params), actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    ids = _scope(actor, customer_id)
    defs = _status_labels(db)
    stmt = select(Shipment).where(Shipment.customer_id.in_(ids))
    if q:
        stmt = stmt.where(or_(Shipment.reference.ilike(like(q)), Shipment.tracking_number.ilike(like(q)), Shipment.destination_city.ilike(like(q))))
    if active_only:
        stmt = stmt.where(Shipment.current_status.notin_([c for c, d in defs.items() if d.is_terminal]))
    return paginate(db, stmt.order_by(Shipment.created_at.desc()), p, lambda s: portal_shipment_summary(s, defs))


@router.get("/shipments/{sid}")
def shipment(sid: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    s = _shipment(db, actor, sid)
    defs = _status_labels(db)
    out = portal_shipment_summary(s, defs)
    out.update({"sender": s.sender, "consignee": s.consignee, "contents_description": s.contents_description,
                "declared_value": s.declared_value, "declared_currency": s.declared_currency, "actual_weight_kg": s.actual_weight_kg,
                "service": (db.get(Service, s.service_id) or Service(name="")).name})
    term = db.get(ShippingTerm, s.shipping_term_id) if s.shipping_term_id else None
    out["shipping_term"] = {"code": term.code, "name": term.name, "wording": term.customer_wording} if term else None
    out["events"] = _customer_events(db, s, defs)
    cr = db.execute(select(CustomsRecord).where(CustomsRecord.shipment_id == s.id)).scalar_one_or_none()
    out["customs"] = {"status": cr.status,
                      "estimated_duties": cr.estimated_duties, "estimated_taxes": cr.estimated_taxes, "estimate_currency": cr.estimate_currency,
                      "estimate_note": "Estimate only — final duties and taxes are assessed by customs." if cr.estimated_duties is not None or cr.estimated_taxes is not None else None,
                      "assessed_duties": cr.assessed_duties, "assessed_taxes": cr.assessed_taxes, "assessed_currency": cr.assessed_currency,
                      } if cr else None
    out["document_requests"] = [{"id": r.id, "document_type_code": r.document_type_code,
                                 "document_type": (db.get(DocumentType, r.document_type_code) or DocumentType(name=r.document_type_code)).name,
                                 "message": r.message, "due_date": r.due_date, "status": r.status}
                                for r in db.execute(select(DocumentRequest).where(DocumentRequest.shipment_id == s.id,
                                                                                  DocumentRequest.status == "open")).scalars()]
    out["documents"] = [{"id": d.id, "document_type_code": d.document_type_code, "original_filename": d.original_filename,
                         "uploaded_at": d.uploaded_at, "review_status": d.review_status, "size_bytes": d.size_bytes}
                        for d in db.execute(select(Document).where(Document.shipment_id == s.id, Document.deleted_at.is_(None),
                                                                   Document.is_current.is_(True),
                                                                   or_(Document.customer_visible.is_(True),
                                                                       Document.uploaded_by_portal_user_id == actor.id))).scalars()]
    pod = db.execute(select(DeliveryRecord).where(DeliveryRecord.shipment_id == s.id, DeliveryRecord.result == "delivered")
                     .order_by(DeliveryRecord.attempted_at.desc())).scalars().first()
    out["proof_of_delivery"] = {"delivered_at": pod.attempted_at, "recipient_name": pod.recipient_name} if pod else None
    return out


# ---------------- Documents ----------------

@router.post("/shipments/{sid}/documents", status_code=201)
def upload(sid: uuid.UUID, file: UploadFile = File(...), document_type_code: str = Form(..., max_length=40),
           actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    _shipment(db, actor, sid)
    data = file.file.read(get_settings().upload_max_bytes + 1)
    d = document_service.upload(db, actor, filename=file.filename or "upload", data=data, document_type_code=document_type_code, shipment_id=sid)
    db.commit()
    return {"id": d.id, "original_filename": d.original_filename, "review_status": d.review_status}


@router.get("/documents/{doc_id}/download")
def download(doc_id: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    return stream_document(document_service.get_for_download(db, actor, doc_id))


@router.get("/document-types")
def doc_types(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    return [{"code": t.code, "name": t.name} for t in db.execute(select(DocumentType).where(DocumentType.customer_uploadable.is_(True),
                                                                                           DocumentType.is_active.is_(True))).scalars()]


# ---------------- Quotations ----------------

PORTAL_QUOTE_STATUSES = ("sent", "accepted", "rejected", "expired", "converted")


def portal_quote(q: Quotation) -> dict:
    return {"id": q.id, "reference": q.reference, "status": q.status, "customer_id": q.customer_id,
            "origin": f"{q.origin_city or ''} {q.origin_country}".strip(), "destination": f"{q.destination_city or ''} {q.destination_country}".strip(),
            "chargeable_weight_kg": q.chargeable_weight_kg, "package_count": q.package_count, "currency": q.currency,
            "items": [{"description": i.description, "amount": i.amount} for i in q.items], "subtotal": q.subtotal,
            "tax_total": q.tax_total, "total": q.total, "valid_until": q.valid_until, "transit_days_min": q.transit_days_min,
            "transit_days_max": q.transit_days_max, "exclusions": q.exclusions, "conditions": q.conditions,
            "customer_notes": q.customer_notes, "sent_at": q.sent_at}


def _quote(db: Session, actor: Actor, qid: uuid.UUID) -> Quotation:
    q = db.get(Quotation, qid)
    if q is None or q.customer_id not in actor.customer_ids or q.status not in PORTAL_QUOTE_STATUSES:
        raise NotFound("Quotation")
    return q


@router.get("/quotations")
def quotations(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    quotation_service.expire_due(db)
    db.commit()
    rows = db.execute(select(Quotation).where(Quotation.customer_id.in_(actor.customer_ids), Quotation.status.in_(PORTAL_QUOTE_STATUSES))
                      .order_by(Quotation.created_at.desc()).limit(200)).scalars()
    return [portal_quote(q) for q in rows]


@router.get("/quotations/{qid}")
def quotation(qid: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    return portal_quote(_quote(db, actor, qid))


@router.get("/quotations/{qid}/pdf")
def quotation_pdf(qid: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    q = _quote(db, actor, qid)
    svc = db.get(Service, q.service_id)
    term = db.get(ShippingTerm, q.shipping_term_id) if q.shipping_term_id else None
    data = pdf_service.quotation_pdf(q, db.get(Customer, q.customer_id), svc.name if svc else "", term, company_info(db))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{q.reference}.pdf"'})


class RespondIn(BaseModel):
    accept: bool
    reason: str | None = Field(default=None, max_length=255)


@router.post("/quotations/{qid}/respond")
def respond(qid: uuid.UUID, body: RespondIn, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    q = _quote(db, actor, qid)
    q = quotation_service.get_for_update(db, q.id)
    pu = db.get(PortalUser, actor.id)
    try:
        quotation_service.respond(db, actor, q, body.accept, pu.full_name, body.reason)
    finally:
        db.commit()
    return portal_quote(q)


class QuoteRequestIn(BaseModel):
    customer_id: uuid.UUID
    origin_country: CountryCode
    origin_city: str = Field(min_length=1, max_length=100)
    destination_country: CountryCode
    destination_city: str = Field(min_length=1, max_length=100)
    parcel_type: str | None = Field(default=None, max_length=50)
    approx_weight_kg: Decimal = Field(gt=0, max_digits=10, decimal_places=3)
    dimensions_note: str | None = Field(default=None, max_length=200)
    preferred_pickup_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


@router.post("/quotation-requests", status_code=201)
def request_quote(body: QuoteRequestIn, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    _scope(actor, body.customer_id)
    pu = db.get(PortalUser, actor.id)
    lead = Lead(reference=next_reference(db, "lead"), customer_id=body.customer_id, contact_name=pu.full_name, email=pu.email,
                phone=pu.phone, source="portal", status="new", **body.model_dump(exclude={"customer_id"}))
    db.add(lead)
    db.flush()
    audit.record(db, actor, "lead.portal_request", "lead", lead.id, f"Quote request {lead.reference}")
    db.commit()
    return {"reference": lead.reference, "message": "Thank you. Our team will prepare a quotation and contact you."}


# ---------------- Bookings ----------------

class PortalBookingIn(BookingIn):
    confirm: bool = False


@router.get("/bookings")
def bookings(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    rows = db.execute(select(Booking).where(Booking.customer_id.in_(actor.customer_ids)).order_by(Booking.created_at.desc()).limit(200)).scalars()
    return [{"id": b.id, "reference": b.reference, "status": b.status, "destination": f"{b.destination_city}, {b.destination_country}",
             "package_count": b.package_count, "created_at": b.created_at, "cancel_reason": b.cancel_reason if b.status == "rejected" else None}
            for b in rows]


@router.post("/bookings", status_code=201)
def request_booking(body: PortalBookingIn, idempotency_key: str | None = Header(None, max_length=80),
                    actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    if body.customer_id not in actor.customer_ids:
        raise NotFound("Account")
    if body.customer_id not in actor.booking_customer_ids:
        raise Forbidden("Your portal access does not include booking for this account")
    if not body.terms_acknowledged:
        raise ValidationFailed("You must accept the shipping terms", [{"field": "terms_acknowledged", "message": "Required"}])
    data = body.model_dump(mode="python", exclude={"confirm"})
    data["sender"], data["consignee"] = body.sender.model_dump(mode="json"), body.consignee.model_dump(mode="json")
    data["packages"] = [pk.model_dump() for pk in body.packages]
    data["idempotency_key"] = f"portal:{actor.id}:{idempotency_key}" if idempotency_key else None
    pu = db.get(PortalUser, actor.id)
    data["terms_acknowledged_by"] = pu.full_name
    b = booking_service.create_booking(db, actor, data, "portal")
    db.commit()
    return {"id": b.id, "reference": b.reference, "status": b.status,
            "message": "Booking request received. It will be confirmed by our operations team."}


@router.get("/reference")
def portal_reference(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    """Non-sensitive lookup data for portal forms (no carriers, rates, costs or internal settings)."""
    from app.models import Country, Currency

    return {
        "countries": [{"code": c.code, "name": c.name, "is_origin": c.is_origin, "is_destination": c.is_destination, "is_active": c.is_active}
                      for c in db.execute(select(Country).where(Country.is_active.is_(True)).order_by(Country.name)).scalars()],
        "currencies": [{"code": c.code, "name": c.name, "is_active": True}
                       for c in db.execute(select(Currency).where(Currency.is_active.is_(True)).order_by(Currency.code)).scalars()],
        "services": [{"id": s.id, "code": s.code, "name": s.name, "is_active": True, "description": s.description}
                     for s in db.execute(select(Service).where(Service.is_active.is_(True)).order_by(Service.name)).scalars()],
        "shipping_terms": [{"id": t.id, "code": t.code, "name": t.name, "duties_payer": t.duties_payer, "taxes_payer": t.taxes_payer,
                            "customer_wording": t.customer_wording, "is_active": True}
                           for t in db.execute(select(ShippingTerm).where(ShippingTerm.is_active.is_(True)).order_by(ShippingTerm.code)).scalars()],
        "document_types": [{"code": t.code, "name": t.name, "customer_uploadable": t.customer_uploadable, "is_active": True}
                           for t in db.execute(select(DocumentType).where(DocumentType.is_active.is_(True))).scalars()],
        "booking_terms": settings_service.get_setting(db, "booking_terms_text"),
        "statuses": [], "carriers": [], "claim_policies": [], "tax_rates": [],
    }


@router.get("/booking-terms")
def booking_terms(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    return {"terms": settings_service.get_setting(db, "booking_terms_text"),
            "services": [{"id": s.id, "name": s.name} for s in db.execute(select(Service).where(Service.is_active.is_(True))).scalars()],
            "shipping_terms": [{"id": t.id, "code": t.code, "name": t.name, "wording": t.customer_wording}
                               for t in db.execute(select(ShippingTerm).where(ShippingTerm.is_active.is_(True))).scalars()]}


# ---------------- Invoices ----------------

def _inv_scope(actor: Actor) -> list[uuid.UUID]:
    if not actor.invoice_customer_ids:
        raise Forbidden("Invoice access is not enabled for your account")
    return list(actor.invoice_customer_ids)


@router.get("/invoices")
def invoices(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    ids = _inv_scope(actor)
    rows = db.execute(select(Invoice).where(Invoice.customer_id.in_(ids), Invoice.status.notin_(["draft", "void"]))
                      .order_by(Invoice.invoice_date.desc()).limit(200)).scalars()
    out = []
    for i in rows:
        bal = finance_service.balance(db, i)
        out.append({"id": i.id, "number": i.number, "invoice_date": i.invoice_date, "due_date": i.due_date, "currency": i.currency,
                    "total": i.total, "balance": bal, "status": finance_service.display_status(i, bal)})
    return out


@router.get("/invoices/{iid}/pdf")
def invoice_pdf(iid: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    ids = _inv_scope(actor)
    inv = db.get(Invoice, iid)
    if inv is None or inv.customer_id not in ids or inv.status in ("draft", "void"):
        raise NotFound("Invoice")
    data = pdf_service.invoice_pdf(inv, db.get(Customer, inv.customer_id), finance_service.balance(db, inv), company_info(db))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{inv.number}.pdf"'})


# ---------------- Tickets ----------------

class PortalTicketIn(BaseModel):
    customer_id: uuid.UUID
    shipment_id: uuid.UUID | None = None
    category: Literal["tracking_enquiry", "delay", "customs_issue", "missing_shipment", "damaged_shipment", "failed_delivery",
                      "invoice_payment", "booking_correction", "other"]
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=5000)


class PortalMessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


def _ticket(db: Session, actor: Actor, tid: uuid.UUID) -> SupportTicket:
    t = db.get(SupportTicket, tid)
    if t is None or t.customer_id not in actor.customer_ids:
        raise NotFound("Ticket")
    return t


@router.get("/tickets")
def tickets(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    rows = db.execute(select(SupportTicket).where(SupportTicket.customer_id.in_(actor.customer_ids)).order_by(SupportTicket.created_at.desc())
                      .limit(200)).scalars()
    return [{"id": t.id, "reference": t.reference, "subject": t.subject, "category": t.category, "status": t.status,
             "created_at": t.created_at, "updated_at": t.updated_at} for t in rows]


@router.post("/tickets", status_code=201)
def create_ticket(body: PortalTicketIn, request: Request, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    enforce(request, "portal-ticket", 20, 3600, str(actor.id))
    _scope(actor, body.customer_id)
    if body.shipment_id:
        _shipment(db, actor, body.shipment_id)
    t = support_service.create_ticket(db, actor, customer_id=body.customer_id, shipment_id=body.shipment_id, category=body.category,
                                      priority="normal", subject=body.subject, description=body.description, source="portal")
    db.commit()
    return {"id": t.id, "reference": t.reference}


@router.get("/tickets/{tid}")
def ticket(tid: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    t = _ticket(db, actor, tid)
    staff = dict(db.execute(select(User.id, User.full_name)).all())
    msgs = db.execute(select(TicketMessage).where(TicketMessage.ticket_id == t.id, TicketMessage.is_internal.is_(False))
                      .order_by(TicketMessage.created_at)).scalars()
    return {"id": t.id, "reference": t.reference, "subject": t.subject, "category": t.category, "status": t.status,
            "description": t.description, "created_at": t.created_at, "resolution": t.resolution if t.status in ("resolved", "closed") else None,
            "messages": [{"body": m.body, "created_at": m.created_at, "from_customer": m.author_portal_user_id is not None,
                          "author": "You" if m.author_portal_user_id == actor.id else
                          ("Flyer Support" if m.author_user_id else "Your colleague"),
                          "staff_first_name": (staff.get(m.author_user_id) or "").split(" ")[0] or None} for m in msgs]}


@router.post("/tickets/{tid}/messages", status_code=201)
def reply(tid: uuid.UUID, body: PortalMessageIn, request: Request, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    enforce(request, "portal-msg", 60, 3600, str(actor.id))
    t = _ticket(db, actor, tid)
    support_service.add_message(db, actor, t, body.body, internal=False)
    db.commit()
    return {"message": "Sent"}


# ---------------- Claims ----------------

class PortalClaimIn(BaseModel):
    shipment_id: uuid.UUID
    category: Literal["loss", "damage", "shortage", "delay", "other"]
    description: str = Field(min_length=10, max_length=5000)
    claimed_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: CurrencyCode
    requested_remedy: Literal["refund", "compensation", "replacement", "other"]


def portal_claim(c: Claim) -> dict:
    return {"id": c.id, "reference": c.reference, "shipment_id": c.shipment_id, "category": c.category, "status": c.status,
            "claimed_amount": c.claimed_amount, "currency": c.currency, "requested_remedy": c.requested_remedy,
            "decision": c.decision, "decision_reason": c.decision_reason, "approved_amount": c.approved_amount,
            "created_at": c.created_at, "policy_terms": (c.policy_snapshot or {}).get("terms")}


@router.get("/claims")
def claims(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    rows = db.execute(select(Claim).where(Claim.customer_id.in_(actor.customer_ids)).order_by(Claim.created_at.desc()).limit(200)).scalars()
    return [portal_claim(c) for c in rows]


@router.post("/claims", status_code=201)
def submit_claim(body: PortalClaimIn, request: Request, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    enforce(request, "portal-claim", 10, 3600, str(actor.id))
    s = _shipment(db, actor, body.shipment_id)
    c = support_service.create_claim(db, actor, shipment_id=s.id, customer_id=s.customer_id, category=body.category,
                                     description=body.description, claimed_amount=body.claimed_amount, currency=body.currency,
                                     requested_remedy=body.requested_remedy)
    db.commit()
    return portal_claim(c)


@router.get("/claims/{cid}")
def claim(cid: uuid.UUID, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    c = db.get(Claim, cid)
    if c is None or c.customer_id not in actor.customer_ids:
        raise NotFound("Claim")
    return portal_claim(c)


@router.post("/claims/{cid}/documents", status_code=201)
def claim_upload(cid: uuid.UUID, file: UploadFile = File(...), document_type_code: str = Form("damage_evidence", max_length=40),
                 actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    c = db.get(Claim, cid)
    if c is None or c.customer_id not in actor.customer_ids:
        raise NotFound("Claim")
    data = file.file.read(get_settings().upload_max_bytes + 1)
    d = document_service.upload(db, actor, filename=file.filename or "upload", data=data, document_type_code=document_type_code, claim_id=c.id)
    db.commit()
    return {"id": d.id}


# ---------------- Profile ----------------

class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: Phone = None
    email_notifications: bool | None = None


class AccountContactIn(BaseModel):
    primary_contact_name: str | None = Field(default=None, max_length=150)
    phone: Phone = None
    email_opt_in: bool | None = None


@router.patch("/profile")
def profile(body: ProfileIn, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    pu = db.get(PortalUser, actor.id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(pu, k, v)
    audit.record(db, actor, "portal.profile_updated", "portal_user", pu.id, "Profile updated")
    db.commit()
    return {"message": "Saved"}


@router.patch("/accounts/{customer_id}/contact")
def account_contact(customer_id: uuid.UUID, body: AccountContactIn, actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    _scope(actor, customer_id)
    if customer_id not in actor.extra.get("admin_customer_ids", frozenset()):
        raise Forbidden("Only account administrators can change account contact details")
    c = db.get(Customer, customer_id)
    before = audit.snapshot(c, ["primary_contact_name", "phone", "email_opt_in"])
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.flush()
    audit.record(db, actor, "customer.portal_contact_updated", "customer", c.id, "Contact details updated via portal", before=before,
                 after=audit.snapshot(c, ["primary_contact_name", "phone", "email_opt_in"]))
    db.commit()
    return {"message": "Saved"}


# ---------------- Public (unauthenticated) ----------------

@public.get("/track/{tracking_number}")
def track(tracking_number: str, request: Request, db: Session = Depends(get_db)):
    s_ = get_settings()
    enforce(request, "track", s_.rate_limit_public_tracking_per_minute, 60)
    enforce(request, "track-hour", s_.rate_limit_public_tracking_per_minute * 10, 3600)
    tn = "".join(c for c in tracking_number.upper() if c.isalnum())[:20]
    s = db.execute(select(Shipment).where(Shipment.tracking_number == tn)).scalar_one_or_none() if len(tn) >= 10 else None
    if s is None:
        raise NotFound("Tracking number")
    defs = _status_labels(db)
    show_city = settings_service.get_setting(db, "public_tracking_show_city")
    out = {"tracking_number": s.tracking_number, "status": defs[s.current_status].customer_label, "status_code": s.current_status,
           "status_category": defs[s.current_status].category,
           "origin": f"{s.origin_city}, {s.origin_country}" if show_city else s.origin_country,
           "destination": f"{s.destination_city}, {s.destination_country}" if show_city else s.destination_country,
           "estimated_delivery_from": s.estimated_delivery_from, "estimated_delivery_to": s.estimated_delivery_to,
           "estimate_note": "Estimated delivery dates are estimates, not guarantees.",
           "delivered_at": s.actual_delivery_at, "package_count": s.package_count}
    if settings_service.get_setting(db, "public_tracking_show_events"):
        out["events"] = [{"time": e["time"], "status": e["status"], "location": e["location"]} for e in _customer_events(db, s, defs)]
    return out


class PublicEnquiryIn(BaseModel):
    contact_name: str = Field(min_length=2, max_length=150)
    company_name: str | None = Field(default=None, max_length=200)
    email: EmailStr
    phone: Phone = None
    origin_country: CountryCode
    origin_city: str = Field(min_length=1, max_length=100)
    destination_country: CountryCode
    destination_city: str = Field(min_length=1, max_length=100)
    approx_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=3)
    parcel_type: str | None = Field(default=None, max_length=50)
    notes: str | None = Field(default=None, max_length=2000)
    website: str | None = Field(default=None, max_length=200)  # honeypot: must stay empty


@public.post("/enquiries", status_code=202)
def enquiry(body: PublicEnquiryIn, request: Request, db: Session = Depends(get_db)):
    s_ = get_settings()
    enforce(request, "enquiry", s_.rate_limit_public_enquiry_per_hour, 3600)
    if body.website:
        return {"message": "Thank you. We will be in touch."}  # silently drop bots
    lead = Lead(reference=next_reference(db, "lead"), source="website", status="new",
                **body.model_dump(exclude={"website"}))
    lead.email = lead.email.lower()
    db.add(lead)
    db.flush()
    audit.record(db, anonymous_actor(request), "lead.public_enquiry", "lead", lead.id, f"Website enquiry {lead.reference}")
    db.commit()
    return {"message": "Thank you. We will be in touch.", "reference": lead.reference}


_ = (PackageIn, EmailStr)
