from dataclasses import dataclass
from email.message import EmailMessage as MimeEmailMessage
import html
import logging
import smtplib
from threading import Lock

from app.core.config import get_settings
from app.core.exceptions import EmailDeliveryError

logger = logging.getLogger("pg_connect.email")


@dataclass(frozen=True, slots=True)
class DispatchedEmail:
    """Recorded email message for development/test verification."""

    to_email: str
    subject: str
    category: str
    text_body: str
    html_body: str


class _EmailOutbox:
    """Thread-safe outbox used when EMAIL_PROVIDER=memory."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._messages: list[DispatchedEmail] = []

    def append(self, item: DispatchedEmail) -> None:
        with self._lock:
            self._messages.append(item)
            if len(self._messages) > 500:
                self._messages = self._messages[-500:]

    def list_messages(self) -> list[DispatchedEmail]:
        with self._lock:
            return list(self._messages)

    def clear(self) -> None:
        with self._lock:
            self._messages.clear()


email_outbox = _EmailOutbox()


class EmailService:
    """Configurable transactional email service supporting SMTP, console, and in-memory testing."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @staticmethod
    def _wrap_html(title: str, body_html: str) -> str:
        safe_title = html.escape(title)
        return (
            "<!doctype html><html><body style=\"font-family:Inter,Arial,sans-serif;"
            "background:#ffffff;color:#0f172a;margin:0;padding:24px;\">"
            "<div style=\"max-width:560px;margin:0 auto;border:1px solid #e2e8f0;padding:24px;\">"
            f"<h2 style=\"margin:0 0 12px 0;color:#0f172a;\">{safe_title}</h2>"
            f"<div style=\"font-size:14px;line-height:1.6;color:#334155;\">{body_html}</div>"
            "<hr style=\"border:none;border-top:1px solid #e2e8f0;margin:20px 0;\" />"
            "<p style=\"font-size:12px;color:#64748b;margin:0;\">"
            "PG Connect Platform. Do not share verification or password links with anyone."
            "</p></div></body></html>"
        )

    def send(self, *, to_email: str, subject: str, category: str, text_body: str, html_body: str) -> None:
        provider = (self.settings.email_provider or "memory").strip().lower()
        clean_to = to_email.strip().lower()

        if provider == "memory":
            email_outbox.append(
                DispatchedEmail(
                    to_email=clean_to,
                    subject=subject,
                    category=category,
                    text_body=text_body,
                    html_body=html_body,
                )
            )
            logger.info("Email queued in memory outbox (category=%s)", category)
            return

        if provider == "console":
            # Never log raw URLs, passwords, or opaque tokens.
            logger.info("Email dispatched in console mode (category=%s, subject=%s)", category, subject)
            return

        if provider == "smtp":
            if not self.settings.smtp_host:
                logger.error("SMTP delivery failed: SMTP_HOST is not configured (category=%s)", category)
                raise EmailDeliveryError()
            msg = MimeEmailMessage()
            msg["Subject"] = subject
            msg["From"] = self.settings.email_from
            msg["To"] = clean_to
            msg.set_content(text_body)
            msg.add_alternative(html_body, subtype="html")
            try:
                with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=10) as server:
                    if self.settings.smtp_use_tls:
                        server.starttls()
                    if self.settings.smtp_username and self.settings.smtp_password:
                        server.login(self.settings.smtp_username, self.settings.smtp_password)
                    server.send_message(msg)
                logger.info("Email sent via SMTP (category=%s)", category)
                return
            except (OSError, smtplib.SMTPException) as exc:
                logger.error(
                    "SMTP delivery failure (category=%s, error=%s)", category, type(exc).__name__
                )
                raise EmailDeliveryError() from exc

        logger.error("Unsupported EMAIL_PROVIDER configured: %s", provider)
        raise EmailDeliveryError()

    def send_verification_email(self, *, to_email: str, full_name: str, verify_url: str) -> None:
        safe_name = html.escape(full_name)
        safe_url = html.escape(verify_url)
        subject = "Verify your PG Connect email address"
        text_body = (
            f"Hello {full_name},\n\n"
            "Verify your PG Connect email address by opening the link below:\n"
            f"{verify_url}\n\n"
            "This link expires after single use."
        )
        html_body = self._wrap_html(
            "Verify your email address",
            f"<p>Hello {safe_name},</p>"
            "<p>Confirm your email address to complete your PG Connect account verification.</p>"
            f"<p><a href=\"{safe_url}\" style=\"display:inline-block;padding:10px 16px;"
            "background:#EA580C;color:#ffffff;text-decoration:none;font-weight:600;\">"
            "Verify Email Address</a></p>"
            f"<p style=\"font-size:12px;color:#64748b;\">Or copy this link: {safe_url}</p>",
        )
        self.send(
            to_email=to_email,
            subject=subject,
            category="EMAIL_VERIFICATION",
            text_body=text_body,
            html_body=html_body,
        )

    def send_password_reset_email(
        self, *, to_email: str, full_name: str, reset_url: str, expires_minutes: int
    ) -> None:
        safe_name = html.escape(full_name)
        safe_url = html.escape(reset_url)
        subject = "Reset your PG Connect password"
        text_body = (
            f"Hello {full_name},\n\n"
            f"A password reset was requested for your PG Connect account. "
            f"This single-use link expires in {expires_minutes} minutes:\n"
            f"{reset_url}\n\n"
            "If you did not request this change, you can safely ignore this message."
        )
        html_body = self._wrap_html(
            "Password Reset Request",
            f"<p>Hello {safe_name},</p>"
            f"<p>Use the button below to choose a new password. The link expires in {expires_minutes} minutes.</p>"
            f"<p><a href=\"{safe_url}\" style=\"display:inline-block;padding:10px 16px;"
            "background:#EA580C;color:#ffffff;text-decoration:none;font-weight:600;\">"
            "Reset Password</a></p>"
            "<p>If you did not request a password reset, no changes were made.</p>",
        )
        self.send(
            to_email=to_email,
            subject=subject,
            category="PASSWORD_RESET",
            text_body=text_body,
            html_body=html_body,
        )

    def send_tenant_activation_email(
        self,
        *,
        to_email: str,
        tenant_name: str,
        business_name: str,
        activation_url: str,
    ) -> None:
        safe_name = html.escape(tenant_name)
        safe_biz = html.escape(business_name)
        safe_url = html.escape(activation_url)
        subject = f"Activate your PG Connect tenant account ({business_name})"
        text_body = (
            f"Hello {tenant_name},\n\n"
            f"{business_name} registered your tenant profile on PG Connect.\n"
            "Open the single-use setup link below to choose your password and access your portal:\n"
            f"{activation_url}\n"
        )
        html_body = self._wrap_html(
            "Activate Your Tenant Account",
            f"<p>Hello {safe_name},</p>"
            f"<p><strong>{safe_biz}</strong> added your tenant profile on PG Connect.</p>"
            "<p>Use the link below to set your password and activate your tenant portal:</p>"
            f"<p><a href=\"{safe_url}\" style=\"display:inline-block;padding:10px 16px;"
            "background:#EA580C;color:#ffffff;text-decoration:none;font-weight:600;\">"
            "Set Password and Activate</a></p>",
        )
        self.send(
            to_email=to_email,
            subject=subject,
            category="TENANT_ACTIVATION",
            text_body=text_body,
            html_body=html_body,
        )
