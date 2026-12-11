from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import auth, email_service
from backend.main import app
from backend.store import connect

HEADERS = {"X-WellNexa-Request": "1"}
PASSWORD = "Synthetic-mail-gate-2049!"


def register(client, address, role="patient"):
    payload = {"name": "Synthetic Applicant", "email": address, "password": PASSWORD, "role": role}
    if role == "doctor":
        payload["registration"] = "Synthetic Council 0001"
    return client.post("/api/auth/register", json=payload)


@pytest.mark.parametrize("role,host", [("patient", "192.0.2.40"), ("doctor", "192.0.2.41")])
def test_signup_requests_email_after_commit_and_confirms_only_for_account(monkeypatch, role, host):
    monkeypatch.setenv("WELLNEXA_REQUIRE_VERIFIED_EMAIL", "1")
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.test")
    captured = []
    address = f"signup-{uuid4().hex}@example.invalid"

    def send(to, kind, token, origin, recipient_role):
        # A new independent DB connection can read committed signup and token data.
        with connect(write=False) as db:
            user = db.execute("SELECT id FROM users WHERE email=?", (to,)).fetchone()
            assert user and db.execute("SELECT user_id FROM email_verifications WHERE hash=? AND user_id=?",
                                       (auth.digest(token), user["id"])).fetchone()
        captured.append((to, kind, token, origin, recipient_role))
        return True

    monkeypatch.setattr(email_service, "send_account_mail", send)
    with TestClient(app, headers=HEADERS, client=(host, 50000)) as client:
        response = register(client, address, role)
        assert response.status_code == 201
        assert response.json()["verification_email_requested"] is True
        assert len(captured) == 1 and captured[0][0] == address
        assert captured[0][1] == "verify_email"
        assert captured[0][3:] == ("https://app.example.test", role)
        token = captured[0][2]
        owner = response.json()["id"]
        try:
            assert client.get("/api/status").json()["email_verification_required"] is True
            assert client.get("/api/auth/me").json()["email_verified"] is False
            assert client.post("/api/auth/verify-email/request").status_code == 429
            assert len(captured) == 1
            if role == "patient":
                for route in ("/api/health/workspace", "/api/doctors", "/api/health/documents", "/api/education/ml-status"):
                    assert client.get(route).status_code == 403
                assert client.post("/api/health/foods/barcode", json={"barcode": "3017620422003"}).status_code == 403
                assert client.post("/api/health/foods/barcode/log", json={
                    "preview_token": "synthetic-preview-token-unverified" * 2, "amount": 10, "unit": "g",
                    "meal": "Lunch", "day": "2026-12-01",
                }).status_code == 403
                upload = client.post("/api/health/documents", files={"file": ("sample.png", b"synthetic", "image/png")},
                                     data={"category": "report"})
                assert upload.status_code == 403
                assert client.get("/api/account/sessions").status_code == 200
            else:
                assert client.get("/api/doctor/profile").status_code == 403
            assert client.post("/api/auth/logout").status_code == 200
            assert client.post("/api/auth/login", json={"email": address, "password": PASSWORD}).status_code == 200
            assert client.post("/api/auth/verify-email/confirm", json={"token": token}).status_code == 200
            assert client.get("/api/auth/me").json()["email_verified"] is True
            assert client.post("/api/auth/verify-email/confirm", json={"token": token}).status_code == 400
            assert client.post("/api/auth/verify-email/request").json()["already_verified"] is True
            assert client.get("/api/health/workspace").status_code == (200 if role == "patient" else 403)
            if role == "doctor":
                # Verified email does not bypass MFA or clinician approval.
                assert client.get("/api/doctor/profile").status_code == 403
            assert len(captured) == 1
        finally:
            with connect() as db:
                db.execute("DELETE FROM users WHERE id=?", (owner,))


def test_unavailable_origin_does_not_prevent_signup_and_resend_replaces_token(monkeypatch):
    monkeypatch.setenv("WELLNEXA_REQUIRE_VERIFIED_EMAIL", "1")
    monkeypatch.setenv("FRONTEND_URL", "not-a-url")
    sent = []
    monkeypatch.setattr(email_service, "send_account_mail", lambda *args: sent.append(args) or True)
    with TestClient(app, headers=HEADERS, client=("192.0.2.42", 50000)) as client:
        address = f"retry-{uuid4().hex}@example.invalid"
        response = register(client, address)
        assert response.status_code == 201
        assert response.json()["verification_email_requested"] is False and not sent
        owner = response.json()["id"]
        try:
            assert client.post("/api/auth/verify-email/request").status_code == 503
            monkeypatch.setenv("FRONTEND_URL", "https://app.example.test")
            assert client.post("/api/auth/verify-email/request").status_code == 200
            assert len(sent) == 1
            old = sent[0][2]
            with connect() as db:
                db.execute("DELETE FROM limits WHERE key=?", (f"verify_email_spacing:{owner}",))
            assert client.post("/api/auth/verify-email/request").status_code == 200
            assert len(sent) == 2
            assert client.post("/api/auth/verify-email/confirm", json={"token": old}).status_code == 400
            assert client.post("/api/auth/verify-email/confirm", json={"token": sent[1][2]}).status_code == 200
        finally:
            with connect() as db:
                db.execute("DELETE FROM users WHERE id=?", (owner,))
