from unittest.mock import MagicMock

from backend import email_service
from backend.email_template import email_html


def test_account_and_reminder_languages_reach_local_transport_without_network(monkeypatch):
    for key in ("WELLNEXA_ENV", "ENVIRONMENT", "RENDER"):
        monkeypatch.delenv(key, raising=False)
    origin = "https://wellnexa.example.invalid"
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    monkeypatch.setenv("MAILPIT_HOST", "127.0.0.1")
    monkeypatch.setenv("FRONTEND_URL", origin)
    transport = MagicMock()
    monkeypatch.setattr(email_service.smtplib, "SMTP", transport)
    address = "patient@example.invalid"
    assert email_service.send_account_mail(address, "verify_email", "a" * 43, origin, "doctor")
    assert email_service.send_account_mail(address, "reset_link", "b" * 43, origin)
    assert email_service.send_password_reset_otp(address, "123456")
    assert email_service.send_reminder(address, idempotency_key="demo-reminder")
    send = transport.return_value.__enter__.return_value.send_message
    markers = ("workspace#verify-email=", "workspace#reset=", "123456", "workspace#reminders")
    assert send.call_count == len(markers)
    for call, marker in zip(send.call_args_list, markers):
        message = call.args[0]
        assert message.get_content_type() == "multipart/alternative"
        assert marker in message.get_body(preferencelist=("plain",)).get_content()
        html = message.get_body(preferencelist=("html",)).get_content()
        assert marker in html and "#155caa" in html and address not in html
    assert "Your reminder details stay in your account." in html
    assert "Never share your code" not in html


def test_html_escapes_variables_and_omits_untrusted_url_schemes():
    body = email_html("<title>", "You & me", url="javascript:bad()", token="<token>")
    assert "&lt;title&gt;" in body and "You &amp; me" in body and "&lt;token&gt;" in body
    assert "javascript:" not in body
