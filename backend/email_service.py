import hmac
import json
import logging
import os
import re
import smtplib
import ssl
import time
from urllib.parse import urlsplit
from email.message import EmailMessage

import httpx

from .email_template import email_html

logger = logging.getLogger("wellnexa")


BRIDGE_PATH = "/api/internal/account-mail"


def _bridge_settings():
    endpoint = os.getenv("WELLNEXA_MAIL_BRIDGE_URL", "").strip()
    shared_key = os.getenv("WELLNEXA_MAIL_SHARED_KEY", "").strip()
    try:
        url = urlsplit(endpoint)
        frontend = urlsplit(os.getenv("FRONTEND_URL", "").strip())
    except ValueError:
        return None
    if (not re.fullmatch(r"[a-f0-9]{64}", shared_key) or url.scheme != "https"
            or not frontend.hostname or url.netloc != frontend.netloc or frontend.scheme != "https"
            or url.path != BRIDGE_PATH or url.query or url.fragment or url.username or url.password):
        return None
    return endpoint, bytes.fromhex(shared_key)


def hosted_mail_configured():
    provider = os.getenv("EMAIL_PROVIDER", "").strip().lower()
    if provider == "gmail_vercel":
        return _bridge_settings() is not None
    return (provider == "resend" and bool(os.getenv("RESEND_API_KEY", "").strip())
            and bool(os.getenv("RESEND_FROM", "").strip()))


def _bridge_account_mail(to, kind, code, **extra):
    settings = _bridge_settings()
    if not settings:
        return False
    endpoint, shared_key = settings
    body = json.dumps({"to": to, "kind": kind, "code": code, **extra}, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    prefix = f"WellNexa:mail:v1:{BRIDGE_PATH}:POST:{timestamp}:".encode()
    signature = hmac.digest(shared_key, prefix + body, "sha256").hex()
    try:
        response = httpx.post(endpoint, content=body, follow_redirects=False, timeout=20.0,
                              headers={"Content-Type": "application/json", "X-WellNexa-Mail-Time": timestamp,
                                       "X-WellNexa-Mail-Signature": signature})
        if response.status_code == 200 and response.json() == {"ok": True}:
            return True
    except (httpx.HTTPError, ValueError):
        pass
    logger.warning("Account mail bridge did not confirm SMTP acceptance.")
    return False


def send_account_mail(to, kind, code, origin, role=None):
    if os.getenv("EMAIL_PROVIDER", "").strip().lower() == "gmail_vercel":
        return _bridge_account_mail(to, kind, code, **({"role": role} if kind == "verify_email" else {}))
    origin = origin.rstrip("/")
    if kind == "reset_link":
        url = f"{origin}/workspace#reset={code}"
        note = "If you did not request a password reset, you can ignore this email."
        expiry = "This single-use link expires in 30 minutes."
        return send_email(to, "Reset your WellNexa password",
                          f"Open this single-use link within 30 minutes: {url}\n\n{note}",
                          email_html("Reset your password", "Open WellNexa to choose a new password.",
                                     url=url, label="Reset password", details=expiry, note=note))
    if kind == "verify_email":
        destination, where = ("profile", "Professional profile") if role == "doctor" else ("settings", "Settings → Security")
        url = f"{origin}/workspace#verify-email={code}"
        expiry = "This token is single-use and expires in 30 minutes."
        note = "If you did not create a WellNexa account, ignore this email. Never share your token."
        text = (f"Verify your email to use WellNexa’s health features: {url}\n\n"
                f"Sign in as the account you registered and confirm. Or visit {origin}/workspace#{destination}, open {where}, and paste this token:\n"
                f"Verification token: {code}\n\n{expiry} {note}")
        return send_email(to, "Verify your WellNexa email", text,
                          email_html("Verify your email", "Sign in to the account you registered to verify your email.",
                                     url=url, label="Verify email", token=code,
                                     details=f"You can also paste the token in {where}. {expiry}", note=note))
    return False


def _gmail_alias(gmail_user: str) -> str:
    if "@" not in gmail_user:
        return gmail_user
    local, domain = gmail_user.split("@", 1)
    if "+" in local:
        return gmail_user
    return f"{local}+wellnexa@{domain}"


def send_email(to_email: str, subject: str, text_body: str, html_body: str | None = None, *, idempotency_key: str | None = None) -> bool:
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
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                         **({"Idempotency-Key": idempotency_key} if idempotency_key else {})},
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
    if os.getenv("EMAIL_PROVIDER", "").strip().lower() == "gmail_vercel":
        return _bridge_account_mail(to_email, "reset_otp", otp)
    subject = "Your WellNexa AI Password Reset Code"
    text_body = (
        f"Your WellNexa AI password reset verification code is: {otp}\n\n"
        "This code expires in 10 minutes and can only be used once.\n"
        "If you did not request a password reset, you can safely ignore this email."
    )
    html_body = email_html("Reset your password", "Enter this code in the WellNexa password reset screen.",
                           token=otp, details="This single-use code expires in 10 minutes.",
                           note="If you did not request a password reset, ignore this email. Never share your code.")
    return send_email(to_email, subject, text_body, html_body)


def send_reminder(email, *, idempotency_key):
    """Send only a generic status alert; clinic, category, time and titles stay in-app."""
    mode = os.getenv("EMAIL_PROVIDER", "").strip().lower()
    if mode == "gmail_vercel":
        return _bridge_account_mail(email, "reminder", "")
    origin = os.getenv("FRONTEND_URL", "").rstrip("/")
    if mode not in ("resend", "mailpit") or not origin:
        return False
    url = origin + "/workspace#reminders"
    return send_email(email, "WellNexa reminder",
                      "A reminder is now due. Sign in to WellNexa to view it: " + url,
                      email_html("You have a reminder", "A reminder is now due. Sign in to view the details.",
                                 url=url, label="Open reminders", note="Your reminder details stay in your account."),
                      idempotency_key=idempotency_key)
