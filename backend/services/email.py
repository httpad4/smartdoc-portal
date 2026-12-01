"""Outbound email over SMTP, used by the "Forgot password?" flow.

Nothing is configured out of the box: with an empty SMTP_HOST `is_configured()` is
False and the portal hides the email-reset option, so SmartDoc still runs fully
offline. Point the settings in .env at any mail server (a real one, or the bundled
`python -m backend.devmail` catcher) to switch it on.
"""
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from ..config import settings


class EmailNotConfigured(RuntimeError):
    """Raised when a mail is attempted without SMTP_HOST set."""


def is_configured() -> bool:
    return bool(settings.SMTP_HOST)


def send_mail(to: str, subject: str, text: str) -> None:
    """Send a plain-text message. Raises on any SMTP problem so callers can react."""
    if not is_configured():
        raise EmailNotConfigured("SMTP_HOST is not set.")

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="smartdoc")
    message.set_content(text)

    if settings.SMTP_SSL:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.SMTP_TIMEOUT)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.SMTP_TIMEOUT)
    try:
        if settings.SMTP_STARTTLS and not settings.SMTP_SSL:
            server.starttls()
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(message)
    finally:
        try:
            server.quit()
        except Exception:      # the message was already accepted; a failed QUIT is harmless
            pass
