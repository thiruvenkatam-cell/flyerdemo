"""Bookings."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, get_or_404, like, page_params, paginate
from app.api.v1.quotations import company_info
from app.core.db import get_db
from app.models import Booking, Customer, Service, Shipment, ShippingTerm
from app.schemas.common import CurrencyCode, PackageIn, Party
from app.services import booking_service, pdf_service
from app.services.audit import Actor

router = APIRouter(prefix="/bookings", tags=["bookings"])


class BookingIn(BaseModel):
    customer_id: uuid.UUID
    quotation_id: uuid.UUID | None = None
    sender: Party
    consignee: Party
    pickup_address: dict | None = None
    service_id: uuid.UUID
    shipping_term_id: uuid.UUID | None = None
    duties_payer: Literal["shipper", "consignee", "third_party"] | None = None
    taxes_payer: Literal["shipper", "consignee", "third_party"] | None = None
    freight_payer: Literal["shipper", "consignee", "third_party"] = "shipper"
    contents_description: str = Field(min_length=3, max_length=500)
    declared_value: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    declared_currency: CurrencyCode
    packages: list[PackageIn] = Field(min_length=1, max_length=50)
    preferred_pickup_date: date | None = None
    pickup_instructions: str | None = Field(default=None, max_length=2000)
    delivery_instructions: str | None = Field(default=None, max_length=2000)
    special_handling: str | None = Field(default=None, max_length=2000)
    terms_acknowledged: bool = False
    terms_acknowledged_by: str | None = Field(default=None, max_length=150)
    confirm: bool = False


class AmendIn(BaseModel):
    version: int
    reason: str = Field(min_length=3, max_length=255)
    sender: Party | None = None
    consignee: Party | None = None
    service_id: uuid.UUID | None = None
    shipping_term_id: uuid.UUID | None = None
    duties_payer: Literal["shipper", "consignee", "third_party"] | None = None
    taxes_payer: Literal["shipper", "consignee", "third_party"] | None = None
    freight_payer: Literal["shipper", "consignee", "third_party"] | None = None
    contents_description: str | None = Field(default=None, min_length=3, max_length=500)
    declared_value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    declared_currency: CurrencyCode | None = None
    packages: list[PackageIn] | None = Field(default=None, min_length=1, max_length=50)
    preferred_pickup_date: date | None = None
    pickup_instructions: str | None = Field(default=None, max_length=2000)
    delivery_instructions: str | None = Field(default=None, max_length=2000)
    special_handling: str | None = Field(default=None, max_length=2000)
    terms_acknowledged: bool | None = None
    terms_acknowledged_by: str | None = Field(default=None, max_length=150)


class ConfirmIn(BaseModel):
    override_credit: bool = False


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


def booking_out(b: Booking, db: Session) -> dict:
    d = {c.key: getattr(b, c.key) for c in Booking.__table__.columns}
    d.pop("idempotency_key", None)
    d["packages"] = [{"quantity": p.quantity, "length_cm": p.length_cm, "width_cm": p.width_cm, "height_cm": p.height_cm,
                      "weight_kg": p.weight_kg, "description": p.description} for p in b.packages]
    c = db.get(Customer, b.customer_id)
    d["customer_name"] = c.display_name if c else None
    s = db.execute(select(Shipment.id, Shipment.reference, Shipment.tracking_number).where(Shipment.booking_id == b.id)).first()
    d["shipment"] = {"id": s[0], "reference": s[1], "tracking_number": s[2]} if s else None
    return d


@router.get("")
def list_bookings(q: str | None = Query(None, max_length=100), status: str | None = None, customer_id: uuid.UUID | None = None,
                  p: PageParams = Depends(page_params), actor: Actor = Depends(require("bookings.view")), db: Session = Depends(get_db)):
    stmt = select(Booking).join(Customer, Customer.id == Booking.customer_id)
    if q:
        stmt = stmt.where(or_(Booking.reference.ilike(like(q)), Customer.display_name.ilike(like(q)),
                              Booking.destination_city.ilike(like(q))))
    if status:
        stmt = stmt.where(Booking.status.in_(status.split(",")))
    if customer_id:
        stmt = stmt.where(Booking.customer_id == customer_id)
    stmt = apply_sort(stmt, Booking, p.sort, {"created_at", "reference", "status"}, Booking.created_at.desc())
    return paginate(db, stmt, p, lambda b: booking_out(b, db))


@router.post("", status_code=201)
def create(body: BookingIn, idempotency_key: str | None = Header(None, max_length=80),
           actor: Actor = Depends(require("bookings.manage")), db: Session = Depends(get_db)):
    data = body.model_dump(mode="python")
    data["sender"], data["consignee"] = body.sender.model_dump(mode="json"), body.consignee.model_dump(mode="json")
    data["packages"] = [pk.model_dump() for pk in body.packages]
    data["idempotency_key"] = idempotency_key
    b = booking_service.create_booking(db, actor, data, "staff")
    warnings: list[str] = []
    if body.confirm and b.status == "draft":
        b, s, warnings = booking_service.confirm(db, actor, b)
        booking_service.notify_confirmed(db, actor, b, s)
    db.commit()
    return {**booking_out(b, db), "warnings": warnings}


@router.get("/{booking_id}")
def get_booking(booking_id: uuid.UUID, actor: Actor = Depends(require("bookings.view")), db: Session = Depends(get_db)):
    return booking_out(get_or_404(db, Booking, booking_id, "Booking"), db)


@router.patch("/{booking_id}")
def amend(booking_id: uuid.UUID, body: AmendIn, actor: Actor = Depends(require("bookings.manage")), db: Session = Depends(get_db)):
    b = booking_service.get_locked(db, booking_id)
    data = body.model_dump(exclude_unset=True, exclude={"version", "reason"}, mode="python")
    if body.sender:
        data["sender"] = body.sender.model_dump(mode="json")
    if body.consignee:
        data["consignee"] = body.consignee.model_dump(mode="json")
    if body.packages:
        data["packages"] = [pk.model_dump() for pk in body.packages]
    if body.terms_acknowledged:
        from datetime import datetime, timezone

        b.terms_acknowledged_at = datetime.now(timezone.utc)
        b.terms_acknowledged_by = body.terms_acknowledged_by or actor.label
    booking_service.amend(db, actor, b, data, body.version, body.reason)
    db.commit()
    return booking_out(b, db)


@router.post("/{booking_id}/confirm")
def confirm(booking_id: uuid.UUID, body: ConfirmIn, actor: Actor = Depends(require("bookings.manage")), db: Session = Depends(get_db)):
    b = booking_service.get_locked(db, booking_id)
    b, s, warnings = booking_service.confirm(db, actor, b, body.override_credit)
    booking_service.notify_confirmed(db, actor, b, s)
    db.commit()
    return {**booking_out(b, db), "warnings": warnings}


@router.post("/{booking_id}/cancel")
def cancel(booking_id: uuid.UUID, body: ReasonIn, actor: Actor = Depends(require("bookings.manage")), db: Session = Depends(get_db)):
    b = booking_service.get_locked(db, booking_id)
    booking_service.cancel(db, actor, b, body.reason)
    db.commit()
    return booking_out(b, db)


@router.post("/{booking_id}/reject")
def reject(booking_id: uuid.UUID, body: ReasonIn, actor: Actor = Depends(require("bookings.manage")), db: Session = Depends(get_db)):
    b = booking_service.get_locked(db, booking_id)
    booking_service.reject_request(db, actor, b, body.reason)
    db.commit()
    return booking_out(b, db)


@router.get("/{booking_id}/pdf")
def pdf(booking_id: uuid.UUID, actor: Actor = Depends(require("bookings.view")), db: Session = Depends(get_db)):
    b = get_or_404(db, Booking, booking_id, "Booking")
    svc = db.get(Service, b.service_id)
    term = db.get(ShippingTerm, b.shipping_term_id) if b.shipping_term_id else None
    data = pdf_service.booking_pdf(b, db.get(Customer, b.customer_id), svc.name if svc else "", term, company_info(db))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{b.reference}.pdf"'})
