from __future__ import annotations

import re

from sqlalchemy import select

from app.core.ratelimit import reset_rate_limits
from app.models import Notification
from tests.conftest import PASSWORD, unique_email


def test_login_wrong_password_generic_error(client):
    r = client.post("/api/v1/auth/login", json={"email": "sales@dev.example.com", "password": "wrong-password"})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Invalid email or password"
    r2 = client.post("/api/v1/auth/login", json={"email": "nobody@dev.example.com", "password": "wrong-password"})
    assert r2.json()["error"]["message"] == r.json()["error"]["message"]  # no user enumeration


def test_account_lockout_after_failures(client, as_role):
    email = unique_email("lock")
    as_role("admin").post("/api/v1/users", json={"email": email, "full_name": "Lock Test", "roles": ["sales"], "temporary_password": PASSWORD})
    for _ in range(5):
        reset_rate_limits()
        client.post("/api/v1/auth/login", json={"email": email, "password": "bad-password-x"})
    reset_rate_limits()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 401 and "locked" in r.json()["error"]["message"]


def test_login_rate_limit(client):
    codes = [client.post("/api/v1/auth/login", json={"email": "x@dev.example.com", "password": "y"}).status_code for _ in range(12)]
    assert 429 in codes


def test_cookie_auth_requires_csrf_and_refresh_rotation(client):
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/v1/auth/login", json={"email": "ops@dev.example.com", "password": PASSWORD})
    assert r.status_code == 200
    csrf = r.json()["csrf_token"]
    assert c.get("/api/v1/auth/me").status_code == 200  # GET via cookie is fine
    # state-changing request via cookie without CSRF header is refused
    assert c.post("/api/v1/exceptions/scan").status_code == 403
    assert c.post("/api/v1/exceptions/scan", headers={"X-CSRF-Token": csrf}).status_code == 200
    # refresh rotates; re-using the old refresh token revokes the session
    old_rt = c.cookies.get("fw_staff_rt")
    assert c.post("/api/v1/auth/refresh").status_code == 200
    c2 = TestClient(app)
    c2.cookies.set("fw_staff_rt", old_rt, path="/api/v1/auth")
    assert c2.post("/api/v1/auth/refresh").status_code == 401
    assert c.post("/api/v1/auth/refresh").status_code == 401  # whole session revoked after reuse


def test_logout_revokes_access_token(client):
    r = client.post("/api/v1/auth/login", json={"email": "support@dev.example.com", "password": PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 200
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_portal_and_staff_tokens_are_not_interchangeable(client, portal, as_role):
    assert client.get("/api/v1/customers", headers=portal.h).status_code == 401
    assert client.get("/api/v1/portal/shipments", headers=as_role("admin").h).status_code == 401


def test_password_reset_single_use(client, as_role, db):
    email = unique_email("reset")
    as_role("admin").post("/api/v1/users", json={"email": email, "full_name": "Reset Test", "roles": ["support"], "temporary_password": PASSWORD})
    assert client.post("/api/v1/auth/password-reset/request", json={"email": email}).status_code == 202
    assert client.post("/api/v1/auth/password-reset/request", json={"email": "missing@example.com"}).status_code == 202
    n = db.execute(select(Notification).where(Notification.recipient == email, Notification.event == "password_reset")).scalars().first()
    token = re.search(r"token=([\w\-]+)", n.body).group(1)
    new_pw = "BrandNew#Pass2026"
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": "short"}).status_code == 422
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": new_pw}).status_code == 200
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": new_pw + "x"}).status_code == 422
    reset_rate_limits()
    assert client.post("/api/v1/auth/login", json={"email": email, "password": new_pw}).status_code == 200
    # the reset link body is hidden from the notification log API
    items = as_role("admin").get("/api/v1/notifications", params={"q": email}).json()["items"]
    assert all("token=" not in i["body"] for i in items)


def test_weak_password_rejected_on_user_create(as_role):
    r = as_role("admin").post("/api/v1/users", json={"email": unique_email(), "full_name": "W", "roles": ["sales"], "temporary_password": "password"})
    assert r.status_code == 422


def test_last_super_admin_cannot_be_removed(as_role):
    admin = as_role("admin")
    me = admin.get("/api/v1/auth/me").json()
    r = admin.patch(f"/api/v1/users/{me['id']}", json={"is_active": False})
    assert r.status_code == 422


def test_role_change_requires_roles_manage_for_super_admin(as_role):
    # management has users.view but not users.manage
    assert as_role("manager").post("/api/v1/users", json={"email": unique_email(), "full_name": "x", "roles": ["super_admin"],
                                                          "temporary_password": PASSWORD}).status_code == 403


def test_security_headers_and_generic_errors(client):
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404 and "Traceback" not in r.text
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in r.headers
