import asyncio
import logging
import smtplib
import subprocess
import uuid
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Optional
import httpx
from app.config import settings

logger = logging.getLogger(__name__)


class EmailSendingResult:
    def __init__(self, success: bool, message_id: Optional[str] = None, error: Optional[str] = None):
        self.success = success
        self.message_id = message_id
        self.error = error


class EmailProviderService:
    """Unified email dispatching abstraction supporting Test Mode, Resend, and SMTP (including Gmail SMTP)."""

    def _check_mx_sync(self, domain: str) -> EmailSendingResult:
        try:
            proc = subprocess.run(
                ["nslookup", "-type=MX", domain],
                capture_output=True,
                text=True,
                timeout=8,
            )
            combined = f"{proc.stdout}\n{proc.stderr}".lower()
            if "servfail" in combined or "non-existent domain" in combined or "nxdomain" in combined:
                return EmailSendingResult(
                    success=False,
                    error=f"DNS MX lookup failed for '{domain}' (SERVFAIL / NXDOMAIN). Email would bounce."
                )
            if "mail exchanger" not in combined and "mx" not in combined:
                return EmailSendingResult(
                    success=False,
                    error=f"No MX mail server records found for '{domain}'."
                )
            return EmailSendingResult(success=True, message_id="mx-ok")
        except Exception as e:
            logger.warning(f"MX check skipped for {domain}: {e}")
            return EmailSendingResult(success=True, message_id="mx-skipped")

    async def verify_mx_record(self, email_address: str) -> EmailSendingResult:
        """Verifies that the recipient domain has a valid MX record before live sending."""
        if "@" not in email_address:
            return EmailSendingResult(success=False, error="Invalid email format")
        domain = email_address.rsplit("@", 1)[1].strip().lower()
        return await asyncio.to_thread(self._check_mx_sync, domain)

    def _send_smtp_sync(self, msg: EmailMessage, host: str, port: int, user: str, password: str) -> None:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)

    async def verify_smtp_connection(self) -> EmailSendingResult:
        """Verifies SMTP server connectivity and login credentials without sending an email."""
        host = settings.SMTP_HOST.strip()
        port = settings.SMTP_PORT
        user = settings.SMTP_USER.strip()
        password = settings.SMTP_PASSWORD

        if not host or not user or not password:
            return EmailSendingResult(
                success=False,
                error="Missing SMTP configuration (SMTP_HOST, SMTP_USER, or SMTP_PASSWORD)."
            )

        def _check():
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                    server.login(user, password)
            else:
                with smtplib.SMTP(host, port, timeout=15) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(user, password)

        try:
            await asyncio.to_thread(_check)
            return EmailSendingResult(success=True, message_id="smtp-verified")
        except smtplib.SMTPAuthenticationError:
            return EmailSendingResult(
                success=False,
                error="SMTP authentication failed. For Gmail, enable 2-Step Verification and use a 16-character App Password."
            )
        except Exception as e:
            return EmailSendingResult(success=False, error=f"SMTP connection error: {str(e)}")

    async def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        from_email: Optional[str] = None
    ) -> EmailSendingResult:
        from_addr = (from_email or settings.SMTP_FROM_EMAIL or settings.SMTP_USER).strip()

        # 1. Test Mode (Safe default)
        if settings.SAFE_TEST_MODE or settings.EMAIL_PROVIDER == "test_mode":
            simulated_id = f"sim-{uuid.uuid4().hex[:12]}"
            logger.info(f"[TEST MODE] Simulated email sent to {to_email} from {from_addr}. Subject: '{subject}'. ID: {simulated_id}")
            return EmailSendingResult(success=True, message_id=simulated_id)

        # 2. SMTP (Custom SMTP or Gmail SMTP with App Password)
        if settings.EMAIL_PROVIDER in ("smtp", "gmail"):
            host = settings.SMTP_HOST.strip() or ("smtp.gmail.com" if settings.EMAIL_PROVIDER == "gmail" else "")
            port = settings.SMTP_PORT or 587
            user = settings.SMTP_USER.strip()
            password = settings.SMTP_PASSWORD

            if not host or not user or not password:
                return EmailSendingResult(
                    success=False,
                    error="SMTP credentials are not configured. Set SMTP Host, SMTP User, and App Password in Settings."
                )

            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = from_addr or user
            msg["To"] = to_email
            msg["Date"] = formatdate(localtime=True)
            domain = (from_addr or user).split("@")[-1] if "@" in (from_addr or user) else "localhost"
            msg_id = make_msgid(domain=domain)
            msg["Message-ID"] = msg_id
            msg.set_content(body)

            try:
                await asyncio.to_thread(self._send_smtp_sync, msg, host, port, user, password)
                logger.info(f"[SMTP] Live email sent to {to_email} from {msg['From']}. ID: {msg_id}")
                return EmailSendingResult(success=True, message_id=msg_id)
            except smtplib.SMTPAuthenticationError:
                err = "SMTP authentication failed. For Gmail, use a 16-character Google App Password (not your regular password)."
                logger.error(err)
                return EmailSendingResult(success=False, error=err)
            except Exception as e:
                err = f"SMTP send failed: {str(e)}"
                logger.error(err)
                return EmailSendingResult(success=False, error=err)

        # 3. Resend API
        if settings.EMAIL_PROVIDER == "resend":
            if not settings.RESEND_API_KEY:
                return EmailSendingResult(success=False, error="RESEND_API_KEY is not configured.")
            try:
                headers = {
                    "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                    "Content-Type": "application/json"
                }
                payload = {
                    "from": from_addr,
                    "to": [to_email],
                    "subject": subject,
                    "text": body
                }
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post("https://api.resend.com/emails", json=payload, headers=headers)
                    if resp.status_code in (200, 201):
                        msg_id = resp.json().get("id")
                        return EmailSendingResult(success=True, message_id=msg_id)
                    else:
                        return EmailSendingResult(success=False, error=f"Resend error: {resp.text}")
            except Exception as e:
                return EmailSendingResult(success=False, error=str(e))

        # 4. Unknown provider
        return EmailSendingResult(success=False, error=f"Unsupported email provider: {settings.EMAIL_PROVIDER}")


email_provider_service = EmailProviderService()
