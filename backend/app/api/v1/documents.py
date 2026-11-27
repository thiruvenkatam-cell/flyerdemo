"""Document centre endpoints (staff)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_staff_actor, require
from app.api.v1._util import get_or_404
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.integrations.storage.backends import get_storage
from app.models import Document, DocumentAccessLog, DocumentType, PickupTask, Shipment, User
from app.services import audit, document_service
from app.services.audit import Actor

router = APIRouter(prefix="/documents", tags=["documents"])


class ReviewIn(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=255)
    customer_visible: bool | None = None


def doc_out(d: Document, names: dict | None = None) -> dict:
    out = {c.key: getattr(d, c.key) for c in Document.__table__.columns if c.key not in ("storage_key",)}
    if names is not None:
        out["uploaded_by_name"] = names.get(d.uploaded_by_user_id) or ("Customer portal" if d.uploaded_by_portal_user_id else None)
    return out


def _field_agent_can_upload(db: Session, actor: Actor, shipment_id: uuid.UUID | None) -> bool:
    if not actor.has("tasks.field") or not shipment_id:
        return False
    s = db.get(Shipment, shipment_id)
    if s and s.delivery_agent_id == actor.id:
        return True
    return db.execute(select(PickupTask.id).where(PickupTask.shipment_id == shipment_id, PickupTask.assigned_user_id == actor.id)).first() is not None


@router.get("")
def list_documents(shipment_id: uuid.UUID | None = None, claim_id: uuid.UUID | None = None, ticket_id: uuid.UUID | None = None,
                   customer_id: uuid.UUID | None = None, include_history: bool = False,
                   actor: Actor = Depends(require("documents.view")), db: Session = Depends(get_db)):
    if not any([shipment_id, claim_id, ticket_id, customer_id]):
        raise ValidationFailed("Filter by shipment, claim, ticket or customer")
    stmt = select(Document).where(Document.deleted_at.is_(None))
    if shipment_id:
        stmt = stmt.where(Document.shipment_id == shipment_id)
    if claim_id:
        stmt = stmt.where(Document.claim_id == claim_id)
    if ticket_id:
        stmt = stmt.where(Document.ticket_id == ticket_id)
    if customer_id:
        stmt = stmt.where(Document.customer_id == customer_id)
    if not include_history:
        stmt = stmt.where(Document.is_current.is_(True))
    if not actor.has("documents.view_sensitive"):
        stmt = stmt.where(Document.is_sensitive.is_(False))
    names = dict(db.execute(select(User.id, User.full_name)).all())
    return [doc_out(d, names) for d in db.execute(stmt.order_by(Document.uploaded_at.desc())).scalars()]


@router.post("", status_code=201)
def upload(file: UploadFile = File(...), document_type_code: str = Form(..., max_length=40),
           shipment_id: uuid.UUID | None = Form(None), claim_id: uuid.UUID | None = Form(None), ticket_id: uuid.UUID | None = Form(None),
           customer_visible: bool | None = Form(None), expires_on: date | None = Form(None), supersedes_id: uuid.UUID | None = Form(None),
           actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    if not (actor.has("documents.upload") or _field_agent_can_upload(db, actor, shipment_id)):
        raise Forbidden()
    s = get_settings()
    data = file.file.read(s.upload_max_bytes + 1)
    doc = document_service.upload(db, actor, filename=file.filename or "upload", data=data, document_type_code=document_type_code,
                                  shipment_id=shipment_id, claim_id=claim_id, ticket_id=ticket_id, customer_visible=customer_visible,
                                  expires_on=expires_on, supersedes_id=supersedes_id)
    db.commit()
    return doc_out(doc)


@router.get("/types")
def types(actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    return [{"code": t.code, "name": t.name, "is_sensitive": t.is_sensitive, "customer_uploadable": t.customer_uploadable,
             "customer_visible": t.customer_visible} for t in db.execute(select(DocumentType).where(DocumentType.is_active.is_(True))
                                                                        .order_by(DocumentType.name)).scalars()]


@router.get("/{doc_id}/download")
def download(doc_id: uuid.UUID, actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    doc = document_service.get_for_download(db, actor, doc_id)
    return stream_document(doc)


def stream_document(doc: Document):
    s = get_settings()
    storage = get_storage()
    url = storage.presigned_url(doc.storage_key, doc.original_filename, doc.content_type, s.signed_url_seconds)
    if url:
        return RedirectResponse(url, status_code=307)
    return StreamingResponse(storage.open(doc.storage_key), media_type=doc.content_type, headers={
        "Content-Disposition": f'attachment; filename="{doc.original_filename}"',
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.post("/{doc_id}/review")
def review(doc_id: uuid.UUID, body: ReviewIn, actor: Actor = Depends(require("documents.review")), db: Session = Depends(get_db)):
    doc = get_or_404(db, Document, doc_id, "Document")
    if doc.is_sensitive and not actor.has("documents.view_sensitive"):
        raise NotFound("Document")
    doc.review_status, doc.review_note = body.status, body.note
    doc.reviewed_by_id, doc.reviewed_at = actor.id, datetime.now(timezone.utc)
    if body.customer_visible is not None:
        doc.customer_visible = body.customer_visible
    db.add(DocumentAccessLog(document_id=doc.id, actor_type="staff", actor_id=actor.id, action="review", at=datetime.now(timezone.utc), ip=actor.ip))
    audit.record(db, actor, "document.reviewed", "document", doc.id, f"{doc.document_type_code} {body.status}: {body.note or ''}")
    db.commit()
    return doc_out(doc)


@router.delete("/{doc_id}")
def soft_delete(doc_id: uuid.UUID, actor: Actor = Depends(require("documents.review")), db: Session = Depends(get_db)):
    """Soft delete: hides the document; the stored file is removed later by the retention job."""
    doc = get_or_404(db, Document, doc_id, "Document")
    doc.deleted_at = datetime.now(timezone.utc)
    db.add(DocumentAccessLog(document_id=doc.id, actor_type="staff", actor_id=actor.id, action="delete", at=datetime.now(timezone.utc), ip=actor.ip))
    audit.record(db, actor, "document.deleted", "document", doc.id, f"{doc.document_type_code} '{doc.original_filename}' deleted")
    db.commit()
    return {"message": "Deleted"}


@router.get("/{doc_id}/access-log")
def access_log(doc_id: uuid.UUID, actor: Actor = Depends(require("audit.view")), db: Session = Depends(get_db)):
    rows = db.execute(select(DocumentAccessLog).where(DocumentAccessLog.document_id == doc_id).order_by(DocumentAccessLog.at.desc())).scalars()
    return [{"actor_type": r.actor_type, "actor_id": r.actor_id, "action": r.action, "at": r.at, "ip": r.ip} for r in rows]


_ = Query
