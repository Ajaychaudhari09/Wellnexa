from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pyotp
import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.store import connect, initialize, now, seal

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
        "name": f"MVV {tok}", "email": f"{tok}@demo.example", "password": PASS, "role": role,
        "registration": f"REG-{tok}" if role == "doctor" else None,
    })
    assert r.status_code == 201, r.text
    return r.json()


def verified_doctor():
    dc = TestClient(app, headers=HEAD)
    doc = reg(dc, "doctor")
    sec = dc.post("/api/auth/totp/setup").json()["secret"]
    assert dc.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(sec).now()}).status_code == 200
    ac = TestClient(app, headers=HEAD)
    a_email = f"adm-{uuid4().hex[:8]}@demo.example"
    a_sec = pyotp.random_base32()
    with connect() as db:
        aid = auth.create_user(db, name="Admin", email=a_email, password=PASS, role="admin", verified=True)
        db.execute("UPDATE users SET totp=? WHERE id=?", (seal(a_sec, f"totp:{aid}"), aid))
    assert ac.post("/api/auth/login", json={"email": a_email, "password": PASS, "code": pyotp.TOTP(a_sec).now()}).status_code == 200
    assert ac.post(f"/api/admin/users/{doc['id']}/approve").status_code == 200
    return dc, doc


def test_mandatory_negative_scenarios_and_abnormal_preservation():
    with TestClient(app, headers=HEAD) as p1, TestClient(app, headers=HEAD) as p2, TestClient(app, headers=HEAD) as unv_doc:
        u1 = reg(p1, "patient")
        reg(p2, "patient")
        d_unv = reg(unv_doc, "doctor")
        dc, doc = verified_doctor()

        # 3. Booking an unavailable/unverified doctor rejected (404)
        fut = (datetime.now(timezone.utc) + timedelta(days=2)).replace(second=0, microsecond=0).isoformat()
        assert p1.post("/api/appointments", json={"doctor": d_unv["id"], "when": fut}).status_code == 404

        # 7 & 8. Patient or unverified doctor issuing official prescription rejected (403)
        assert dc.post("/api/doctor/availability", json={"when": fut}).status_code == 200
        appt_id = p1.post("/api/appointments", json={"doctor": doc["id"], "when": fut}).json()["id"]
        assert dc.patch(f"/api/appointments/{appt_id}", json={"status": "approved"}).status_code == 200
        rx = {"medicines": [{"name": "Amoxicillin", "dose": "500mg", "frequency": "Twice daily", "duration": "5 days"}]}
        assert p1.post(f"/api/appointments/{appt_id}/prescriptions", json=rx).status_code == 403
        assert unv_doc.post(f"/api/appointments/{appt_id}/prescriptions", json=rx).status_code == 403

        # 9. User promoting themselves to admin rejected (403)
        assert p1.patch(f"/api/admin/users/{u1['id']}/role", json={"role": "admin"}).status_code == 403
        assert p1.post("/api/auth/register", json={
            "name": "Esc", "email": f"{uuid4().hex[:8]}@demo.example", "password": PASS, "role": "admin"
        }).status_code == 422

        # 10. Future date of birth rejected (422)
        future_dob = (date.today() + timedelta(days=2)).isoformat()
        assert p1.put("/api/health/profile", json={"birth": future_dob}).status_code == 422

        # 11. Negative medication quantity rejected (422)
        today = p1.get("/api/health/workspace").json()["today"]
        assert p1.post("/api/health/medicines", json={
            "name": "TestMed", "dose": "10mg", "frequency": "Daily",
            "start": today, "end": today, "times": ["08:00"], "quantity": -1
        }).status_code == 422

        # 14. Expired verification/reset token rejected (400)
        p1.post("/api/auth/verify-email/request")
        with connect() as db:
            db.execute("UPDATE email_verifications SET expires=? WHERE user_id=?", (now() - 10, u1["id"]))
        assert p1.post("/api/auth/verify-email/confirm", json={"token": "x" * 43}).status_code == 400

        # 24. Invalid nutrition measurements rejected (422)
        assert p1.post("/api/health/foods", json={"food": "Banana", "grams": -50, "meal": "Breakfast", "day": today}).status_code == 422
        assert p1.post("/api/health/foods", json={"food": "UnknownFoodXYZ", "grams": 100, "meal": "Breakfast", "day": today}).status_code == 422

        # Legitimate exception: clinically abnormal lab result is preserved and flagged, NOT rejected
        abn = p1.post("/api/health/labs", json={
            "name": "Hemoglobin", "value": 8.2, "unit": "g/dL", "low": 12.0, "high": 15.5, "day": today
        })
        assert abn.status_code == 201
        ws = p1.get("/api/health/workspace").json()
        lab_row = next(r for r in ws["rows"] if r["id"] == abn.json()["id"])
        assert lab_row["range_status"] == "Below range"
        assert any(f["name"] == "Hemoglobin" for f in ws["preventive"]["flags"])


def test_concurrent_exclusive_slot_booking_only_one_succeeds():
    dc, doc = verified_doctor()
    slot = (datetime.now(timezone.utc) + timedelta(days=5)).replace(second=0, microsecond=0).isoformat()

    assert dc.post("/api/doctor/availability", json={"when": slot}).status_code == 200
    with TestClient(app, headers=HEAD) as p1, TestClient(app, headers=HEAD) as p2:
        reg(p1, "patient")
        reg(p2, "patient")

        def book(client):
            return client.post("/api/appointments", json={"doctor": doc["id"], "when": slot}).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(book, (p1, p2)))

        assert sorted(codes) == [201, 409]
