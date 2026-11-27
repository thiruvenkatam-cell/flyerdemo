"""Carriers, configuration/reference data, notifications, audit logs and integrations health."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_staff_actor, require
from app.api.v1._util import PageParams, get_or_404, like, page_params, paginate
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import NotFound, ValidationFailed
from app.integrations.carriers.base import ADAPTERS, get_adapter
from app.integrations.storage.backends import get_storage
from app.models import (AuditLog, Carrier, CarrierStatusMapping, ClaimPolicy, Country, Currency, CustomsDocumentRequirement,
                        DocumentType, Notification, NotificationDeliveryLog, NotificationTemplate, Service, Shipment,
                        ShipmentStatusDef, ShippingTerm, TaxRate)
from app.schemas.common import CountryCode, CurrencyCode
from app.services import audit, carrier_sync, notification_service, settings_service
from app.services.audit import Actor

router = APIRouter(tags=["admin"])


# ---------------- Reference data (readable by all staff for dropdowns) ----------------

@router.get("/reference")
def reference(actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    def rows(model, order):
        return db.execute(select(model).order_by(order)).scalars().all()

    return {
        "countries": [{"code": c.code, "name": c.name, "is_origin": c.is_origin, "is_destination": c.is_destination, "is_active": c.is_active}
                      for c in rows(Country, Country.name)],
        "currencies": [{"code": c.code, "name": c.name, "is_active": c.is_active} for c in rows(Currency, Currency.code)],
        "services": [{"id": s.id, "code": s.code, "name": s.name, "volumetric_divisor": s.volumetric_divisor, "is_active": s.is_active,
                      "min_chargeable_weight_kg": s.min_chargeable_weight_kg, "weight_rounding_increment_kg": s.weight_rounding_increment_kg,
                      "default_transit_days_min": s.default_transit_days_min, "default_transit_days_max": s.default_transit_days_max,
                      "carrier_id": s.carrier_id, "description": s.description} for s in rows(Service, Service.name)],
        "shipping_terms": [{"id": t.id, "code": t.code, "name": t.name, "duties_payer": t.duties_payer, "taxes_payer": t.taxes_payer,
                            "customer_wording": t.customer_wording, "is_active": t.is_active} for t in rows(ShippingTerm, ShippingTerm.code)],
        "statuses": [{"code": s.code, "label": s.label, "customer_label": s.customer_label, "category": s.category,
                      "sort_order": s.sort_order, "is_terminal": s.is_terminal, "is_exception": s.is_exception,
                      "customer_visible": s.customer_visible, "notify_event": s.notify_event, "is_active": s.is_active}
                     for s in rows(ShipmentStatusDef, ShipmentStatusDef.sort_order)],
        "document_types": [{"code": d.code, "name": d.name, "is_sensitive": d.is_sensitive, "customer_uploadable": d.customer_uploadable,
                            "customer_visible": d.customer_visible, "retention_days": d.retention_days, "is_active": d.is_active}
                           for d in rows(DocumentType, DocumentType.name)],
        "carriers": [{"id": c.id, "code": c.code, "name": c.name, "kind": c.kind, "is_active": c.is_active} for c in rows(Carrier, Carrier.name)],
        "claim_policies": [{"id": p.id, "code": p.code, "name": p.name, "currency": p.currency, "is_default": p.is_default}
                           for p in rows(ClaimPolicy, ClaimPolicy.name)],
        "tax_rates": [{"id": t.id, "code": t.code, "name": t.name, "rate_percent": t.rate_percent, "is_active": t.is_active}
                      for t in rows(TaxRate, TaxRate.code)],
    }


# ---------------- Configurable reference data (settings.manage) ----------------

class CountryIn(BaseModel):
    code: CountryCode
    name: str = Field(min_length=1, max_length=100)
    is_active: bool = True
    is_origin: bool = False
    is_destination: bool = False


class ServiceIn(BaseModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    carrier_id: uuid.UUID | None = None
    volumetric_divisor: int = Field(ge=1000, le=10000)
    min_chargeable_weight_kg: Decimal = Field(ge=0, max_digits=10, decimal_places=3)
    weight_rounding_increment_kg: Decimal = Field(ge=0, max_digits=10, decimal_places=3)
    default_transit_days_min: int | None = Field(default=None, ge=0, le=120)
    default_transit_days_max: int | None = Field(default=None, ge=0, le=120)
    is_active: bool = True


class TermIn(BaseModel):
    code: str = Field(min_length=2, max_length=10, pattern=r"^[A-Z]+$")
    name: str = Field(min_length=1, max_length=100)
    duties_payer: Literal["shipper", "consignee", "third_party"]
    taxes_payer: Literal["shipper", "consignee", "third_party"]
    customer_wording: str = Field(default="", max_length=2000)
    is_active: bool = True


class StatusIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z_]+$")
    label: str = Field(min_length=1, max_length=80)
    customer_label: str = Field(min_length=1, max_length=80)
    category: Literal["pre_transit", "in_transit", "customs", "delivery", "terminal", "exception"]
    sort_order: int = 0
    is_terminal: bool = False
    is_exception: bool = False
    customer_visible: bool = True
    notify_event: str | None = Field(default=None, max_length=50)
    is_active: bool = True


class DocTypeIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z_]+$")
    name: str = Field(min_length=1, max_length=100)
    is_sensitive: bool = False
    customer_uploadable: bool = False
    customer_visible: bool = False
    retention_days: int | None = Field(default=None, ge=1, le=36500)
    is_active: bool = True


class RequirementIn(BaseModel):
    destination_country: CountryCode | None = None
    service_id: uuid.UUID | None = None
    document_type_code: str = Field(max_length=40)
    is_mandatory: bool = True
    min_declared_value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    notes: str | None = Field(default=None, max_length=1000)
    is_active: bool = True


class ClaimPolicyIn(BaseModel):
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=1, max_length=100)
    currency: CurrencyCode
    max_liability_per_kg: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    max_liability_per_shipment: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    damage_filing_deadline_days: int | None = Field(default=None, ge=0, le=3650)
    loss_filing_deadline_days: int | None = Field(default=None, ge=0, le=3650)
    approval_threshold: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    terms: str | None = Field(default=None, max_length=5000)
    is_default: bool = False
    is_active: bool = True


class TaxRateIn(BaseModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=1, max_length=100)
    rate_percent: Decimal = Field(ge=0, le=100, max_digits=6, decimal_places=3)
    country_code: CountryCode | None = None
    is_active: bool = True


class CurrencyIn(BaseModel):
    code: CurrencyCode
    name: str = Field(min_length=1, max_length=60)
    minor_units: int = Field(default=2, ge=0, le=4)
    is_active: bool = True


# (model, schema, key attribute, audit entity)
CONFIG = {
    "countries": (Country, CountryIn, "code"),
    "currencies": (Currency, CurrencyIn, "code"),
    "services": (Service, ServiceIn, "code"),
    "shipping-terms": (ShippingTerm, TermIn, "code"),
    "statuses": (ShipmentStatusDef, StatusIn, "code"),
    "document-types": (DocumentType, DocTypeIn, "code"),
    "claim-policies": (ClaimPolicy, ClaimPolicyIn, "code"),
    "tax-rates": (TaxRate, TaxRateIn, "code"),
}


@router.put("/config/{kind}")
def upsert_config(kind: str, body: dict[str, Any], actor: Actor = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    """Create or update a configuration record identified by its code. Changes are audited with before/after values."""
    if kind not in CONFIG:
        raise NotFound("Configuration type")
    model, schema, key = CONFIG[kind]
    data = schema(**body).model_dump()
    obj = db.execute(select(model).where(getattr(model, key) == data[key])).scalar_one_or_none()
    before = audit.snapshot(obj) if obj else None
    if kind == "claim-policies" and data.get("is_default"):
        for p in db.execute(select(ClaimPolicy).where(ClaimPolicy.is_default.is_(True))).scalars():
            p.is_default = False
    if obj is None:
        obj = model(**data)
        db.add(obj)
    else:
        for k, v in data.items():
            setattr(obj, k, v)
    db.flush()
    after = audit.snapshot(obj)
    b, a = audit.diff(before or {}, after)
    audit.record(db, actor, f"config.{kind}.upsert", kind, data[key], f"{kind} {data[key]} saved", before=b, after=a)
    db.commit()
    return after


@router.get("/config/customs-requirements")
def list_requirements(actor: Actor = Depends(require("customs.view", "settings.view", any_of=True)), db: Session = Depends(get_db)):
    return [{c.key: getattr(r, c.key) for c in CustomsDocumentRequirement.__table__.columns}
            for r in db.execute(select(CustomsDocumentRequirement).order_by(CustomsDocumentRequirement.destination_country)).scalars()]


@router.post("/config/customs-requirements", status_code=201)
def add_requirement(body: RequirementIn, actor: Actor = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    if db.get(DocumentType, body.document_type_code) is None:
        raise ValidationFailed("Unknown document type")
    r = CustomsDocumentRequirement(**body.model_dump())
    db.add(r)
    db.flush()
    audit.record(db, actor, "config.customs_requirement.created", "customs_requirement", r.id,
                 f"{body.document_type_code} for {body.destination_country or 'all'}", after=audit.snapshot(r))
    db.commit()
    return {"id": r.id}


@router.put("/config/customs-requirements/{rid}")
def update_requirement(rid: uuid.UUID, body: RequirementIn, actor: Actor = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    r = get_or_404(db, CustomsDocumentRequirement, rid, "Requirement")
    before = audit.snapshot(r)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(r))
    audit.record(db, actor, "config.customs_requirement.updated", "customs_requirement", r.id, "Requirement updated", before=b, after=a)
    db.commit()
    return {"id": r.id}


@router.get("/settings")
def get_settings_list(actor: Actor = Depends(require("settings.view")), db: Session = Depends(get_db)):
    return settings_service.all_settings(db)


class SettingIn(BaseModel):
    value: Any


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, actor: Actor = Depends(require("settings.manage")), db: Session = Depends(get_db)):
    settings_service.set_setting(db, actor, key, body.value)
    db.commit()
    return {"key": key, "value": settings_service.get_setting(db, key)}


# ---------------- Carriers & integrations ----------------

class CarrierIn(BaseModel):
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["carrier", "partner", "agent"] = "carrier"
    adapter: str = Field(default="manual", max_length=30)
    tracking_url_template: str | None = Field(default=None, max_length=255, pattern=r"^https://.*\{tracking\}.*$")
    contact_email: str | None = Field(default=None, max_length=254)
    contact_phone: str | None = Field(default=None, max_length=40)
    is_active: bool = True
    sync_enabled: bool = False
    notes: str | None = Field(default=None, max_length=2000)


class MappingIn(BaseModel):
    external_code: str = Field(min_length=1, max_length=60)
    status_code: str = Field(max_length=40)
    description: str | None = Field(default=None, max_length=255)


def carrier_out(c: Carrier) -> dict:
    d = {k.key: getattr(c, k.key) for k in Carrier.__table__.columns}
    a = get_adapter(c.adapter)
    d["integration"] = {"adapter": a.code, "label": a.label, "configured": a.is_configured(), "polling": a.supports_polling,
                        "status": "manual" if a.code == "manual" else ("configured" if a.is_configured() else "unconfigured")}
    return d


@router.get("/carriers")
def list_carriers(actor: Actor = Depends(require("carriers.view")), db: Session = Depends(get_db)):
    return [carrier_out(c) for c in db.execute(select(Carrier).order_by(Carrier.name)).scalars()]


@router.post("/carriers", status_code=201)
def create_carrier(body: CarrierIn, actor: Actor = Depends(require("carriers.manage")), db: Session = Depends(get_db)):
    if body.adapter not in ADAPTERS:
        raise ValidationFailed(f"Unknown adapter. Available: {sorted(ADAPTERS)}")
    if body.adapter == "fixture" and get_settings().is_production:
        raise ValidationFailed("The fixture adapter is for development only")
    c = Carrier(**body.model_dump())
    db.add(c)
    db.flush()
    audit.record(db, actor, "carrier.created", "carrier", c.id, f"Carrier {c.code}", after=audit.snapshot(c))
    db.commit()
    return carrier_out(c)


@router.get("/carriers/{cid}")
def get_carrier(cid: uuid.UUID, actor: Actor = Depends(require("carriers.view")), db: Session = Depends(get_db)):
    c = get_or_404(db, Carrier, cid, "Carrier")
    out = carrier_out(c)
    out["mappings"] = [{"id": m.id, "external_code": m.external_code, "status_code": m.status_code, "description": m.description}
                       for m in db.execute(select(CarrierStatusMapping).where(CarrierStatusMapping.carrier_id == cid)
                                           .order_by(CarrierStatusMapping.external_code)).scalars()]
    return out


@router.put("/carriers/{cid}")
def update_carrier(cid: uuid.UUID, body: CarrierIn, actor: Actor = Depends(require("carriers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Carrier, cid, "Carrier")
    if body.adapter not in ADAPTERS:
        raise ValidationFailed(f"Unknown adapter. Available: {sorted(ADAPTERS)}")
    before = audit.snapshot(c)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(c))
    audit.record(db, actor, "carrier.updated", "carrier", c.id, f"Carrier {c.code} updated", before=b, after=a)
    db.commit()
    return carrier_out(c)


@router.put("/carriers/{cid}/mappings")
def set_mappings(cid: uuid.UUID, body: list[MappingIn], actor: Actor = Depends(require("carriers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Carrier, cid, "Carrier")
    valid = {s.code for s in db.execute(select(ShipmentStatusDef)).scalars()}
    if any(m.status_code not in valid for m in body):
        raise ValidationFailed("Mapping references an unknown shipment status")
    if len({m.external_code for m in body}) != len(body):
        raise ValidationFailed("Duplicate external codes")
    for m in db.execute(select(CarrierStatusMapping).where(CarrierStatusMapping.carrier_id == cid)).scalars():
        db.delete(m)
    db.flush()
    for m in body:
        db.add(CarrierStatusMapping(carrier_id=cid, **m.model_dump()))
    audit.record(db, actor, "carrier.mappings_updated", "carrier", c.id, f"{len(body)} status mappings for {c.code}")
    db.commit()
    return {"count": len(body)}


@router.post("/carriers/{cid}/sync/{sid}")
def sync_one(cid: uuid.UUID, sid: uuid.UUID, actor: Actor = Depends(require("carriers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Carrier, cid, "Carrier")
    s = db.execute(select(Shipment).where(Shipment.id == sid).with_for_update()).scalar_one_or_none()
    if s is None or s.carrier_id != c.id:
        raise NotFound("Shipment")
    result = carrier_sync.sync_shipment(db, s, c)
    db.commit()
    return result


@router.get("/integrations/health")
def integrations_health(actor: Actor = Depends(require("settings.view", "carriers.view", any_of=True)), db: Session = Depends(get_db)):
    s = get_settings()
    ok, detail = get_storage().health()
    carriers = [{"code": c.code, "name": c.name, "adapter": c.adapter, "sync_enabled": c.sync_enabled,
                 "configured": get_adapter(c.adapter).is_configured(), "last_sync_success_at": c.last_sync_success_at,
                 "last_sync_error": c.last_sync_error, "consecutive_failures": c.consecutive_failures}
                for c in db.execute(select(Carrier).order_by(Carrier.name)).scalars()]
    failed = db.scalar(select(Notification.id).where(Notification.status == "failed").limit(1))
    return {
        "storage": {"backend": s.storage_backend, "ok": ok, "detail": detail},
        "email": {"provider": s.email_provider, "note": "console provider only logs messages; nothing is emailed" if s.email_provider == "console" else None,
                  "has_failed_messages": failed is not None},
        "sms": {"provider": s.sms_provider, "status": "not implemented"},
        "ai_assistant": {"enabled": s.ai_assistant_enabled, "provider": s.ai_provider,
                         "external_customer_data": s.ai_allow_customer_data_external},
        "carriers": carriers,
        "rate_limit_store": "redis" if s.redis_url else "in-process (single worker only)",
    }


# ---------------- Notifications ----------------

class TemplateIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    is_active: bool = True
    requires_approval: bool = False


class ManualNotificationIn(BaseModel):
    customer_id: uuid.UUID
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    recipient: str | None = Field(default=None, max_length=254)


@router.get("/notifications")
def list_notifications(status: str | None = None, event: str | None = None, q: str | None = Query(None, max_length=100),
                       p: PageParams = Depends(page_params), actor: Actor = Depends(require("notifications.view")), db: Session = Depends(get_db)):
    stmt = select(Notification)
    if status:
        stmt = stmt.where(Notification.status.in_(status.split(",")))
    if event:
        stmt = stmt.where(Notification.event == event)
    if q:
        stmt = stmt.where(or_(Notification.recipient.ilike(like(q)), Notification.subject.ilike(like(q))))
    stmt = stmt.order_by(Notification.created_at.desc())

    def out(n: Notification) -> dict:
        d = {c.key: getattr(n, c.key) for c in Notification.__table__.columns if c.key != "dedupe_key"}
        if n.event in ("password_reset", "portal_invitation"):
            d["body"] = "[hidden: contains a one-time link]"
        return d

    return paginate(db, stmt, p, out)


@router.get("/notifications/{nid}/log")
def notification_log(nid: uuid.UUID, actor: Actor = Depends(require("notifications.view")), db: Session = Depends(get_db)):
    return [{"attempt": l.attempt, "outcome": l.outcome, "detail": l.detail, "at": l.at}
            for l in db.execute(select(NotificationDeliveryLog).where(NotificationDeliveryLog.notification_id == nid)
                                .order_by(NotificationDeliveryLog.attempt)).scalars()]


@router.post("/notifications/{nid}/approve")
def approve_notification(nid: uuid.UUID, actor: Actor = Depends(require("notifications.approve")), db: Session = Depends(get_db)):
    n = notification_service.approve(db, nid, actor)
    return {"id": n.id, "status": n.status}


@router.post("/notifications/{nid}/cancel")
def cancel_notification(nid: uuid.UUID, actor: Actor = Depends(require("notifications.send")), db: Session = Depends(get_db)):
    n = notification_service.cancel(db, nid, actor)
    return {"id": n.id, "status": n.status}


@router.post("/notifications/{nid}/retry")
def retry_notification(nid: uuid.UUID, actor: Actor = Depends(require("notifications.send")), db: Session = Depends(get_db)):
    n = get_or_404(db, Notification, nid, "Notification")
    if n.status != "failed":
        raise ValidationFailed("Only failed notifications can be retried")
    n.status, n.attempts, n.next_attempt_at = "queued", 0, datetime.now().astimezone()
    audit.record(db, actor, "notification.retry", "notification", n.id, "Manual retry")
    db.commit()
    return {"id": n.id, "status": n.status}


@router.post("/notifications/send", status_code=201)
def send_manual(body: ManualNotificationIn, actor: Actor = Depends(require("notifications.send")), db: Session = Depends(get_db)):
    from app.models import Customer

    c = get_or_404(db, Customer, body.customer_id, "Customer")
    recipient = (body.recipient or c.email or "").lower()
    if not recipient:
        raise ValidationFailed("Customer has no email address")
    allowed = {e.lower() for e in [c.email] + [x.email for x in c.contacts] if e}
    if recipient not in allowed:
        raise ValidationFailed("Recipient must be one of the customer's registered email addresses")
    needs_approval = not actor.has("notifications.approve")
    n = Notification(event="manual", channel="email", recipient=recipient, customer_id=c.id, subject=body.subject, body=body.body,
                     status="pending_approval" if needs_approval else "queued", attempts=0,
                     next_attempt_at=datetime.now().astimezone(), created_at=datetime.now().astimezone(), created_by_id=actor.id)
    db.add(n)
    db.flush()
    audit.record(db, actor, "notification.manual", "customer", c.id, f"Manual email to {recipient}: {body.subject[:80]}")
    db.commit()
    return {"id": n.id, "status": n.status}


@router.get("/notification-templates")
def list_templates(actor: Actor = Depends(require("notifications.view")), db: Session = Depends(get_db)):
    return {"events": notification_service.EVENTS,
            "templates": [{c.key: getattr(t, c.key) for c in NotificationTemplate.__table__.columns}
                          for t in db.execute(select(NotificationTemplate).order_by(NotificationTemplate.event)).scalars()]}


@router.put("/notification-templates/{event}")
def put_template(event: str, body: TemplateIn, actor: Actor = Depends(require("notifications.manage_templates")), db: Session = Depends(get_db)):
    if event not in notification_service.EVENTS:
        raise ValidationFailed("Unknown event")
    t = db.execute(select(NotificationTemplate).where(NotificationTemplate.event == event, NotificationTemplate.channel == "email")).scalar_one_or_none()
    before = audit.snapshot(t) if t else None
    if t is None:
        t = NotificationTemplate(event=event, channel="email", **body.model_dump())
        db.add(t)
    else:
        for k, v in body.model_dump().items():
            setattr(t, k, v)
    db.flush()
    b, a = audit.diff(before or {}, audit.snapshot(t))
    audit.record(db, actor, "notification.template_saved", "notification_template", event, f"Template {event} saved", before=b, after=a)
    db.commit()
    return {"event": event}


# ---------------- Audit ----------------

@router.get("/audit-logs")
def audit_logs(action: str | None = Query(None, max_length=60), entity_type: str | None = Query(None, max_length=40),
               entity_id: str | None = Query(None, max_length=64), actor_id: uuid.UUID | None = None, q: str | None = Query(None, max_length=100),
               date_from: date | None = None, date_to: date | None = None, p: PageParams = Depends(page_params),
               actor: Actor = Depends(require("audit.view")), db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(like(action)))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if q:
        stmt = stmt.where(or_(AuditLog.summary.ilike(like(q)), AuditLog.actor_label.ilike(like(q))))
    if date_from:
        stmt = stmt.where(AuditLog.at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.at < datetime.combine(date_to, datetime.max.time()))
    stmt = stmt.order_by(AuditLog.at.desc(), AuditLog.id.desc())
    return paginate(db, stmt, p, lambda r: {"id": r.id, "at": r.at, "actor_type": r.actor_type, "actor_label": r.actor_label,
                                            "action": r.action, "entity_type": r.entity_type, "entity_id": r.entity_id,
                                            "summary": r.summary, "before": r.before, "after": r.after, "ip": r.ip,
                                            "request_id": r.request_id})
