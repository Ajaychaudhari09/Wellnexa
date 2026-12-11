import base64
import json
import os
import re
import sqlite3
from contextlib import closing
from uuid import uuid4

import fitz
import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient

from backend import store
from backend.backup import backup, restore
from backend.main import app
from backend.store import connect, initialize

HEAD = {"X-WellNexa-Request": "1"}
PASS = "Magnolia-lantern-2049!"


@pytest.fixture(autouse=True)
def clean_db():
    initialize()
    with connect() as db:
        existing = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        db.execute("DELETE FROM limits WHERE key <> 'seed:knowledge'")
    yield
    with connect() as db:
        db.execute("DELETE FROM limits WHERE key <> 'seed:knowledge'")
        cur = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        for u in cur - existing:
            db.execute("DELETE FROM users WHERE id=?", (u,))


def reg(c, role="patient"):
    tok = uuid4().hex[:9]
    r = c.post("/api/auth/register", json={
        "name": f"Sec {tok}", "email": f"{tok}@demo.example", "password": PASS, "role": role,
        "registration": f"REG-{tok}" if role == "doctor" else None,
    })
    assert r.status_code == 201, r.text
    return r.json()


def test_seal_nonce_randomness_tamper_and_context():
    ctx = "user1:lab:rec1"
    c1 = store.seal({"v": 1}, ctx)
    c2 = store.seal({"v": 1}, ctx)
    assert c1 != c2
    assert store.reveal(c1, ctx) == {"v": 1}
    with pytest.raises(InvalidTag):
        store.reveal(c1, "user2:lab:rec1")
    tampered = bytearray(c1)
    tampered[-1] ^= 0xFF
    with pytest.raises(InvalidTag):
        store.reveal(bytes(tampered), ctx)


def test_old_keys_validation_and_rotation(monkeypatch):
    old_k = os.urandom(32)
    old_b64 = base64.urlsafe_b64encode(old_k).decode()
    parsed = store.old_keys(json.dumps({"v0": old_b64}), "v1")
    assert parsed["v0"] == old_k
    with pytest.raises(ValueError):
        store.old_keys(json.dumps({"v1": old_b64}), "v1")
    with pytest.raises(ValueError):
        store.old_keys(json.dumps({"v0": "short"}), "v1")
    with pytest.raises(ValueError):
        store.old_keys(json.dumps({"bad id!": old_b64}), "v1")

    monkeypatch.setitem(store.KEYS, "v0", old_k)
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    sealed_v0 = b"v0:" + nonce + AESGCM(old_k).encrypt(nonce, b"legacy-payload", b"ctx")
    assert store.open_bytes(sealed_v0, "ctx") == b"legacy-payload"


def test_backup_and_restore_encryption(tmp_path):
    src = tmp_path / "src.db"
    arc = tmp_path / "arc.sealed"
    dst = tmp_path / "dst.db"
    key = os.urandom(32)
    with closing(sqlite3.connect(src)) as db:
        db.execute("CREATE TABLE items(val TEXT)")
        db.execute("INSERT INTO items VALUES('secret-health-row')")
        db.commit()
    backup(src, arc, key)
    assert b"secret-health-row" not in arc.read_bytes()
    with pytest.raises(InvalidTag):
        restore(arc, dst, os.urandom(32))
    restore(arc, dst, key)
    with closing(sqlite3.connect(dst)) as db:
        assert db.execute("SELECT val FROM items").fetchone()[0] == "secret-health-row"


def test_schema_migrations_recorded():
    with connect(write=False) as db:
        versions = {r["version"] for r in db.execute("SELECT version FROM schema_migrations").fetchall()}
        assert {1, 2}.issubset(versions)


def test_email_verification_lifecycle_and_throttling(monkeypatch):
    from backend import email_service

    messages = []
    monkeypatch.setattr(email_service, "send_email", lambda *args: messages.append(args) or True)
    monkeypatch.setenv("FRONTEND_URL", "https://wellnexa.example")
    with TestClient(app, headers=HEAD) as c:
        acc = reg(c)
        assert acc["email_verified"] is False
        assert c.get("/api/auth/me").json()["email_verified"] is False

        req1 = c.post("/api/auth/verify-email/request")
        assert req1.status_code == 200
        recipient, subject, body, html = messages[-1]
        assert "workspace#verify-email=" in html
        assert recipient == acc["email"]
        assert subject == "Verify your WellNexa email"
        assert "https://wellnexa.example/workspace#settings" in body
        token = re.search(r"Verification token: ([\w-]+)", body)[1]

        conf = c.post("/api/auth/verify-email/confirm", json={"token": token})
        assert conf.status_code == 200
        assert conf.json()["email_verified"] is True
        assert c.get("/api/auth/me").json()["email_verified"] is True

        assert c.post("/api/auth/verify-email/confirm", json={"token": token}).status_code == 400
        assert c.post("/api/auth/verify-email/request").json()["already_verified"] is True

    with TestClient(app, headers=HEAD) as c2:
        reg(c2)
        for _ in range(3):
            assert c2.post("/api/auth/verify-email/request").status_code == 200
        assert c2.post("/api/auth/verify-email/request").status_code == 429


def test_persistent_consent_preferences():
    with TestClient(app, headers=HEAD) as c:
        reg(c)
        defaults = c.get("/api/health/consent")
        assert defaults.status_code == 200
        assert defaults.json()["allow_ai_analysis"] is False

        upd = c.put("/api/health/consent", json={
            "allow_ai_analysis": True,
            "allow_doctor_sharing": False,
            "data_retention_days": 180,
        })
        assert upd.status_code == 200
        assert c.get("/api/health/consent").json() == {
            "allow_ai_analysis": True,
            "allow_doctor_sharing": False,
            "data_retention_days": 180,
        }


def test_vv_boundaries_idor_csrf_and_replay():
    with TestClient(app, headers=HEAD) as c1, TestClient(app, headers=HEAD) as c2:
        acc = reg(c1)
        reg(c2)
        today = c1.get("/api/health/workspace").json()["today"]

        assert c1.post("/api/health/labs", json={"name": "  ", "value": 10, "unit": "g/dL", "day": today}).status_code == 422
        assert c1.post("/api/health/labs", json={"name": "A" * 201, "value": 10, "unit": "g/dL", "day": today}).status_code == 422
        assert c1.put("/api/health/profile", json={"height": 170, "unexpected": 1}).status_code == 422
        assert c1.post("/api/health/journal", json={"body": "x" * 70000, "day": today}).status_code == 413

        assert c1.post("/api/health/journal", json={"body": "<b>example</b>", "day": today}).status_code == 201
        pdf_res = c1.get("/api/account/export/pdf")
        assert pdf_res.status_code == 200 and pdf_res.content.startswith(b"%PDF")
        assert "script-src 'self'" in pdf_res.headers["content-security-policy"]
        assert pdf_res.headers["x-frame-options"] == "DENY"

        lab_id = c1.post("/api/health/labs", json={"name": "Glucose", "value": 90, "unit": "mg/dL", "day": today}).json()["id"]
        assert c2.delete(f"/api/health/record/{lab_id}").status_code == 404
        assert c1.get("/api/admin/audit").status_code == 403

        assert TestClient(app).post("/api/auth/logout").status_code == 403
        assert c1.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert c1.post("/api/auth/logout", headers={"Origin": "https://foreign.invalid"}).status_code == 403

        with fitz.open() as pdf:
            pdf.new_page().insert_text((50, 50), "Hemoglobin 13.0 g/dL")
            raw = pdf.tobytes()
        up = c1.post("/api/health/documents", data={"category": "report"}, files={"file": ("nested/report.pdf", raw, "application/pdf")})
        assert up.status_code == 202
        assert "/" not in c1.get(f"/api/health/documents/{up.json()['id']}").json()["name"]

        assert c1.post("/api/auth/register", json={"name": "Dup", "email": acc["email"], "password": PASS, "role": "patient"}).status_code == 409
        tok = c1.cookies.get("wn_refresh")
        assert c1.post("/api/auth/refresh").status_code == 200
        assert TestClient(app, headers=HEAD).post("/api/auth/refresh", headers={"Cookie": f"wn_refresh={tok}"}).status_code == 401
        assert c1.get("/api/auth/me").status_code == 401


def test_legacy_v1_to_v2_migration_and_recovery(tmp_path, monkeypatch):
    legacy_db = tmp_path / "wellnexa.db"
    with closing(sqlite3.connect(legacy_db)) as db:
        db.executescript("""
        CREATE TABLE users (
         id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
         role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')), password TEXT NOT NULL,
         registration BLOB, verified INTEGER NOT NULL DEFAULT 0, totp BLOB,
         pending_totp BLOB, totp_step INTEGER NOT NULL DEFAULT -1,
         failures INTEGER NOT NULL DEFAULT 0, locked INTEGER NOT NULL DEFAULT 0
        );
        INSERT INTO users(id,email,name,role,password) VALUES('u1','legacy@demo.example','Legacy','patient','hash');
        """)
        db.commit()

    monkeypatch.setattr(store, "STATE", tmp_path)
    store.initialize()
    with closing(sqlite3.connect(legacy_db)) as db:
        cols = {r[1] for r in db.execute("PRAGMA table_info(users)").fetchall()}
        assert "email_verified" in cols
        versions = {r[0] for r in db.execute("SELECT version FROM schema_migrations").fetchall()}
        assert {1, 2}.issubset(versions)
        assert db.execute("SELECT email_verified FROM users WHERE id='u1'").fetchone()[0] == 0
