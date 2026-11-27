"""Management commands.

  python -m app.cli seed-reference              # permissions, roles, statuses, countries ... (safe in production)
  python -m app.cli create-admin --email a@b.c --name "Full Name"   # password read from prompt or ADMIN_PASSWORD
  python -m app.cli seed-dev                    # DEVELOPMENT ONLY: clearly-labelled test users and records
  python -m app.cli worker                      # background worker loop
  python -m app.cli run-jobs                    # run all periodic jobs once
  python -m app.cli unlock-user --email a@b.c [--portal]   # emergency: clear a failed-login lockout (audited)
"""
from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
import time
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.logging import configure_logging
from app.core.security import hash_password, validate_password_strength

log = logging.getLogger("app.cli")


def cmd_seed_reference(_args) -> None:
    from app.cli.reference_data import sync_reference_data

    with SessionLocal() as db:
        print("Reference data synchronised:", sync_reference_data(db))


def cmd_create_admin(args) -> None:
    from app.models import Role, User
    from app.services import audit

    pw = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password for the new administrator: ")
    problems = validate_password_strength(pw)
    if problems:
        sys.exit("Password rejected: " + "; ".join(problems))
    with SessionLocal() as db:
        role = db.execute(select(Role).where(Role.code == "super_admin")).scalar_one_or_none()
        if role is None:
            sys.exit("Run 'seed-reference' first.")
        email = args.email.strip().lower()
        if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
            sys.exit("A user with that email already exists.")
        u = User(email=email, full_name=args.name, password_hash=hash_password(pw), roles=[role], password_changed_at=datetime.now(timezone.utc))
        db.add(u)
        db.flush()
        audit.record(db, audit.SYSTEM, "user.created", "user", u.id, f"Initial administrator {email} created via CLI")
        db.commit()
        print(f"Super administrator {email} created.")


def run_jobs_once() -> dict:
    from app.models import JobRun
    from app.services import carrier_sync, finance_service, notification_service, quotation_service, tracking_service

    s = get_settings()
    results = {}
    with SessionLocal() as db:
        for name, fn in (
            ("expire_quotes", lambda: (quotation_service.expire_due(db), db.commit())[0]),
            ("scan_exceptions", lambda: tracking_service.scan_exceptions(db)),
            ("carrier_sync", lambda: len(carrier_sync.sync_due(db, s.tracking_sync_interval_minutes))),
            ("overdue_reminders", lambda: finance_service.send_overdue_reminders(db)),
            ("notifications", lambda: notification_service.process_queue(db)),
        ):
            run = JobRun(job=name, started_at=datetime.now(timezone.utc))
            db.add(run)
            db.commit()
            try:
                out = fn()
                run.status, run.detail = "success", {"result": out if isinstance(out, (dict, int)) else str(out)}
            except Exception as e:  # noqa: BLE001
                db.rollback()
                log.exception("job_failed", extra={"job": name})
                run = db.merge(run)
                run.status, run.detail = "failed", {"error": f"{type(e).__name__}: {str(e)[:300]}"}
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            results[name] = run.detail
    return results


def cmd_run_jobs(_args) -> None:
    print(run_jobs_once())


def cmd_worker(_args) -> None:
    """Lightweight worker: notifications every poll; periodic jobs every few minutes. Safe to run multiple copies."""
    from app.services import notification_service

    s = get_settings()
    last_periodic = 0.0
    log.info("worker_started")
    while True:
        try:
            if time.time() - last_periodic > 300:
                run_jobs_once()
                last_periodic = time.time()
            else:
                with SessionLocal() as db:
                    notification_service.process_queue(db)
        except Exception:  # noqa: BLE001
            log.exception("worker_iteration_failed")
        time.sleep(s.worker_poll_seconds)


def cmd_seed_dev(_args) -> None:
    s = get_settings()
    if s.is_production:
        sys.exit("Refusing to seed development data in production/staging.")
    from app.cli.dev_seed import seed

    with SessionLocal() as db:
        seed(db)


def cmd_apply_sql(args) -> None:
    """Apply a trusted SQL file shipped with the deployment (e.g. runtime role grants)."""
    from sqlalchemy import text

    from app.core.db import engine

    lines = [line.split("--", 1)[0] for line in open(args.path, encoding="utf-8").read().splitlines()]
    statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
    print(f"Applied {args.path}")


def unlock_account(db, email: str, portal: bool = False) -> str:
    """Clear the failed-login lockout for one account. Does NOT reactivate suspended accounts
    (suspension is a deliberate administrative decision). Returns a human-readable result."""
    from app.models import PortalUser, User
    from app.services import audit

    model = PortalUser if portal else User
    kind = "portal" if portal else "staff"
    subject = db.execute(select(model).where(model.email == email.strip().lower())).scalar_one_or_none()
    if subject is None:
        return f"No {kind} account found for {email}."
    now = datetime.now(timezone.utc)
    was_locked = subject.locked_until is not None and subject.locked_until > now
    before = {"locked_until": subject.locked_until.isoformat() if subject.locked_until else None,
              "failed_login_count": subject.failed_login_count}
    subject.locked_until = None
    subject.failed_login_count = 0
    actor = audit.Actor(type="system", label=f"cli:{getpass.getuser()}")
    audit.record(db, actor, f"auth.{kind}.unlocked_via_cli", kind, subject.id,
                 f"Lockout cleared from server CLI for {subject.email}", before=before,
                 after={"locked_until": None, "failed_login_count": 0})
    db.commit()
    msg = f"{kind.capitalize()} account {subject.email}: " + ("lockout cleared." if was_locked else "was not locked; failed-login counter reset.")
    if not subject.is_active:
        msg += " NOTE: this account is SUSPENDED and still cannot sign in (reactivate it in User Management)."
    return msg


def cmd_unlock_user(args) -> None:
    with SessionLocal() as db:
        msg = unlock_account(db, args.email, args.portal)
    print(msg)
    if msg.startswith("No "):
        sys.exit(1)


def main() -> None:
    configure_logging(get_settings().log_level, as_json=False)
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed-reference").set_defaults(fn=cmd_seed_reference)
    a = sub.add_parser("create-admin")
    a.add_argument("--email", required=True)
    a.add_argument("--name", required=True)
    a.set_defaults(fn=cmd_create_admin)
    sub.add_parser("seed-dev").set_defaults(fn=cmd_seed_dev)
    sub.add_parser("worker").set_defaults(fn=cmd_worker)
    sub.add_parser("run-jobs").set_defaults(fn=cmd_run_jobs)
    sq = sub.add_parser("apply-sql")
    sq.add_argument("path")
    sq.set_defaults(fn=cmd_apply_sql)
    un = sub.add_parser("unlock-user", help="Clear a failed-login lockout (staff by default)")
    un.add_argument("--email", required=True)
    un.add_argument("--portal", action="store_true", help="Unlock a customer portal account instead of a staff account")
    un.set_defaults(fn=cmd_unlock_user)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
