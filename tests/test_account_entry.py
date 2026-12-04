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
