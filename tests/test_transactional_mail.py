from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import auth, email_service
from backend.main import app
from backend.store import connect, initialize

HEAD = {"X-WellNexa-Request": "1"}
PASS = "Magnolia-lantern-2049!"


def test_mailpit_accepts_only_local_test_configuration(monkeypatch):
    monkeypatch.delenv("WELLNEXA_ENV", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("EMAIL_PROVIDER", "mailpit")
    monkeypatch.setenv("MAILPIT_HOST", "mailpit")
    monkeypatch.setenv("MAILPIT_PORT", "1025")
    transport = MagicMock()
    monkeypatch.setattr(email_service.smtplib, "SMTP", transport)
    assert email_service.send_email("test@example.invalid", "Local test", "Synthetic payload")
    transport.assert_called_once_with("mailpit", 1025, timeout=5)
    inbox = transport.return_value.__enter__.return_value
    assert inbox.send_message.call_args.args[0]["To"] == "test@example.invalid"
    inbox.starttls.assert_not_called()

    monkeypatch.setenv("MAILPIT_HOST", "not-local.example.invalid")
    assert not email_service.send_email("test@example.invalid", "Local test", "Synthetic payload")
    monkeypatch.setenv("MAILPIT_HOST", "mailpit")
    monkeypatch.setenv("RENDER", "true")
    assert not email_service.send_email("test@example.invalid", "Local test", "Synthetic payload")
    assert transport.call_count == 1


def test_email_origin_requires_explicit_secure_frontend_in_production(monkeypatch):
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    monkeypatch.setenv("WELLNEXA_PUBLIC_URL", "https://api.wellnexa.example")
    monkeypatch.setattr(auth, "PRODUCTION", True)
    for origin in (None, "http://wellnexa.example", "https://wellnexa.example/path", "https://user@wellnexa.example"):
        if origin:
            monkeypatch.setenv("FRONTEND_URL", origin)
        with pytest.raises(HTTPException) as exc:
            auth.frontend_origin()
        assert exc.value.status_code == 503
    monkeypatch.setenv("FRONTEND_URL", " https://wellnexa.example/ ")
    assert auth.frontend_origin() == "https://wellnexa.example"


def test_production_rejects_public_admin_credentials_and_existing_session(monkeypatch):
    initialize()
    email = f"admin-{uuid4().hex}@example.invalid"
    with connect() as db:
        auth.create_user(db, name="Synthetic Admin", email=email, password=PASS, role="admin", verified=True)
    with TestClient(app, headers=HEAD) as client:
        assert client.post("/api/auth/login", json={"email": email, "password": PASS}).status_code == 200
        assert client.get("/api/auth/me").status_code == 200
        monkeypatch.setattr(auth, "PRODUCTION", True)
        assert client.get("/api/auth/me").status_code == 401
        assert client.post("/api/auth/refresh").status_code == 401
        assert client.post("/api/auth/login", json={"email": email, "password": PASS}).status_code == 401


def test_reset_code_and_issued_grant_are_single_use(monkeypatch):
    email = f"recovery-{uuid4().hex}@example.invalid"
    captured = {}

    def remember_code(recipient, code):
        captured[recipient] = code
        return True

    monkeypatch.setattr(email_service, "send_password_reset_otp", remember_code)
    with TestClient(app, headers=HEAD, client=("127.0.0.67", 50000)) as client:
        r = client.post("/api/auth/register", json={
            "name": "Synthetic Recovery", "email": email, "password": PASS, "role": "patient",
        })
        assert r.status_code == 201
        assert client.post("/api/auth/forgot-password", json={"email": email}).status_code == 200
        code = captured[email]
        with connect() as db:
            row = db.execute("SELECT otp_hash FROM password_reset_otps WHERE email=?", (email,)).fetchone()
            assert row["otp_hash"] == auth.otp_fingerprint(r.json()["id"], code)
            assert row["otp_hash"] != auth.digest(f"{r.json()['id']}:{code}")
        data = {"email": email, "otp": code}
        verified = client.post("/api/auth/verify-otp", json=data)
        assert verified.status_code == 200
        assert client.post("/api/auth/verify-otp", json=data).status_code == 400
        password = "Synthetic-new-pass-5029!"
        change = {"reset_token": verified.json()["reset_token"], "new_password": password}
        assert client.post("/api/auth/reset-password", json=change).status_code == 200
        assert client.post("/api/auth/reset-password", json=change).status_code == 400


def test_authenticator_step_cannot_be_claimed_again_from_same_initial_state():
    import pyotp

    initialize()
    with connect() as db:
        ident = auth.create_user(db, name="Synthetic MFA User", email=f"mfa-{uuid4().hex}@example.invalid",
                                 password=PASS, role="doctor", verified=False)
        key = pyotp.random_base32()
        db.execute("UPDATE users SET totp=? WHERE id=?", (auth.seal(key, f"totp:{ident}"), ident))
        initial = db.execute("SELECT * FROM users WHERE id=?", (ident,)).fetchone()
        code = pyotp.TOTP(key).now()
        assert auth.consume_code(db, initial, code) == key
        assert auth.consume_code(db, initial, code) is None
