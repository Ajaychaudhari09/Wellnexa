import re
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import auth, email_service
from backend.main import app
from backend.store import connect, initialize

HEAD = {"X-WellNexa-Request": "1"}
PASSWORD = "Magnolia-lantern-2049!"


def test_normal_account_entry_roundtrip_and_session_lifecycle(monkeypatch):
    recipient = f"synthetic+{uuid4().hex}@example.invalid"
    pasted = f"\ufeff {recipient.upper()}\u00a0"
    messages = []
    monkeypatch.setattr(email_service, "send_email", lambda *args: messages.append(args) or True)
    monkeypatch.setenv("FRONTEND_URL", "http://127.0.0.1:3000")

    with TestClient(app, headers=HEAD) as new_account:
        credentials = {"email": pasted, "password": PASSWORD}
        created = new_account.post("/api/auth/register", json={**credentials, "name": "Synthetic Patient"})
        assert created.status_code == 201
        assert created.json()["email"] == recipient
        assert not created.json()["email_verified"]
        assert new_account.post("/api/auth/verify-email/request").status_code == 200
        assert len(messages) == 1 and messages[0][0] == recipient
        token = re.search(r"Verification token: ([A-Za-z0-9_-]+)", messages[0][2]).group(1)
        assert new_account.post("/api/auth/verify-email/confirm", json={"token": token}).status_code == 200
        assert new_account.get("/api/auth/me").json()["email_verified"] is True
        assert new_account.post("/api/auth/logout").status_code == 200
        assert new_account.get("/api/auth/me").status_code == 401

        with TestClient(app, headers=HEAD) as fresh_client:
            login = fresh_client.post("/api/auth/login", json=credentials)
            assert login.status_code == 200 and login.json()["email_verified"] is True
            access = fresh_client.post("/api/auth/refresh")
            assert access.status_code == 200
            assert fresh_client.post("/api/auth/logout").status_code == 200
            assert fresh_client.post("/api/auth/refresh").status_code == 401
            assert fresh_client.get("/api/auth/me", headers={
                "Authorization": f"Bearer {access.json()['access_token']}"
            }).status_code == 401


def test_role_specific_registration_guidance_does_not_verify_a_license():
    credentials = {"name": "Synthetic Clinician", "email": f"doctor-format-{uuid4().hex}@example.invalid",
                   "password": PASSWORD, "role": "doctor", "council": "Gujarat Medical Council"}
    with TestClient(app, headers=HEAD, client=("doctor-format-qa", 50000)) as browser:
        bad_council = browser.post("/api/auth/register", json={**credentials, "council": "123", "registration": "G-1234"})
        assert bad_council.status_code == 422 and "Issuing medical council" in bad_council.json()["detail"]
        bad_number = browser.post("/api/auth/register", json={**credentials, "registration": "no-number"})
        assert bad_number.status_code == 422 and "your certificate" in bad_number.json()["detail"]
        missing_number = browser.post("/api/auth/register", json=credentials)
        assert missing_number.status_code == 422 and "Professional registration number" in missing_number.json()["detail"]
        patient_fields = browser.post("/api/auth/register", json={**credentials, "role": "patient", "registration": "G-1234"})
        assert patient_fields.status_code == 422 and "Choose Doctor" in patient_fields.json()["detail"]
        accepted = browser.post("/api/auth/register", json={**credentials, "registration": "ABC/123456789-A"})
        assert accepted.status_code == 201, accepted.text
        assert not accepted.json()["verified"]
        ident = accepted.json()["id"]
        with connect() as db:
            saved = db.execute("SELECT registration FROM users WHERE id=?", (ident,)).fetchone()["registration"]
        assert auth.reveal(saved, f"registration:{ident}") == "Gujarat Medical Council · ABC/123456789-A"
        assert browser.get("/api/appointments").status_code == 403
        duplicate = browser.post("/api/auth/register", json={**credentials, "registration": "ABC/123456789-A"})
        assert duplicate.status_code == 409 and duplicate.json()["detail"] == "Unable to register with these details."


def test_login_credential_error_is_the_same_for_unknown_email_and_bad_password():
    email = f"known-{uuid4().hex}@example.invalid"
    with TestClient(app, headers=HEAD, client=("login-format-qa", 50000)) as browser:
        test_account = browser.post("/api/auth/register", json={"name": "Synthetic Patient", "email": email, "password": PASSWORD})
        assert test_account.status_code == 201
        bad_pass = browser.post("/api/auth/login", json={"email": email, "password": "wrong-synthetic-password"})
        bad_email = browser.post("/api/auth/login", json={"email": f"unknown-{uuid4().hex}@example.invalid", "password": "wrong-synthetic-password"})
        assert bad_pass.status_code == bad_email.status_code == 401
        assert bad_pass.json() == bad_email.json()
        assert "Forgot password" in bad_pass.json()["detail"]


def test_storage_duplicate_email_returns_a_conflict_without_changing_original():
    initialize()
    account = {"name": "First Account", "email": f"existing-{uuid4().hex}@example.invalid",
               "role": "patient", "password": PASSWORD}
    with connect() as db:
        ident = auth.create_user(db, **account)
        with pytest.raises(HTTPException) as conflict:
            auth.create_user(db, **{**account, "name": "Other Name"})
        assert conflict.value.status_code == 409
        original = db.execute("SELECT id,name FROM users WHERE email=?", (account["email"],)).fetchone()
        assert original["id"] == ident and original["name"] == account["name"]
