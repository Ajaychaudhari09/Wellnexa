import hmac
import json

import httpx

from backend import email_service


ORIGIN = "https://wellnexa.example.test"
PATH = email_service.BRIDGE_PATH
SECRET = "ed" * 32


def bridge_environment(monkeypatch):
    monkeypatch.setenv("EMAIL_PROVIDER", "gmail_vercel")
    monkeypatch.setenv("FRONTEND_URL", ORIGIN)
    monkeypatch.setenv("WELLNEXA_MAIL_BRIDGE_URL", ORIGIN + PATH)
    monkeypatch.setenv("WELLNEXA_MAIL_SHARED_KEY", SECRET)


def test_bridge_signs_exact_body_and_never_redirects(monkeypatch):
    bridge_environment(monkeypatch)
    monkeypatch.setattr(email_service.time, "time", lambda: 1796356400)
    requests = []

    def post(url, *, content, headers, follow_redirects, **kwargs):
        assert url == ORIGIN + PATH
        assert not follow_redirects
        assert headers["X-WellNexa-Mail-Time"] == "1796356400"
        prefix = f"WellNexa:mail:v1:{PATH}:POST:1796356400:".encode()
        assert headers["X-WellNexa-Mail-Signature"] == hmac.digest(bytes.fromhex(SECRET), prefix + content, "sha256").hex()
        requests.append(json.loads(content))
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(email_service.httpx, "post", post)
    address = "fixture@example.test"
    assert email_service.send_password_reset_otp(address, "123456")
    assert email_service.send_account_mail(address, "verify_email", "a" * 43, ORIGIN, "doctor")
    assert email_service.send_account_mail(address, "reset_link", "b" * 43, ORIGIN)
    assert [p["kind"] for p in requests] == ["reset_otp", "verify_email", "reset_link"]
    assert requests[1]["role"] == "doctor"
    assert all(p["to"] == address and "subject" not in p and "html" not in p for p in requests)


def test_bridge_rejects_non_frontend_origin_and_requires_confirmed_delivery(monkeypatch):
    bridge_environment(monkeypatch)
    assert email_service.hosted_mail_configured()
    monkeypatch.setattr(email_service.httpx, "post", lambda *args, **kwargs: httpx.Response(200, text="Wrong backend"))
    assert not email_service.send_password_reset_otp("fixture@example.test", "123456")
    monkeypatch.setenv("WELLNEXA_MAIL_BRIDGE_URL", "https://other.example.test" + PATH)
    assert not email_service.hosted_mail_configured()
