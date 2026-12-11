import logging
import os
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger("uvicorn.error")


def send_mail(to: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if settings.demo_mode:
        # Visitors can type anything, so the public demo sends no email at all.
        return True
    if not settings.smtp_host:
        if os.environ.get("VERCEL"):
            log.error("SMTP_HOST is not set, so an email was not sent")
            return False
        # Local development: print the email instead of sending it.
        log.warning("Email to %s: %s\n%s", to, subject, body)
        return True

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.mail_from
    message["To"] = to
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        log.exception("Could not send email")
        return False
    return True


def send_reset_link(to: str, link: str, minutes: int) -> None:
    send_mail(
        to,
        "Reset your Clinic Scheduler password",
        f"Open this link to choose a new password. It works once, for {minutes} minutes.\n\n"
        f"{link}\n\nIf you did not ask for this, you can ignore this email.",
    )
