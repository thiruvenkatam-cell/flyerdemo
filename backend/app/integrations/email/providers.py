"""Email provider abstraction. Credentials stay server-side in environment variables."""
from __future__ import annotations

import logging
import smtplib
import ssl
import uuid
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger("app.email")


@dataclass
class SendResult:
    outcome: str  # accepted | logged_only | failed | suppressed
    provider: str
    provider_message_id: str | None = None
    detail: str | None = None


class EmailProvider:
    name = "base"

    def send(self, to: str, subject: str, body: str) -> SendResult:  # pragma: no cover
        raise NotImplementedError


class ConsoleProvider(EmailProvider):
    """Development only: writes the message to the log. Nothing is emailed."""

    name = "console"

    def send(self, to: str, subject: str, body: str) -> SendResult:
        s = get_settings()
        extra = {"to": to, "subject": subject}
        if s.app_env in ("development", "test"):
            extra["body_preview"] = body[:2000]
        log.info("email_console", extra=extra)
        return SendResult("logged_only", self.name, f"console-{uuid.uuid4().hex[:12]}", "Logged only; not emailed")


class DisabledProvider(EmailProvider):
    name = "disabled"

    def send(self, to: str, subject: str, body: str) -> SendResult:
        return SendResult("suppressed", self.name, None, "Email provider disabled")


class SMTPProvider(EmailProvider):
    name = "smtp"

    def send(self, to: str, subject: str, body: str) -> SendResult:
        s = get_settings()
        msg = EmailMessage()
        msg["From"] = s.email_from
        msg["To"] = to
        msg["Subject"] = subject
        msg["Message-ID"] = f"<{uuid.uuid4().hex}@flyer-crm>"
        msg.set_content(body)
        try:
            ctx = ssl.create_default_context()  # verifies certificates; never disabled
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                if s.smtp_starttls:
                    smtp.starttls(context=ctx)
                if s.smtp_username:
                    smtp.login(s.smtp_username, s.smtp_password or "")
                smtp.send_message(msg)
            return SendResult("accepted", self.name, msg["Message-ID"], "Accepted by SMTP server (delivery not confirmed)")
        except Exception as e:  # noqa: BLE001
            return SendResult("failed", self.name, None, f"{type(e).__name__}: {str(e)[:300]}")


_override: EmailProvider | None = None


def set_provider_override(p: EmailProvider | None) -> None:
    """Used by tests to inject a failing/recording provider."""
    global _override
    _override = p


def get_provider() -> EmailProvider:
    if _override is not None:
        return _override
    kind = get_settings().email_provider
    return {"console": ConsoleProvider, "smtp": SMTPProvider, "disabled": DisabledProvider}[kind]()
