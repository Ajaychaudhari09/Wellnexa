"""Local staff controls use synthetic accounts and a disposable test database."""
import csv
import io
import os
import subprocess
import sys
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.store import connect, now
from test_workflows import HEAD, PASS, administrator, client, enroll, register


@pytest.fixture(autouse=True)
def started_app():
    with TestClient(app, headers=HEAD):
        with connect() as db:
            db.execute("DELETE FROM limits WHERE key<>'seed:knowledge'")
        yield


def test_real_mfa_required_for_existing_and_new_staff_routes():
    browser = client()
    browser.get("/health")
    email = f"{uuid4().hex}@demo.example"
    with connect() as db:
        ident = auth.create_user(db, name="Staff Enrollment", email=email, password=PASS, role="admin", verified=True)
    assert browser.post("/api/auth/login", json={"email": email, "password": PASS}).status_code == 200
    assert browser.get("/api/admin/users").status_code == 403
    assert browser.get("/api/admin/overview").status_code == 403
    enroll(browser)
    assert browser.get("/api/admin/overview").status_code == 200
    with connect() as db:
        key = f"staff_mfa:{ident}:%"
        expires = db.execute("SELECT expires FROM limits WHERE key LIKE ?", (key,)).fetchone()[0]
        assert now() < expires <= now() + auth.STAFF_MFA_TTL
        db.execute("UPDATE limits SET expires=? WHERE key LIKE ?", (now()-1, key))
    assert browser.post("/api/auth/refresh").status_code == 200
    assert browser.get("/api/admin/overview").status_code == 403
    with connect() as db:
        # Simulate an old authenticated session predating per-session attestation.
        db.execute("DELETE FROM limits WHERE key LIKE ?", (f"staff_mfa:{ident}:%",))
    assert browser.get("/api/admin/overview").status_code == 403
    assert browser.get("/api/admin/knowledge").status_code == 403
    assert browser.post("/api/demo/admin").status_code == 404


def test_user_filters_and_revoke_are_scoped_and_never_send_secrets():
    admin, patient, second = administrator(), client(), client()
    account = register(patient)
    credentials = {"email": account["email"], "password": PASS}
    assert second.post("/api/auth/login", json=credentials).status_code == 200
    url = "/api/admin/users/query"
    assert patient.get(url).status_code == 403
    result = admin.get(url, params={"q": account["email"], "role": "patient", "verified": "false"}).json()
    assert result["has_more"] is False and len(result["items"]) == 1
    assert {key for key in result["items"][0]} == {
        "id", "name", "email", "role", "email_verified", "verified", "mfa", "locked", "created_at"
    }
    assert admin.get(url, params={"q": "%"}).json()["items"] == []
    page = admin.get("/api/admin/sessions", params={"limit": 100}).json()
    session = next(row for row in page["items"] if row["user_id"] == account["id"])
    assert set(session) == {"id", "user_id", "email", "role", "expires", "revoked"}
    first_url = f"/api/admin/sessions/{session['id']}/revoke"
    assert admin.post(first_url).json() == {"revoked": 1}
    assert admin.post(first_url).json() == {"revoked": 0}
    account_url = f"/api/admin/users/{account['id']}"
    assert admin.post(account_url + "/revoke-all-sessions").json() == {"revoked": 1}
    assert patient.get("/api/auth/me").status_code == 401
    assert second.post("/api/auth/refresh").status_code == 401
    assert admin.patch(account_url, json={"locked": True}).status_code == 200
    assert admin.patch(account_url, json={"reset_failed_logins": True}).status_code == 200
    assert patient.post("/api/auth/login", json=credentials).status_code == 401
    reset = "x" * 64
    with connect() as db:
        db.execute("INSERT INTO resets(hash,user_id,expires) VALUES(?,?,?)",
                   (auth.digest(reset), account["id"], now() + 120))
    new_password = "Magnolia-cypress-2049!"
    assert patient.post("/api/auth/reset", json={"token": reset, "password": new_password}).status_code == 200
    assert patient.post("/api/auth/login", json={**credentials, "password": new_password}).status_code == 401
    assert admin.patch(account_url, json={"locked": False}).status_code == 200
    assert patient.post("/api/auth/login", json={**credentials, "password": new_password}).status_code == 200
    my_admin_id = admin.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/admin/users/{my_admin_id}", json={"locked": True}).status_code == 403


def test_audit_export_redacted_paginated_and_safe_for_spreadsheets():
    admin = administrator()
    with connect() as db:
        auth.audit(db, None, "  =1+1", "staff_csv_test", "anonymous_reference")
        auth.audit(db, None, "plain", "staff_csv_test", "anonymous_reference")
    params = {"category": "staff_csv_test", "subject": "anonymous_reference", "limit": 1}
    assert admin.get("/api/admin/audit/query", params={**params, "from_ts": 20, "to_ts": 10}).status_code == 422
    page = admin.get("/api/admin/audit/query", params=params).json()
    assert page["has_more"] and page["items"][0]["action"] == "plain"
    page = admin.get("/api/admin/audit/query", params={**params, "offset": 1}).json()
    assert not page["has_more"] and page["items"][0]["action"] == "  =1+1"
    fields = {"id", "time", "actor", "subject", "action", "category"}
    assert set(page["items"][0]) == fields
    csv_response = admin.get("/api/admin/audit/export", params={"format": "csv", "category": "staff_csv_test"})
    rows = list(csv.DictReader(io.StringIO(csv_response.text)))
    assert csv_response.headers["cache-control"] == "no-store"
    assert set(rows[1]) == fields and rows[1]["action"] == "'  =1+1"
    json_response = admin.get("/api/admin/audit/export", params={"format": "json", "category": "staff_csv_test"})
    assert set(json_response.json()["items"][0]) == fields


def test_clinician_verification_revocation_also_revokes_sharing_grants_and_sessions():
    admin, doctor, patient = administrator(), client(), client()
    clinician = register(doctor, "doctor")
    account = register(patient)
    enroll(doctor)
    url = f"/api/admin/users/{clinician['id']}"
    assert admin.post(url + "/approve").status_code == 200
    with connect() as db:
        db.execute("INSERT INTO grants(id,patient,doctor,category,expires) VALUES(?,?,?,?,?)",
                   (uuid4().hex, account["id"], clinician["id"], "labs", now() + 3600))
    assert admin.post(url + "/revoke-doctor-verification", json={"reason": "free text is not accepted"}).status_code == 422
    assert admin.post(url + "/revoke-doctor-verification", json={"reason": "review_required"}).status_code == 200
    assert doctor.get("/api/auth/me").status_code == 401
    assert all(row["id"] != clinician["id"] for row in patient.get("/api/doctors").json())
    with connect() as db:
        assert db.execute("SELECT revoked FROM grants WHERE doctor=?", (clinician["id"],)).fetchone()[0] == 1


@pytest.mark.parametrize(("settings", "enabled"), [
    ({}, False),
    ({"WELLNEXA_ENABLE_ADMIN": "1"}, True),
    ({"WELLNEXA_LOCAL_LAUNCH": "1"}, True),
    ({"WELLNEXA_LOCAL_LAUNCH": "1", "WELLNEXA_ENABLE_ADMIN": "0"}, False),
    ({"WELLNEXA_ENABLE_ADMIN": "1", "ENVIRONMENT": "staging"}, False),
])
def test_staff_mount_requires_local_marker_or_explicit_opt_in(tmp_path, settings, enabled):
    cleared = {
        "ENVIRONMENT", "RENDER", "WELLNEXA_ENV", "WELLNEXA_ENABLE_ADMIN", "WELLNEXA_LOCAL_LAUNCH",
        "WELLNEXA_TESTING", "DATABASE_URL", "SUPABASE_DB_URL", "POSTGRES_URL", "WELLNEXA_DEMO",
    }
    env = {key: value for key, value in os.environ.items() if key not in cleared}
    result = subprocess.run(
        [sys.executable, "-c", "from backend.main import app; paths = app.openapi()['paths']; "
         f"assert ('/api/admin/users' in paths) is {enabled}; "
         f"assert ('/api/admin/overview' in paths) is {enabled}"],
        env={**env, "WELLNEXA_STATE": str(tmp_path), **settings},
        text=True, capture_output=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr
