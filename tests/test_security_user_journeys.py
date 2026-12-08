"""Defensive route-level checks using synthetic accounts in an isolated normal app."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import fitz
import pyotp
import pytest
from fastapi.testclient import TestClient

from backend import files, store
from backend.main import app
from backend.store import connect

ORIGIN = "http://localhost:3000"
HEAD = {"X-WellNexa-Request": "1", "Origin": ORIGIN}
PASSWORD = "Synthetic-waterfall-38473!"


@pytest.fixture(autouse=True)
def isolated_security_state(tmp_path, monkeypatch):
    # These journeys create verified test clinicians and accounts. A private
    # database per case prevents directory and rate-limit state leaking into
    # another test, without changing any app policy.
    assert not store.PRODUCTION and not store.USE_POSTGRES
    monkeypatch.setattr(store, "STATE", tmp_path)


def register(client, role="patient"):
    token = uuid4().hex[:12]
    fields = {"name": f"Security fixture {role} {token}", "email": f"{token}@fixture.example",
              "password": PASSWORD, "role": role}
    if role == "doctor":
        fields["registration"] = "SYN-" + token
    response = client.post("/api/auth/register", json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def make_report():
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 55), "Synthetic security fixture\nHemoglobin 13.2 g/dL (12.0-15.0)", fontsize=17)
        return doc.tobytes()


def test_normal_report_to_export_and_journal_stay_in_owner_account():
    with TestClient(app, headers=HEAD, client=("127.0.0.31", 50000)) as owner, TestClient(app, headers=HEAD, client=("127.0.0.32", 50000)) as other, TestClient(app, headers=HEAD, client=("127.0.0.33", 50000)) as anon:
        register(owner)
        register(other)
        doc_bytes = make_report()
        uploaded = owner.post("/api/health/documents", data={"category": "report"},
                              files={"file": ("isolated.pdf", doc_bytes, "application/pdf")})
        assert uploaded.status_code == 202, uploaded.text
        document = uploaded.json()["id"]
        assert files.run_one()
        path = "/api/health/documents/" + document
        preview = owner.get(path)
        assert preview.status_code == 200, preview.text
        candidate = next(row for row in preview.json()["candidates"] if row["name"] == "Hemoglobin")
        value = 13.7
        confirm = {"idempotency_key": uuid4().hex, "items": [{
            "candidate_id": candidate["candidate_id"], "lab": {
                "name": "Hemoglobin", "value": value, "unit": "g/dL", "low": 12, "high": 15, "day": "2026-01-02"
            }}]}
        assert all(other.get(path + suffix).status_code == 404
                   for suffix in ("", "/download", "/signed-url", "/download?inline=true"))
        assert anon.get(path + "/download").status_code == 401
        assert other.patch(path + "/review-note", json={"note": "Should never save"}).status_code == 404
        assert other.post(path + "/confirm", json=confirm).status_code == 404
        assert other.delete("/api/health/record/" + document).status_code == 404
        assert document not in other.get("/api/health/documents").text
        confirmed = owner.post(path + "/confirm", json=confirm)
        assert confirmed.status_code == 200, confirmed.text
        assert owner.get(path + "/download").content == doc_bytes
        before = owner.get("/api/health/journal").json()
        private_marker = "Unique synthetic journal phrase " + uuid4().hex
        journal = owner.post("/api/health/journal", json={"body": private_marker, "day": "2026-01-02"})
        assert journal.status_code == 201
        assert len(owner.get("/api/health/journal").json()) == len(before) + 1
        assert private_marker not in other.get("/api/health/journal").text
        assert private_marker not in other.get("/api/health/workspace").text
        assert other.delete("/api/health/record/" + journal.json()["id"]).status_code == 404
        mine = owner.get("/api/account/export/json")
        their = other.get("/api/account/export/json")
        assert mine.status_code == their.status_code == 200
        assert mine.json()["tables"]["lab_results"]["rows"][0]["value"] == value
        assert not their.json()["tables"]["lab_results"]["rows"]
        assert private_marker not in mine.text and document not in mine.text
        assert anon.get("/api/account/export/json").status_code == 401


def test_doctor_role_without_grant_appointment_release_revoke_and_demo_absence():
    with TestClient(app, headers=HEAD, client=("127.0.0.34", 50000)) as patient, TestClient(app, headers=HEAD, client=("127.0.0.35", 50000)) as clinician:
        patient_id = register(patient)["id"]
        clinician_id = register(clinician, "doctor")["id"]
        setup = clinician.post("/api/auth/totp/setup")
        assert setup.status_code == 200
        code = pyotp.TOTP(setup.json()["secret"]).now()
        assert clinician.post("/api/auth/totp/confirm", json={"code": code}).status_code == 200
        assert clinician.get("/api/doctor/patients").status_code == 403
        # Fixture-only: simulate completed operator credential review, not a public verification bypass.
        with connect() as db:
            db.execute("UPDATE users SET verified=1 WHERE id=?", (clinician_id,))
        lab = patient.post("/api/health/labs", json={"name": "Fixture shared lab", "value": 42,
                           "unit": "mg/dL", "day": "2026-01-02"})
        assert lab.status_code == 201
        assert patient.post("/api/health/journal", json={"body": "Non-shareable journal marker", "day": "2026-01-02"}).status_code == 201
        when = (datetime.now(timezone.utc) + timedelta(hours=48)).replace(second=0, microsecond=0).isoformat()
        assert clinician.post("/api/doctor/availability", json={"when": when}).status_code == 200
        booking = patient.post("/api/appointments", json={"doctor": clinician_id,
            "when": when,
            "reason": "Synthetic review"})
        assert booking.status_code == 201, booking.text
        visit = booking.json()["id"]
        assert patient.patch(f"/api/appointments/{visit}", json={"status": "approved"}).status_code == 409
        path = f"/api/doctor/patients/{patient_id}"
        assert clinician.get(path).status_code == 404
        assert clinician.patch(f"/api/appointments/{visit}", json={"status": "approved"}).status_code == 200
        assert clinician.get(path).status_code == 404  # an appointment does not grant record access
        assert patient.post("/api/grants", json={"doctor": clinician_id, "categories": ["labs"], "days": 1}).status_code == 201
        shared = clinician.get(path)
        assert shared.status_code == 200
        assert set(shared.json()) == {"labs", "notes"}
        assert [row["id"] for row in shared.json()["labs"]] == [lab.json()["id"]]
        assert clinician.get("/api/health/journal").status_code == 403
        assert clinician.get("/api/account/export/pdf").status_code == 403
        grant = patient.get("/api/grants").json()[0]["id"]
        assert patient.put("/api/health/consent", json={"allow_doctor_sharing": False, "allow_ai_analysis": False}).status_code == 200
        assert clinician.get(path).status_code == 404
        assert patient.put("/api/health/consent", json={"allow_doctor_sharing": True, "allow_ai_analysis": False}).status_code == 200
        assert clinician.get(path).status_code == 200
        assert patient.delete("/api/grants/" + grant).status_code == 200
        assert clinician.get(path).status_code == 404
        assert clinician.get("/api/doctor/patients").json() == []
        assert patient.get("/api/status").json()["demo"] is False
        assert patient.get("/api/demo/source").status_code == 404
        assert patient.post("/api/demo/patient").status_code == 404
        assert patient.get("/api/admin/account-activity").status_code == 403


def test_origin_denials_have_no_mutation_and_logout_revokes_real_session():
    with TestClient(app, client=("127.0.0.36", 50000)) as client, TestClient(app, headers=HEAD, client=("127.0.0.37", 50000)) as separate:
        signed = client.post("/api/auth/register", headers=HEAD, json={"name": "Synthetic session fixture",
            "email": f"{uuid4().hex}@fixture.example", "password": PASSWORD, "role": "patient"})
        assert signed.status_code == 201
        account = signed.json()
        access = account["access_token"]
        assert separate.post("/api/auth/login", json={"email": account["email"], "password": PASSWORD}).status_code == 200
        consent = "/api/health/consent"
        update = {"allow_ai_analysis": True, "allow_doctor_sharing": False}
        assert client.put(consent, json=update, headers={"Origin": ORIGIN}).status_code == 403
        remote_origin = "https://separate-fixture.example"
        remote = client.put(consent, json=update, headers={**HEAD, "Origin": remote_origin})
        assert remote.status_code == 403 and "access-control-allow-origin" not in remote.headers
        assert client.put(consent, json=update, headers={"X-WellNexa-Request": "1", "Sec-Fetch-Site": "cross-site"}).status_code == 403
        preflight = client.options(consent, headers={"Origin": remote_origin, "Access-Control-Request-Method": "PUT"})
        assert preflight.status_code == 204 and "access-control-allow-origin" not in preflight.headers
        assert client.get(consent).json()["allow_ai_analysis"] is False
        allowed = client.put(consent, json=update, headers=HEAD)
        assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == ORIGIN
        assert client.get(consent).json()["allow_ai_analysis"] is True
        assert client.post("/api/auth/logout", headers=HEAD).status_code == 200
        assert client.get("/api/health/workspace").status_code == 401
        assert client.get("/api/health/workspace", headers={"Authorization": "Bearer " + access}).status_code == 401
        assert client.post("/api/auth/refresh", headers=HEAD).status_code == 401
        assert separate.get("/api/health/workspace").status_code == 200


def test_production_http_surface_omits_admin_and_demo_without_database_access(tmp_path):
    # Import production settings in a fresh process. Use a reserved fixture host
    # and do not run lifespan or database-backed routes.
    import base64
    import os
    import subprocess
    import sys

    env = {
        **os.environ, "WELLNEXA_TESTING": "1", "WELLNEXA_STATE": str(tmp_path),
        "RENDER": "true", "WELLNEXA_ENV": "production", "WELLNEXA_DEMO": "0",
        "WELLNEXA_PUBLIC_URL": "https://api.example.test", "FRONTEND_URL": "https://app.example.test",
        "DATABASE_URL": "postgresql://fixture:fixture@db.example.test/fixture?sslmode=verify-full",
        "SUPABASE_DB_URL": "", "POSTGRES_URL": "", "SUPABASE_URL": "https://storage.example.test",
        "SUPABASE_SERVICE_ROLE_KEY": "fixture-not-a-real-key", "WELLNEXA_DOCUMENT_STORAGE": "supabase",
        "EMAIL_PROVIDER": "resend", "RESEND_API_KEY": "fixture-not-a-real-key", "RESEND_FROM": "Fixture <mail@example.test>",
        "WELLNEXA_JWT_KEY": base64.urlsafe_b64encode(b"j" * 32).decode(),
        "WELLNEXA_DATA_KEY": base64.urlsafe_b64encode(b"d" * 32).decode(),
    }
    script = """
from fastapi.testclient import TestClient
from backend.main import app
client = TestClient(app, base_url='https://api.example.test')
assert client.get('/api/status').json()['demo'] is False
for path in ('/api/admin/users', '/api/admin/account-activity', '/api/demo/source'):
    assert client.get(path).status_code == 404, path
for role in ('patient', 'doctor', 'admin'):
    assert client.post('/api/demo/' + role, headers={'X-WellNexa-Request': '1',
        'Origin': 'https://app.example.test'}).status_code == 404, role
assert TestClient(app, base_url='https://wrong.example.test').get('/api/status').status_code == 400
"""
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
