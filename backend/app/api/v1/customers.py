"""Customer accounts, contacts, addresses, activity timeline, import/export and portal access."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import BaseModel, EmailStr, Field, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, csv_response, get_or_404, like, page_params, paginate
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.security import hash_token, new_opaque_token
from app.models import (Activity, Claim, Customer, CustomerAddress, CustomerContact, Invoice, PortalInvitation,
                        PortalMembership, PortalUser, Quotation, Shipment, SupportTicket, User)
from app.schemas.common import CountryCode, CurrencyCode, Phone
from app.services import audit, finance_service, notification_service
from app.services.audit import Actor

router = APIRouter(prefix="/customers", tags=["customers"])

SENSITIVE = ("tax_id", "credit_terms_days", "credit_limit", "credit_hold", "credit_hold_reason", "internal_notes", "billing_cycle")
STATUSES = ("prospect", "active", "on_hold", "inactive")


class CustomerBase(BaseModel):
    customer_type: Literal["individual", "company"]
    display_name: str = Field(min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=200)
    primary_contact_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: Phone = None
    country_code: CountryCode | None = None
    preferred_currency: CurrencyCode = "INR"
    status: Literal["prospect", "active", "on_hold", "inactive"] = "active"
    category: str | None = Field(default=None, max_length=50)
    account_owner_id: uuid.UUID | None = None
    rate_card_id: uuid.UUID | None = None
    email_opt_in: bool = True
    sms_opt_in: bool = False
    whatsapp_opt_in: bool = False
    # restricted
    tax_id: str | None = Field(default=None, max_length=50)
    credit_terms_days: int | None = Field(default=None, ge=0, le=365)
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    billing_cycle: Literal["per_shipment", "weekly", "monthly"] | None = None
    internal_notes: str | None = Field(default=None, max_length=5000)


class CustomerCreate(CustomerBase):
    allow_duplicate: bool = False


class CustomerUpdate(BaseModel):
    version: int
    customer_type: Literal["individual", "company"] | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=200)
    primary_contact_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: Phone = None
    country_code: CountryCode | None = None
    preferred_currency: CurrencyCode | None = None
    status: Literal["prospect", "active", "on_hold", "inactive"] | None = None
    category: str | None = Field(default=None, max_length=50)
    account_owner_id: uuid.UUID | None = None
    rate_card_id: uuid.UUID | None = None
    email_opt_in: bool | None = None
    sms_opt_in: bool | None = None
    whatsapp_opt_in: bool | None = None
    tax_id: str | None = Field(default=None, max_length=50)
    credit_terms_days: int | None = Field(default=None, ge=0, le=365)
    credit_limit: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    credit_hold: bool | None = None
    credit_hold_reason: str | None = Field(default=None, max_length=255)
    billing_cycle: Literal["per_shipment", "weekly", "monthly"] | None = None
    internal_notes: str | None = Field(default=None, max_length=5000)


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: Phone = None
    role: str | None = Field(default=None, max_length=50)
    is_billing: bool = False


class AddressIn(BaseModel):
    kind: Literal["billing", "pickup", "delivery"]
    label: str | None = Field(default=None, max_length=80)
    contact_name: str | None = Field(default=None, max_length=150)
    phone: Phone = None
    line1: str = Field(min_length=1, max_length=200)
    line2: str | None = Field(default=None, max_length=200)
    city: str = Field(min_length=1, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country_code: CountryCode
    is_default: bool = False


class ActivityIn(BaseModel):
    kind: Literal["note", "call", "email", "meeting"]
    body: str = Field(min_length=1, max_length=5000)
    occurred_at: datetime | None = None


class InviteIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=150)
    role: Literal["admin", "member"] = "member"
    can_view_invoices: bool = False


class MembershipUpdate(BaseModel):
    is_active: bool | None = None
    role: Literal["admin", "member"] | None = None
    can_view_invoices: bool | None = None
    can_book: bool | None = None


def customer_out(c: Customer, actor: Actor, db: Session | None = None) -> dict:
    d = {k: getattr(c, k) for k in (
        "id", "code", "customer_type", "display_name", "legal_name", "primary_contact_name", "email", "phone",
        "country_code", "preferred_currency", "status", "category", "account_owner_id", "rate_card_id",
        "email_opt_in", "sms_opt_in", "whatsapp_opt_in", "archived_at", "version", "created_at", "updated_at")}
    if actor.has("customers.view_sensitive"):
        d.update({k: getattr(c, k) for k in SENSITIVE})
    d["contacts"] = [{k: getattr(x, k) for k in ("id", "name", "email", "phone", "role", "is_billing")} for x in c.contacts]
    d["addresses"] = [{k: getattr(x, k) for k in ("id", "kind", "label", "contact_name", "phone", "line1", "line2", "city", "state",
                                                     "postal_code", "country_code", "is_default")} for x in c.addresses]
    return d


def find_duplicates(db: Session, email: str | None, phone: str | None, name: str | None, exclude: uuid.UUID | None = None) -> list[Customer]:
    conds = []
    if email:
        conds.append(func.lower(Customer.email) == email.lower())
    if phone:
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) >= 7:
            conds.append(func.regexp_replace(Customer.phone, "[^0-9]", "", "g").like("%" + digits[-9:]))
    if name and len(name.strip()) >= 3:
        conds.append(func.lower(Customer.display_name) == name.strip().lower())
    if not conds:
        return []
    stmt = select(Customer).where(or_(*conds), Customer.archived_at.is_(None))
    if exclude:
        stmt = stmt.where(Customer.id != exclude)
    return list(db.execute(stmt.limit(10)).scalars().all())


def create_customer(db: Session, actor: Actor, body: CustomerBase, allow_duplicate: bool = False) -> Customer:
    from app.services.references import next_reference

    if not allow_duplicate:
        dups = find_duplicates(db, body.email, body.phone, body.display_name)
        if dups:
            raise Conflict("Possible duplicate customer found", details=[{"id": str(d.id), "code": d.code, "name": d.display_name,
                                                                        "email": d.email, "phone": d.phone} for d in dups],
                           code="possible_duplicate")
    data = body.model_dump(exclude={"allow_duplicate"})
    if not actor.has("customers.view_sensitive"):
        for k in SENSITIVE:
            data.pop(k, None)
    if not actor.has("credit.manage"):
        for k in ("credit_limit", "credit_terms_days"):
            data.pop(k, None)
    data = {k: v for k, v in data.items() if v is not None}
    c = Customer(code=next_reference(db, "customer", with_year=False), **data)
    if c.email:
        c.email = c.email.lower()
    db.add(c)
    db.flush()
    audit.record(db, actor, "customer.created", "customer", c.id, f"Created customer {c.code} {c.display_name}",
                 after=audit.snapshot(c))
    return c


@router.get("")
def list_customers(q: str | None = Query(None, max_length=100), status: str | None = None, owner_id: uuid.UUID | None = None,
                   archived: bool = False, p: PageParams = Depends(page_params), actor: Actor = Depends(require("customers.view")),
                   db: Session = Depends(get_db)):
    stmt = select(Customer)
    stmt = stmt.where(Customer.archived_at.is_not(None)) if archived else stmt.where(Customer.archived_at.is_(None))
    if q:
        stmt = stmt.where(or_(Customer.code.ilike(like(q)), Customer.display_name.ilike(like(q)), Customer.legal_name.ilike(like(q)),
                              Customer.email.ilike(like(q)), Customer.phone.ilike(like(q))))
    if status:
        stmt = stmt.where(Customer.status == status)
    if owner_id:
        stmt = stmt.where(Customer.account_owner_id == owner_id)
    stmt = apply_sort(stmt, Customer, p.sort, {"display_name", "code", "created_at", "status"}, Customer.display_name)
    return paginate(db, stmt, p, lambda c: customer_out(c, actor))


@router.get("/duplicates")
def duplicates(email: str | None = Query(None, max_length=254), phone: str | None = Query(None, max_length=40),
               name: str | None = Query(None, max_length=200), actor: Actor = Depends(require("customers.view")),
               db: Session = Depends(get_db)):
    return [{"id": d.id, "code": d.code, "display_name": d.display_name, "email": d.email, "phone": d.phone}
            for d in find_duplicates(db, email, phone, name)]


@router.get("/export")
def export_customers(actor: Actor = Depends(require("customers.export")), db: Session = Depends(get_db)):
    sensitive = actor.has("customers.view_sensitive")
    header = ["code", "customer_type", "display_name", "legal_name", "primary_contact_name", "email", "phone", "country_code",
              "preferred_currency", "status", "category"] + (["tax_id", "credit_terms_days", "credit_limit"] if sensitive else [])
    audit.record(db, actor, "customer.exported", "customer", None, f"Exported customers (sensitive={sensitive})")
    db.commit()
    rows = db.execute(select(Customer).where(Customer.archived_at.is_(None)).order_by(Customer.code)).scalars()
    return csv_response("customers.csv", header, ([getattr(c, h) for h in header] for c in rows))


@router.post("/import")
def import_customers(file: UploadFile = File(...), dry_run: bool = Query(True), actor: Actor = Depends(require("customers.manage")),
                     db: Session = Depends(get_db)):
    """CSV import with per-row validation and duplicate detection. Use dry_run=true to preview."""
    raw = file.file.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValidationFailed("Import file too large (max 2 MB)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationFailed("File must be UTF-8 CSV")
    reader = csv.DictReader(io.StringIO(text))
    required = {"customer_type", "display_name"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise ValidationFailed(f"CSV must include columns: {sorted(required)}")
    results, created = [], 0
    allowed = set(CustomerBase.model_fields) - set(SENSITIVE)
    for i, row in enumerate(reader, start=2):
        if i > 2001:
            results.append({"row": i, "status": "skipped", "message": "Row limit (2000) reached"})
            break
        data = {k: (v.strip() or None) for k, v in row.items() if k in allowed and v is not None}
        try:
            body = CustomerBase(**{k: v for k, v in data.items() if v is not None})
        except ValidationError as e:
            results.append({"row": i, "status": "invalid", "message": "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())})
            continue
        dups = find_duplicates(db, body.email, body.phone, body.display_name)
        if dups:
            results.append({"row": i, "status": "duplicate", "message": f"Matches {dups[0].code} {dups[0].display_name}"})
            continue
        if not dry_run:
            c = create_customer(db, actor, body, allow_duplicate=True)
            results.append({"row": i, "status": "created", "message": c.code})
            created += 1
        else:
            results.append({"row": i, "status": "valid", "message": ""})
    if not dry_run:
        audit.record(db, actor, "customer.imported", "customer", None, f"Imported {created} customers")
        db.commit()
    return {"dry_run": dry_run, "created": created, "rows": results}


@router.post("", status_code=201)
def create(body: CustomerCreate, actor: Actor = Depends(require("customers.manage")), db: Session = Depends(get_db)):
    c = create_customer(db, actor, body, body.allow_duplicate)
    db.commit()
    return customer_out(c, actor)


@router.get("/{customer_id}")
def get_customer(customer_id: uuid.UUID, actor: Actor = Depends(require("customers.view")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    out = customer_out(c, actor)
    counts = {
        "shipments": db.scalar(select(func.count()).where(Shipment.customer_id == c.id)),
        "open_quotations": db.scalar(select(func.count()).where(Quotation.customer_id == c.id,
                                                                Quotation.status.in_(["draft", "pending_approval", "approved", "sent"]))),
        "open_tickets": db.scalar(select(func.count()).where(SupportTicket.customer_id == c.id,
                                                             SupportTicket.status.notin_(["resolved", "closed"]))),
        "open_claims": db.scalar(select(func.count()).where(Claim.customer_id == c.id, Claim.status.notin_(["closed", "rejected", "withdrawn"]))),
    }
    out["counts"] = counts
    if actor.has("invoices.view"):
        out["outstanding"] = finance_service.customer_outstanding(db, c.id)
    owner = db.get(User, c.account_owner_id) if c.account_owner_id else None
    out["account_owner_name"] = owner.full_name if owner else None
    return out


@router.patch("/{customer_id}")
def update_customer(customer_id: uuid.UUID, body: CustomerUpdate,
                    actor: Actor = Depends(require("customers.manage", "credit.manage", any_of=True)), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    credit_fields = {"credit_limit", "credit_terms_days", "credit_hold", "credit_hold_reason", "billing_cycle"}
    if not actor.has("customers.manage") and set(body.model_dump(exclude_unset=True, exclude={"version"})) - credit_fields:
        raise Forbidden("You can only change credit settings on this customer")
    if c.version != body.version:
        raise Conflict("This customer was changed by someone else. Reload and try again.", code="stale_record")
    before = audit.snapshot(c)
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    restricted = set(SENSITIVE) | {"credit_hold", "credit_hold_reason"}
    if not actor.has("customers.view_sensitive") and restricted & set(data):
        raise ValidationFailed("You cannot edit restricted customer fields")
    if not actor.has("credit.manage") and {"credit_limit", "credit_terms_days", "credit_hold", "credit_hold_reason"} & set(data):
        raise ValidationFailed("Credit settings require credit management permission")
    if "email" in data and data["email"]:
        data["email"] = data["email"].lower()
    for k, v in data.items():
        setattr(c, k, v)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(c))
    audit.record(db, actor, "customer.updated", "customer", c.id, f"Updated {c.code}", before=b, after=a)
    db.commit()
    return customer_out(c, actor)


@router.post("/{customer_id}/archive")
def archive(customer_id: uuid.UUID, actor: Actor = Depends(require("customers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    c.archived_at = datetime.now(timezone.utc)
    audit.record(db, actor, "customer.archived", "customer", c.id, f"Archived {c.code}")
    db.commit()
    return customer_out(c, actor)


@router.post("/{customer_id}/restore")
def restore(customer_id: uuid.UUID, actor: Actor = Depends(require("customers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    c.archived_at = None
    audit.record(db, actor, "customer.restored", "customer", c.id, f"Restored {c.code}")
    db.commit()
    return customer_out(c, actor)


# ---- contacts & addresses ----

@router.post("/{customer_id}/contacts", status_code=201)
def add_contact(customer_id: uuid.UUID, body: ContactIn, actor: Actor = Depends(require("customers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    x = CustomerContact(customer_id=c.id, **body.model_dump())
    db.add(x)
    db.flush()
    audit.record(db, actor, "customer.contact_added", "customer", c.id, f"Contact {x.name} added")
    db.commit()
    return {"id": x.id}


@router.delete("/{customer_id}/contacts/{contact_id}")
def delete_contact(customer_id: uuid.UUID, contact_id: uuid.UUID, actor: Actor = Depends(require("customers.manage")),
                   db: Session = Depends(get_db)):
    x = db.get(CustomerContact, contact_id)
    if x is None or x.customer_id != customer_id:
        raise NotFound("Contact")
    audit.record(db, actor, "customer.contact_removed", "customer", customer_id, f"Contact {x.name} removed", before=audit.snapshot(x))
    db.delete(x)
    db.commit()
    return {"message": "Removed"}


@router.post("/{customer_id}/addresses", status_code=201)
def add_address(customer_id: uuid.UUID, body: AddressIn, actor: Actor = Depends(require("customers.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    if body.is_default:
        for a in c.addresses:
            if a.kind == body.kind:
                a.is_default = False
    x = CustomerAddress(customer_id=c.id, **body.model_dump())
    db.add(x)
    db.flush()
    audit.record(db, actor, "customer.address_added", "customer", c.id, f"{body.kind} address added")
    db.commit()
    return {"id": x.id}


@router.delete("/{customer_id}/addresses/{address_id}")
def delete_address(customer_id: uuid.UUID, address_id: uuid.UUID, actor: Actor = Depends(require("customers.manage")),
                   db: Session = Depends(get_db)):
    x = db.get(CustomerAddress, address_id)
    if x is None or x.customer_id != customer_id:
        raise NotFound("Address")
    audit.record(db, actor, "customer.address_removed", "customer", customer_id, "Address removed", before=audit.snapshot(x))
    db.delete(x)
    db.commit()
    return {"message": "Removed"}


# ---- activity timeline ----

@router.get("/{customer_id}/activities")
def activities(customer_id: uuid.UUID, actor: Actor = Depends(require("customers.view")), db: Session = Depends(get_db)):
    rows = db.execute(select(Activity, User.full_name).outerjoin(User, User.id == Activity.actor_id)
                      .where(Activity.entity_type == "customer", Activity.entity_id == customer_id)
                      .order_by(Activity.occurred_at.desc()).limit(200)).all()
    return [{"id": a.id, "kind": a.kind, "body": a.body, "occurred_at": a.occurred_at, "actor_name": n} for a, n in rows]


@router.post("/{customer_id}/activities", status_code=201)
def add_activity(customer_id: uuid.UUID, body: ActivityIn, actor: Actor = Depends(require("customers.manage")),
                 db: Session = Depends(get_db)):
    get_or_404(db, Customer, customer_id, "Customer")
    a = Activity(entity_type="customer", entity_id=customer_id, kind=body.kind, body=body.body,
                 occurred_at=body.occurred_at or datetime.now(timezone.utc), actor_id=actor.id)
    db.add(a)
    db.commit()
    return {"id": a.id}


# ---- related records ----

@router.get("/{customer_id}/statement")
def statement(customer_id: uuid.UUID, actor: Actor = Depends(require("invoices.view")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    return finance_service.customer_statement(db, c)


@router.get("/{customer_id}/history")
def history(customer_id: uuid.UUID, actor: Actor = Depends(require("customers.view")), db: Session = Depends(get_db)):
    get_or_404(db, Customer, customer_id, "Customer")
    out: dict = {}
    if actor.has("shipments.view"):
        out["shipments"] = [{"id": s.id, "reference": s.reference, "tracking_number": s.tracking_number, "status": s.current_status,
                             "destination": f"{s.destination_city}, {s.destination_country}", "created_at": s.created_at}
                            for s in db.execute(select(Shipment).where(Shipment.customer_id == customer_id)
                                                .order_by(Shipment.created_at.desc()).limit(50)).scalars()]
    if actor.has("quotations.view"):
        out["quotations"] = [{"id": q.id, "reference": q.reference, "status": q.status, "total": q.total, "currency": q.currency,
                              "created_at": q.created_at}
                             for q in db.execute(select(Quotation).where(Quotation.customer_id == customer_id)
                                                 .order_by(Quotation.created_at.desc()).limit(50)).scalars()]
    if actor.has("invoices.view"):
        out["invoices"] = [{"id": i.id, "number": i.number, "status": i.status, "total": i.total, "currency": i.currency,
                            "due_date": i.due_date}
                           for i in db.execute(select(Invoice).where(Invoice.customer_id == customer_id)
                                               .order_by(Invoice.created_at.desc()).limit(50)).scalars()]
    if actor.has("tickets.view"):
        out["tickets"] = [{"id": t.id, "reference": t.reference, "subject": t.subject, "status": t.status, "created_at": t.created_at}
                          for t in db.execute(select(SupportTicket).where(SupportTicket.customer_id == customer_id)
                                              .order_by(SupportTicket.created_at.desc()).limit(50)).scalars()]
    if actor.has("claims.view"):
        out["claims"] = [{"id": c.id, "reference": c.reference, "status": c.status, "claimed_amount": c.claimed_amount,
                          "currency": c.currency}
                         for c in db.execute(select(Claim).where(Claim.customer_id == customer_id)
                                             .order_by(Claim.created_at.desc()).limit(50)).scalars()]
    return out


# ---- portal access ----

@router.get("/{customer_id}/portal-users")
def portal_users(customer_id: uuid.UUID, actor: Actor = Depends(require("customers.view")), db: Session = Depends(get_db)):
    rows = db.execute(select(PortalMembership, PortalUser).join(PortalUser, PortalUser.id == PortalMembership.portal_user_id)
                      .where(PortalMembership.customer_id == customer_id)).all()
    invites = db.execute(select(PortalInvitation).where(PortalInvitation.customer_id == customer_id,
                                                        PortalInvitation.accepted_at.is_(None), PortalInvitation.revoked_at.is_(None))).scalars()
    return {
        "members": [{"membership_id": m.id, "email": u.email, "full_name": u.full_name, "role": m.role, "is_active": m.is_active,
                     "can_view_invoices": m.can_view_invoices, "can_book": m.can_book, "last_login_at": u.last_login_at}
                    for m, u in rows],
        "pending_invitations": [{"id": i.id, "email": i.email, "full_name": i.full_name, "expires_at": i.expires_at} for i in invites],
    }


@router.post("/{customer_id}/portal-invitations", status_code=201)
def invite(customer_id: uuid.UUID, body: InviteIn, actor: Actor = Depends(require("portal_users.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, Customer, customer_id, "Customer")
    s = get_settings()
    token = new_opaque_token()
    inv = PortalInvitation(customer_id=c.id, email=body.email.lower(), full_name=body.full_name, role=body.role,
                           can_view_invoices=body.can_view_invoices, token_hash=hash_token(token),
                           expires_at=datetime.now(timezone.utc) + timedelta(hours=s.portal_invite_token_hours), invited_by_id=actor.id)
    db.add(inv)
    db.flush()
    link = f"{s.frontend_base_url}/portal/accept-invite?token={token}"
    notification_service.enqueue_direct(
        db, "portal_invitation", inv.email, "You have been invited to the Flyer Worldwide Express customer portal",
        f"Hello {body.full_name},\n\nYou have been invited to access shipments for {c.display_name}.\n"
        f"Set your password within {s.portal_invite_token_hours} hours:\n\n{link}\n", None, customer_id=c.id, actor=actor)
    audit.record(db, actor, "portal.invitation_sent", "customer", c.id, f"Invited {inv.email} ({body.role})")
    db.commit()
    return {"id": inv.id, "expires_at": inv.expires_at}


@router.post("/{customer_id}/portal-invitations/{invitation_id}/revoke")
def revoke_invite(customer_id: uuid.UUID, invitation_id: uuid.UUID, actor: Actor = Depends(require("portal_users.manage")),
                  db: Session = Depends(get_db)):
    inv = db.get(PortalInvitation, invitation_id)
    if inv is None or inv.customer_id != customer_id:
        raise NotFound("Invitation")
    inv.revoked_at = datetime.now(timezone.utc)
    audit.record(db, actor, "portal.invitation_revoked", "customer", customer_id, f"Revoked invite {inv.email}")
    db.commit()
    return {"message": "Revoked"}


@router.patch("/{customer_id}/portal-users/{membership_id}")
def update_membership(customer_id: uuid.UUID, membership_id: uuid.UUID, body: MembershipUpdate,
                      actor: Actor = Depends(require("portal_users.manage")), db: Session = Depends(get_db)):
    m = db.get(PortalMembership, membership_id)
    if m is None or m.customer_id != customer_id:
        raise NotFound("Portal user")
    before = audit.snapshot(m)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(m))
    audit.record(db, actor, "portal.membership_updated", "customer", customer_id, "Portal access changed", before=b, after=a)
    db.commit()
    return {"message": "Updated"}


_ = (date, STATUSES)
