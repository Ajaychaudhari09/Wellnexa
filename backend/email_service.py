import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

import httpx

logger = logging.getLogger("wellnexa")


def _gmail_alias(gmail_user: str) -> str:
    if "@" not in gmail_user:
        return gmail_user
    local, domain = gmail_user.split("@", 1)
    if "+" in local:
        return gmail_user
    return f"{local}+wellnexa@{domain}"


def send_email(to_email: str, subject: str, text_body: str, html_body: str | None = None) -> bool:
    """Send transactional email through a server-configured provider."""
    provider = os.getenv("EMAIL_PROVIDER", "").strip().lower()
    hosted = (os.getenv("WELLNEXA_ENV") == "production"
              or os.getenv("ENVIRONMENT") == "production" or os.getenv("RENDER") == "true")

    if provider == "resend":
        api_key = os.getenv("RESEND_API_KEY", "").strip()
        from_addr = os.getenv("RESEND_FROM", "WellNexa AI <onboarding@resend.dev>").strip()
        if not api_key:
            logger.warning("RESEND_API_KEY is not configured; email not sent.")
            return False
        payload = {"from": from_addr, "to": [to_email], "subject": subject, "text": text_body}
        if html_body:
            payload["html"] = html_body
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                json=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                timeout=10.0,
            )
            resp.raise_for_status()
            return True
        except httpx.HTTPError as exc:
            logger.warning("Resend email delivery failed: %s", exc)
            return False

    if provider == "mailpit":
        host = os.getenv("MAILPIT_HOST", "127.0.0.1").strip().lower()
        if hosted or host not in {"127.0.0.1", "::1", "localhost", "mailpit"}:
            logger.warning("Mailpit is only supported on a local test inbox.")
            return False
        msg = EmailMessage()
        msg["To"], msg["From"], msg["Subject"] = to_email, "noreply@wellnexa.local", subject
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
        try:
            with smtplib.SMTP(host, int(os.getenv("MAILPIT_PORT", "1025")), timeout=5) as smtp:
                smtp.send_message(msg)
            return True
        except (OSError, ValueError, smtplib.SMTPException):
            logger.warning("Local Mailpit is not reachable.")
            return False

    if provider == "gmail_smtp":
        gmail_user = os.getenv("GMAIL_USER", "").strip()
        gmail_pass = os.getenv("GMAIL_APP_PASSWORD", "").strip()
        if not gmail_user or not gmail_pass:
            logger.warning("GMAIL_USER or GMAIL_APP_PASSWORD is not configured; email not sent.")
            return False
        alias = _gmail_alias(gmail_user)
        from_header = os.getenv("GMAIL_FROM", f"WellNexa AI <{alias}>").strip()
        msg = EmailMessage()
        msg["To"] = to_email
        msg["From"] = from_header
        msg["Reply-To"] = alias
        msg["Subject"] = subject
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=10) as smtp:
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
                smtp.login(gmail_user, gmail_pass)
                smtp.send_message(msg)
            return True
        except (OSError, smtplib.SMTPException) as exc:
            logger.warning("Gmail SMTP delivery failed: %s", exc)
            return False

    smtp_host = os.getenv("EMAIL_HOST", "").strip() or os.getenv("WELLNEXA_SMTP_HOST", "").strip()
    if smtp_host:
        port = int(os.getenv("EMAIL_PORT") or os.getenv("WELLNEXA_SMTP_PORT") or "465")
        use_ssl = os.getenv("EMAIL_SECURE", "").strip().lower() == "true" or (port == 465 and os.getenv("EMAIL_SECURE", "").strip().lower() != "false")
        smtp_user = (os.getenv("EMAIL_USER") or os.getenv("WELLNEXA_SMTP_USER") or "").strip()
        smtp_pass = (os.getenv("EMAIL_PASS") or os.getenv("WELLNEXA_SMTP_PASSWORD") or "").strip()
        from_addr = (os.getenv("EMAIL_FROM_ADDRESS") or os.getenv("WELLNEXA_SMTP_FROM") or smtp_user or "noreply@wellnexa.local").strip()
        from_name = os.getenv("EMAIL_FROM_NAME", "").strip()
        reply_to = os.getenv("SUPPORT_EMAIL", "").strip()

        msg = EmailMessage()
        msg["To"] = to_email
        msg["From"] = f"{from_name} <{from_addr}>" if from_name and "<" not in from_addr else from_addr
        if reply_to:
            msg["Reply-To"] = reply_to
        msg["Subject"] = subject
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
        try:
            ctx = ssl.create_default_context()
            if use_ssl:
                with smtplib.SMTP_SSL(smtp_host, port, timeout=10, context=ctx) as smtp:
                    if smtp_user:
                        smtp.login(smtp_user, smtp_pass)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, port, timeout=10) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=ctx)
                    smtp.ehlo()
                    if smtp_user:
                        smtp.login(smtp_user, smtp_pass)
                    smtp.send_message(msg)
            return True
        except (OSError, KeyError, smtplib.SMTPException) as exc:
            logger.warning("SMTP mail delivery failed: %s", exc)
            return False

    logger.warning("No transactional email provider is configured.")
    return False


def send_password_reset_otp(to_email: str, otp: str) -> bool:
    subject = "Your WellNexa AI Password Reset Code"
    text_body = (
        f"Your WellNexa AI password reset verification code is: {otp}\n\n"
        "This code expires in 10 minutes and can only be used once.\n"
        "If you did not request a password reset, you can safely ignore this email."
    )
    html_body = (
        "<div style='font-family:sans-serif;max-width:480px;margin:0 auto;padding:20px'>"
        "<h2 style='color:#0f766e'>WellNexa AI Password Reset</h2>"
        "<p>Use the 6-digit verification code below to reset your password:</p>"
        f"<div style='font-size:28px;font-weight:bold;letter-spacing:6px;padding:12px 16px;"
        f"background:#f0fdfa;border:1px solid #99f6e4;border-radius:8px;text-align:center;color:#0f172a'>{otp}</div>"
        "<p style='color:#475569;font-size:14px;margin-top:16px'>This code expires in 10 minutes. "
        "If you did not request this, ignore this message.</p></div>"
    )
    return send_email(to_email, subject, text_body, html_body)
