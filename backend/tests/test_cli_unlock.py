"""Emergency unlock-user CLI command."""
from __future__ import annotations

from sqlalchemy import select

from app.cli.__main__ import unlock_account
from app.core.ratelimit import reset_rate_limits
from app.models import AuditLog, User
from tests.conftest import PASSWORD, unique_email


def _lock(client, email: str) -> None:
    for _ in range(5):
        reset_rate_limits()
        client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password-x"})
    reset_rate_limits()


def test_unlock_user_clears_lockout_and_is_audited(client, as_role, db):
    email = unique_email("cliunlock")
    as_role("admin").post("/api/v1/users", json={"email": email, "full_name": "CLI Unlock", "roles": ["super_admin"], "temporary_password": PASSWORD})
    _lock(client, email)
    assert client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401  # locked

    msg = unlock_account(db, email.upper())  # email matching is case-insensitive
    assert "lockout cleared" in msg
    reset_rate_limits()
    assert client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    user = db.execute(select(User).where(User.email == email)).scalar_one()
    log = db.execute(select(AuditLog).where(AuditLog.action == "auth.staff.unlocked_via_cli", AuditLog.entity_id == str(user.id))).scalar_one()
    assert log.actor_type == "system" and log.actor_label.startswith("cli:")


def test_unlock_user_does_not_reactivate_suspended_or_invent_accounts(as_role, db):
    email = unique_email("cliunsusp")
    u = as_role("admin").post("/api/v1/users", json={"email": email, "full_name": "Suspended", "roles": ["sales"], "temporary_password": PASSWORD}).json()
    as_role("admin").patch(f"/api/v1/users/{u['id']}", json={"is_active": False})
    msg = unlock_account(db, email)
    assert "SUSPENDED" in msg
    db.expire_all()
    assert db.execute(select(User).where(User.email == email)).scalar_one().is_active is False
    assert unlock_account(db, "nobody-here@example.com").startswith("No staff account")
    assert unlock_account(db, email, portal=True).startswith("No portal account")
