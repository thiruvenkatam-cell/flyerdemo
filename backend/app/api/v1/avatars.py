"""Profile photos (avatars) for staff and portal users.

- Images only (PNG/JPEG/WEBP), type sniffed from bytes, max 2 MB, random private storage keys.
- Staff avatars are visible to authenticated staff only; portal avatars only to their owner
  (customers never see staff photos, staff do not browse customer photos).
- Uploads and removals are audited.
"""
from __future__ import annotations

import logging
import uuid

import filetype
from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_portal_actor, get_staff_actor
from app.core.db import get_db
from app.core.errors import NotFound, ValidationFailed
from app.integrations.storage.backends import get_storage, new_storage_key
from app.models import PortalUser, User
from app.services import audit
from app.services.audit import Actor

router = APIRouter(tags=["avatars"])
log = logging.getLogger("app.avatars")

MAX_BYTES = 2 * 1024 * 1024
ALLOWED = {"image/png", "image/jpeg", "image/webp"}


def avatar_url(kind: str, subject) -> str | None:
    if not subject.avatar_key:
        return None
    version = subject.avatar_key.rsplit("/", 1)[-1][:10]  # changes on every upload -> cache-safe URL
    return f"/api/v1/users/{subject.id}/avatar?v={version}" if kind == "staff" else f"/api/v1/portal/auth/me/avatar?v={version}"


def _validate(data: bytes) -> str:
    if not data:
        raise ValidationFailed("The file is empty")
    if len(data) > MAX_BYTES:
        raise ValidationFailed("Profile photos must be 2 MB or smaller")
    kind = filetype.guess(data)
    if kind is None or kind.mime not in ALLOWED:
        raise ValidationFailed("Use a PNG, JPEG or WEBP image")
    return kind.mime


def _store(db: Session, actor: Actor, subject, data: bytes, kind: str) -> str | None:
    mime = _validate(data)
    storage = get_storage()
    key = new_storage_key("avatar")
    storage.put(key, data, mime)
    old = subject.avatar_key
    subject.avatar_key = key
    audit.record(db, actor, f"{kind}.avatar_updated", kind, subject.id, "Profile photo updated")
    db.commit()
    if old:
        try:
            storage.delete(old)
        except Exception:  # noqa: BLE001 - an orphaned file is harmless; never fail the request for it
            log.warning("avatar_old_file_delete_failed", exc_info=True)
    return avatar_url(kind, subject)


def _remove(db: Session, actor: Actor, subject, kind: str) -> None:
    old = subject.avatar_key
    if not old:
        return
    subject.avatar_key = None
    audit.record(db, actor, f"{kind}.avatar_removed", kind, subject.id, "Profile photo removed")
    db.commit()
    try:
        get_storage().delete(old)
    except Exception:  # noqa: BLE001
        log.warning("avatar_file_delete_failed", exc_info=True)


def _stream(subject) -> StreamingResponse:
    if not subject or not subject.avatar_key:
        raise NotFound("Avatar")
    storage = get_storage()
    # Content type is re-derived from the stored bytes' first chunk to avoid trusting anything client-supplied.
    chunks = storage.open(subject.avatar_key)
    first = next(chunks, b"")
    kind = filetype.guess(first)
    mime = kind.mime if kind and kind.mime in ALLOWED else "application/octet-stream"

    def body():
        yield first
        yield from chunks

    return StreamingResponse(body(), media_type=mime, headers={
        "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox", "Content-Disposition": "inline"})


# ---------------- Staff ----------------

@router.post("/auth/me/avatar")
def upload_staff_avatar(file: UploadFile = File(...), actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    user = db.get(User, actor.id)
    return {"avatar_url": _store(db, actor, user, file.file.read(MAX_BYTES + 1), "staff")}


@router.delete("/auth/me/avatar")
def delete_staff_avatar(actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    _remove(db, actor, db.get(User, actor.id), "staff")
    return {"avatar_url": None}


@router.get("/users/{user_id}/avatar")
def get_staff_avatar(user_id: uuid.UUID, actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    return _stream(db.get(User, user_id))


# ---------------- Portal (own photo only) ----------------

@router.post("/portal/auth/me/avatar")
def upload_portal_avatar(file: UploadFile = File(...), actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    pu = db.get(PortalUser, actor.id)
    return {"avatar_url": _store(db, actor, pu, file.file.read(MAX_BYTES + 1), "portal")}


@router.delete("/portal/auth/me/avatar")
def delete_portal_avatar(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    _remove(db, actor, db.get(PortalUser, actor.id), "portal")
    return {"avatar_url": None}


@router.get("/portal/auth/me/avatar")
def get_portal_avatar(actor: Actor = Depends(get_portal_actor), db: Session = Depends(get_db)):
    return _stream(db.get(PortalUser, actor.id))
