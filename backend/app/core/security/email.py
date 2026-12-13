"""Pluggable transactional email.

`console` logs the message (development), `memory` keeps it for tests, and
`smtp` delivers over SMTP. Links are built from APP_PUBLIC_URL.
"""
from __future__ import annotations

import asyncio
import logging
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class MemoryOutbox:
    messages: list[dict] = field(default_factory=list)

    def clear(self) -> None:
        self.messages.clear()


memory_outbox = MemoryOutbox()


class EmailService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def frontend_url(self) -> str:
        return self.settings.APP_PUBLIC_URL.rstrip("/")

    def verification_link(self, token: str) -> str:
        return f"{self.frontend_url}/app/#/verify-email?token={token}"

    def password_reset_link(self, token: str) -> str:
        return f"{self.frontend_url}/app/#/reset-password?token={token}"

    def invitation_link(self, token: str) -> str:
        return f"{self.frontend_url}/app/#/organizations/join?token={token}"

    async def send(self, *, to: str, subject: str, text: str) -> None:
        backend = self.settings.EMAIL_BACKEND.lower()
        message = {
            "to": to,
            "subject": subject,
            "text": text,
        }
        if backend == "memory":
            memory_outbox.messages.append(message)
            return
        if backend == "smtp":
            await asyncio.to_thread(self._send_smtp, to, subject, text)
            return
        # Console backend: never print full tokens in production logs.
        if self.settings.APP_ENV.lower() == "production":
            logger.info("Email to %s: %s (console backend; body withheld)", to, subject)
        else:
            logger.info("Email to %s: %s\n%s", to, subject, text)

    def _send_smtp(self, to: str, subject: str, text: str) -> None:
        if not self.settings.SMTP_HOST:
            raise RuntimeError("SMTP_HOST is not configured")
        msg = EmailMessage()
        msg["From"] = self.settings.SMTP_FROM
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        with smtplib.SMTP(self.settings.SMTP_HOST, self.settings.SMTP_PORT, timeout=15) as smtp:
            if self.settings.SMTP_STARTTLS:
                smtp.starttls()
            if self.settings.SMTP_USERNAME:
                smtp.login(self.settings.SMTP_USERNAME, self.settings.SMTP_PASSWORD or "")
            smtp.send_message(msg)

    async def send_verification(self, to: str, token: str, display_name: str) -> None:
        link = self.verification_link(token)
        await self.send(
            to=to,
            subject="Verify your Laycall email",
            text=(
                f"Hi {display_name},\n\n"
                f"Verify your email address to unlock interviews, resumes and coaching:\n{link}\n\n"
                f"This link expires in {self.settings.EMAIL_VERIFICATION_TTL_HOURS} hours. "
                "If you did not create an account, ignore this message."
            ),
        )

    async def send_password_reset(self, to: str, token: str, display_name: str) -> None:
        link = self.password_reset_link(token)
        await self.send(
            to=to,
            subject="Reset your Laycall password",
            text=(
                f"Hi {display_name},\n\n"
                f"Use this single-use link to choose a new password:\n{link}\n\n"
                f"It expires in {self.settings.PASSWORD_RESET_TTL_MINUTES} minutes and can be used once. "
                "If you did not request it, you can ignore this message."
            ),
        )

    async def send_security_alert(self, to: str, display_name: str, detail: str) -> None:
        await self.send(
            to=to,
            subject="Laycall security notice",
            text=f"Hi {display_name},\n\n{detail}\n\nIf this was not you, reset your password immediately.",
        )