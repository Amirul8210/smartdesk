from email.message import EmailMessage
import smtplib

from app import config


def send_email(to_email: str, subject: str, body: str) -> None:
    """Send an email alert via SMTP, or print to the console if SMTP is not configured."""
    if not config.SMTP_HOST:
        print(f"[EMAIL ALERT] To: {to_email} | Subject: {subject} | {body}")
        return

    msg = EmailMessage()
    msg["From"] = config.SMTP_FROM or config.SMTP_USER or "noreply@smartdesk.local"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            if config.SMTP_PORT == 587:
                server.starttls()
            if config.SMTP_USER and config.SMTP_PASSWORD:
                server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        print(f"[EMAIL ERROR] Failed to send to {to_email}: {exc}")
