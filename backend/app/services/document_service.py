"""Document upload/download with validation, versioning, private storage and access logging."""
from __future__ import annotations

import hashlib
import uuid
from datetime import date, datetime, timedelta, timezone

import filetype
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.integrations.storage.backends import get_storage, new_storage_key
from app.models import (Claim, CustomsDocumentRequirement, Document, DocumentAccessLog, DocumentRequest, DocumentType,
                        Shipment, SupportTicket)
from app.services import audit, settings_service
from app.services.audit import Actor

EXT_FOR_MIME = {"application/pdf": {".pdf"}, "image/jpeg": {".jpg", ".jpeg"}, "image/png": {".png"}, "image/webp": {".webp"}}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def validate_file(db: Session, filename: str, data: bytes) -> str:
    s = get_settings()
    if not data:
        raise ValidationFailed("File is empty")
    if len(data) > s.upload_max_bytes:
        raise ValidationFailed(f"File exceeds the {s.upload_max_bytes // (1024 * 1024)} MB limit")
    allowed = set(settings_service.get_setting(db, "upload_allowed_types"))
    kind = filetype.guess(data)
    sniffed = kind.mime if kind else None
    if sniffed not in allowed or sniffed not in EXT_FOR_MIME:
        raise ValidationFailed("Unsupported file type. Allowed: PDF, JPEG, PNG, WEBP.")
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in EXT_FOR_MIME[sniffed]:
        raise ValidationFailed("File extension does not match its contents")
    if sniffed == "application/pdf" and (b"/JavaScript" in data or b"/JS" in data or b"/Launch" in data):
        raise ValidationFailed("PDF files containing scripts or launch actions are not accepted")
    return sniffed


def safe_name(filename: str) -> str:
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(c for c in base if c.isalnum() or c in "._- ()").strip(". ")
    return (cleaned or "document")[:200]


def can_view(actor: Actor, doc: Document) -> bool:
    if doc.deleted_at:
        return False
    if actor.type == "staff":
        if doc.is_sensitive:
            return actor.has("documents.view_sensitive")
        return actor.has("documents.view") or actor.has("tasks.field") and doc.uploaded_by_user_id == actor.id
    if actor.type == "portal":
        return doc.customer_id in actor.customer_ids and (doc.customer_visible or doc.uploaded_by_portal_user_id == actor.id)
    return False


def upload(db: Session, actor: Actor, *, filename: str, data: bytes, document_type_code: str, shipment_id: uuid.UUID | None = None,
           claim_id: uuid.UUID | None = None, ticket_id: uuid.UUID | None = None, customer_visible: bool | None = None,
           expires_on: date | None = None, supersedes_id: uuid.UUID | None = None) -> Document:
    dt = db.get(DocumentType, document_type_code)
    if dt is None or not dt.is_active:
        raise ValidationFailed("Unknown document type")
    customer_id = None
    if shipment_id:
        s = db.get(Shipment, shipment_id)
        if s is None:
            raise NotFound("Shipment")
        customer_id = s.customer_id
    if claim_id:
        c = db.get(Claim, claim_id)
        if c is None:
            raise NotFound("Claim")
        customer_id, shipment_id = c.customer_id, shipment_id or c.shipment_id
    if ticket_id:
        t = db.get(SupportTicket, ticket_id)
        if t is None:
            raise NotFound("Ticket")
        customer_id = t.customer_id
    if customer_id is None:
        raise ValidationFailed("A document must be linked to a shipment, claim or ticket")
    if actor.type == "portal":
        if customer_id not in actor.customer_ids:
            raise NotFound("Shipment")
        if not dt.customer_uploadable:
            raise Forbidden("This document type cannot be uploaded from the portal")
    mime = validate_file(db, filename, data)
    version_no, prev = 1, None
    if supersedes_id:
        prev = db.get(Document, supersedes_id)
        if prev is None or prev.customer_id != customer_id or prev.document_type_code != document_type_code:
            raise ValidationFailed("Invalid document to replace")
        prev.is_current = False
        version_no = prev.version_no + 1
    key = new_storage_key(document_type_code)
    get_storage().put(key, data, mime)
    retention = (date.today() + timedelta(days=dt.retention_days)) if dt.retention_days else None
    doc = Document(customer_id=customer_id, shipment_id=shipment_id, claim_id=claim_id, ticket_id=ticket_id,
                   document_type_code=dt.code, original_filename=safe_name(filename), storage_key=key, content_type=mime,
                   size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), version_no=version_no,
                   supersedes_id=prev.id if prev else None, is_sensitive=dt.is_sensitive,
                   customer_visible=True if actor.type == "portal" else (dt.customer_visible if customer_visible is None else customer_visible),
                   review_status="pending", uploaded_by_user_id=actor.user_id, uploaded_by_portal_user_id=actor.portal_user_id,
                   uploaded_at=_now(), expires_on=expires_on, retention_until=retention)
    db.add(doc)
    db.flush()
    db.add(DocumentAccessLog(document_id=doc.id, actor_type=actor.type, actor_id=actor.id, action="upload", at=_now(), ip=actor.ip))
    if shipment_id:
        for req in db.execute(select(DocumentRequest).where(DocumentRequest.shipment_id == shipment_id,
                                                            DocumentRequest.document_type_code == dt.code,
                                                            DocumentRequest.status == "open")).scalars():
            req.status, req.fulfilled_document_id, req.fulfilled_at = "fulfilled", doc.id, _now()
    audit.record(db, actor, "document.uploaded", "document", doc.id, f"{dt.code} '{doc.original_filename}' v{version_no}")
    return doc


def get_for_download(db: Session, actor: Actor, doc_id: uuid.UUID) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or not can_view(actor, doc):
        raise NotFound("Document")  # 404 rather than 403 to avoid confirming existence
    db.add(DocumentAccessLog(document_id=doc.id, actor_type=actor.type, actor_id=actor.id, action="download", at=_now(), ip=actor.ip))
    if doc.is_sensitive:
        audit.record(db, actor, "document.downloaded", "document", doc.id, f"Sensitive {doc.document_type_code} downloaded")
    db.commit()
    return doc


def checklist(db: Session, shipment: Shipment) -> list[dict]:
    reqs = db.execute(select(CustomsDocumentRequirement).where(
        CustomsDocumentRequirement.is_active.is_(True),
        (CustomsDocumentRequirement.destination_country.is_(None)) | (CustomsDocumentRequirement.destination_country == shipment.destination_country),
        (CustomsDocumentRequirement.service_id.is_(None)) | (CustomsDocumentRequirement.service_id == shipment.service_id),
    )).scalars().all()
    docs = db.execute(select(Document).where(Document.shipment_id == shipment.id, Document.is_current.is_(True),
                                             Document.deleted_at.is_(None))).scalars().all()
    out, seen = [], set()
    for r in reqs:
        if r.document_type_code in seen:
            continue
        if r.min_declared_value is not None and shipment.declared_value < r.min_declared_value:
            continue
        seen.add(r.document_type_code)
        matches = [d for d in docs if d.document_type_code == r.document_type_code]
        approved = any(d.review_status == "approved" for d in matches)
        out.append({"document_type_code": r.document_type_code, "mandatory": r.is_mandatory, "notes": r.notes,
                    "status": "approved" if approved else ("uploaded" if matches else "missing"),
                    "document_ids": [str(d.id) for d in matches]})
    return out
