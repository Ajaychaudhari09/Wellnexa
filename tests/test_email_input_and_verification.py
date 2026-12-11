import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import email_service, schemas
from backend.main import app

HEADERS = {"X-WellNexa-Request": "1"}
PASSWORD = "Synthetic-passphrase-2049!"


@pytest.mark.parametrize("raw,canonical", [
    ("  Ada.Student+QA@Example.COM  ", "ada.student+qa@example.com"),
    ("\u00a0Ada.Student+QA@Example.COM\u202f", "ada.student+qa@example.com"),
    ("\ufeffo'neil+college@dept.example.edu\ufeff", "o'neil+college@dept.example.edu"),
    ("name@xn--bcher-kva.example", "name@xn--bcher-kva.example"),
])
def test_email_normalization(raw, canonical):
    assert schemas.Forgot(email=raw).email == canonical
    assert schemas.Login(email=raw, password=PASSWORD).email == canonical
    assert schemas.VerifyOtp(email=raw, otp="123456").email == canonical


@pytest.mark.parametrize("raw", [
    "no-domain", "person@example", "first..last@example.com", "first @example.com",
    "first@exa\u00a0mple.com", "person@-example.com", "person@example..com", "person@example.com,other@example.com",
    "person@example.com\nBcc:recipient@example.invalid", "person\u200b@example.com",
])
def test_malformed_addresses_remain_rejected(raw):
    with pytest.raises(ValidationError, match="Enter a valid email address"):
        schemas.Forgot(email=raw)


def register(client, email, role="patient"):
    data = {"name": "Synthetic Applicant", "email": email, "password": PASSWORD, "role": role}
    if role == "doctor":
        data["registration"] = "Synthetic Council · Test 101"
    return client.post("/api/auth/register", json=data)


def test_email_syntax_wrong_credentials_and_recovery_are_distinct(monkeypatch):
    monkeypatch.setattr(email_service, "send_password_reset_otp", lambda *_: True)
    with TestClient(app, headers=HEADERS) as client:
        email = f"Capstone+{uuid4().hex}@Example.invalid"
        signed = register(client, f"\u00a0{email}\u202f")
        assert signed.status_code == 201
        assert signed.json()["email"] == email.lower()
        invalid = client.post("/api/auth/login", json={"email": "person@example", "password": PASSWORD})
        assert invalid.status_code == 422
        assert invalid.json()["fields"] == [{"field": "email",
            "message": "Enter a valid email address, such as name@example.com."}]
        wrong = client.post("/api/auth/login", json={"email": f"\ufeff{email}\ufeff", "password": "Another-password!"})
        unknown = client.post("/api/auth/login", json={"email": f"{uuid4().hex}@example.invalid", "password": PASSWORD})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()
        assert client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
        known = client.post("/api/auth/forgot-password", json={"email": email})
        unknown = client.post("/api/auth/forgot-password", json={"email": f"{uuid4().hex}@example.invalid"})
        assert known.status_code == unknown.status_code == 200
        assert known.json() == unknown.json()


def test_verification_token_belongs_to_signed_in_account_and_doctor_link_is_correct(monkeypatch):
    sent = []
    monkeypatch.setattr(email_service, "send_email", lambda *message: sent.append(message) or True)
    monkeypatch.setenv("FRONTEND_URL", "https://wellnexa.example")
    with TestClient(app, headers=HEADERS) as doctor:
        address = f"doctor-{uuid4().hex}@example.invalid"
        assert register(doctor, address, "doctor").status_code == 201
        assert doctor.post("/api/auth/verify-email/request").status_code == 200
        recipient, _, body, html = sent[-1]
        assert "Professional profile" in html
        assert recipient == address
        assert "https://wellnexa.example/workspace#profile" in body
        assert "Professional profile" in body
        token = re.search(r"Verification token: ([\w-]+)", body)[1]
        payload = {"token": token}
        other = TestClient(app, headers=HEADERS)
        assert other.post("/api/auth/verify-email/confirm", json=payload).status_code == 401
        assert register(other, f"patient-{uuid4().hex}@example.invalid").status_code == 201
        assert other.post("/api/auth/verify-email/confirm", json=payload).status_code == 400
        assert not other.get("/api/auth/me").json()["email_verified"]
        assert doctor.post("/api/auth/verify-email/confirm", json={"token": f"  {token}  "}).status_code == 200
        assert doctor.get("/api/auth/me").json()["email_verified"]
        assert doctor.post("/api/auth/verify-email/confirm", json=payload).status_code == 400
