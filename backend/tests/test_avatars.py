"""Profile photos: validation, privacy boundaries, replacement and audit."""
from __future__ import annotations

from sqlalchemy import select

from app.models import AuditLog

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def test_staff_avatar_upload_view_replace_remove(as_role, client, db):
    sales, ops = as_role("sales"), as_role("ops")
    me = sales.get("/api/v1/auth/me").json()
    assert me["avatar_url"] is None
    r = sales.post("/api/v1/auth/me/avatar", files={"file": ("me.png", PNG, "image/png")})
    assert r.status_code == 200
    url = r.json()["avatar_url"]
    assert url.startswith(f"/api/v1/users/{me['id']}/avatar?v=")
    # another employee can see it (e.g. in assignment lists); content type comes from the bytes
    got = ops.get(url)
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    assert got.headers["x-content-type-options"] == "nosniff"
    # replacing changes the versioned URL
    url2 = sales.post("/api/v1/auth/me/avatar", files={"file": ("me.jpg", JPEG, "image/jpeg")}).json()["avatar_url"]
    assert url2 != url and ops.get(url2).headers["content-type"] == "image/jpeg"
    users = as_role("admin").get("/api/v1/users", params={"q": "sales@dev"}).json()["items"]
    assert users[0]["avatar_url"] == url2
    assert sales.delete("/api/v1/auth/me/avatar").json() == {"avatar_url": None}
    assert ops.get(url2).status_code == 404
    actions = set(db.execute(select(AuditLog.action).where(AuditLog.entity_id == me["id"])).scalars())
    assert {"staff.avatar_updated", "staff.avatar_removed"} <= actions


def test_avatar_validation(as_role):
    api = as_role("support")
    for name, data, ctype in [("x.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "image/svg+xml"),
                              ("x.png", b"%PDF-1.4 not an image", "image/png"), ("x.png", b"", "image/png"),
                              ("big.png", PNG + b"\x00" * (2 * 1024 * 1024), "image/png")]:
        assert api.post("/api/v1/auth/me/avatar", files={"file": (name, data, ctype)}).status_code == 422, name


def test_avatar_privacy_boundaries(as_role, portal, client):
    admin = as_role("admin")
    me = admin.get("/api/v1/auth/me").json()
    url = admin.post("/api/v1/auth/me/avatar", files={"file": ("a.png", PNG, "image/png")}).json()["avatar_url"]
    assert client.get(url, headers=portal.h).status_code == 401  # customers cannot fetch staff photos
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get(url).status_code == 401  # anonymous
    # portal users manage only their own photo
    purl = portal.post("/api/v1/portal/auth/me/avatar", files={"file": ("p.png", PNG, "image/png")}).json()["avatar_url"]
    assert purl.startswith("/api/v1/portal/auth/me/avatar?v=")
    assert portal.get("/api/v1/portal/auth/me").json()["avatar_url"] == purl
    assert portal.get(purl).status_code == 200
    assert client.get(purl, headers=admin.h).status_code == 401  # staff token is not a portal session
    portal.delete("/api/v1/portal/auth/me/avatar")
    admin.delete("/api/v1/auth/me/avatar")
    _ = me
