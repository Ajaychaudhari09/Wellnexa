from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import pyotp
import pytest
from fastapi.testclient import TestClient

from backend import auth
from backend.main import app
from backend.store import connect, initialize, now, seal

HEAD = {"X-WellNexa-Request": "1"}
PASS = "Magnolia-lantern-2049!"



@pytest.fixture(autouse=True)
def clean_state_for_logic_tests():
    initialize()
    with connect() as db:
        existing_users = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        db.execute("DELETE FROM limits")
    yield
    with connect() as db:
        db.execute("DELETE FROM limits")
        current_users = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        for uid_val in current_users - existing_users:
            db.execute("DELETE FROM users WHERE id=?", (uid_val,))


@pytest.fixture
def patient_client():
    with TestClient(app, headers=HEAD) as c:
        token = uuid4().hex[:9]
        res = c.post("/api/auth/register", json={
            "name": f"Patient {token}",
            "email": f"{token}@demo.example",
            "password": PASS,
            "role": "patient",
        })
        assert res.status_code == 201, res.text
        c.user = res.json()
        yield c


def make_client():
    return TestClient(app, headers=HEAD)


def make_verified_doctor():
    doc_client = make_client()
    token = uuid4().hex[:9]
    res = doc_client.post("/api/auth/register", json={
        "name": f"Doctor {token}",
        "email": f"{token}@demo.example",
        "password": PASS,
        "role": "doctor",
        "registration": f"REG-{token}",
    })
    assert res.status_code == 201, res.text
    doc = res.json()
    setup = doc_client.post("/api/auth/totp/setup")
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    confirm = doc_client.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()})
    assert confirm.status_code == 200

    # Approve via direct admin account
    admin_client = make_client()
    admin_email = f"admin-{uuid4().hex[:8]}@demo.example"
    admin_secret = pyotp.random_base32()
    with connect() as db:
        ident = auth.create_user(db, name="Admin", email=admin_email, password=PASS, role="admin", verified=True)
        db.execute("UPDATE users SET totp=? WHERE id=?", (seal(admin_secret, f"totp:{ident}"), ident))
    login = admin_client.post("/api/auth/login", json={
        "email": admin_email,
        "password": PASS,
        "code": pyotp.TOTP(admin_secret).now(),
    })
    assert login.status_code == 200
    assert admin_client.post(f"/api/admin/users/{doc['id']}/approve").status_code == 200
    return doc_client, doc


# --- 1. Care / Appointment date, timezone, and state transition tests ---

def test_appointment_booking_date_and_timezone_boundaries(patient_client):
    doc_client, doc = make_verified_doctor()
    doc_id = doc["id"]

    # Naive datetime rejected
    naive = (datetime.now(timezone.utc) + timedelta(days=2)).replace(tzinfo=None).isoformat()
    assert patient_client.post("/api/appointments", json={"doctor": doc_id, "when": naive}).status_code == 422

    # Past booking rejected
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert patient_client.post("/api/appointments", json={"doctor": doc_id, "when": past}).status_code == 422

    # Now / sub-minute rounding down to <= now() rejected
    just_now = datetime.now(timezone.utc).replace(second=0, microsecond=0).isoformat()
    assert patient_client.post("/api/appointments", json={"doctor": doc_id, "when": just_now}).status_code == 422

    # Beyond 1-year horizon rejected
    too_far = (datetime.now(timezone.utc) + timedelta(days=367)).isoformat()
    assert patient_client.post("/api/appointments", json={"doctor": doc_id, "when": too_far}).status_code == 422

    # Offset crossing UTC midnight stores exact UTC epoch
    ist = ZoneInfo("Asia/Kolkata")
    ist_dt = (datetime.now(ist) + timedelta(days=2)).replace(hour=0, minute=30, second=45, microsecond=0)
    assert doc_client.post("/api/doctor/availability", json={"when": ist_dt.isoformat()}).status_code == 200
    res = patient_client.post("/api/appointments", json={"doctor": doc_id, "when": ist_dt.isoformat()})
    assert res.status_code == 201, res.text
    appt_id = res.json()["id"]
    appts = patient_client.get("/api/appointments").json()
    stored = next(a for a in appts if a["id"] == appt_id)
    expected_slot = int(ist_dt.timestamp()) // 60 * 60
    assert stored["when"] == expected_slot

    # Duplicate slot for same patient (external) rejected with 409
    assert patient_client.post("/api/appointments", json={"external": "Outside Clinic", "when": ist_dt.isoformat()}).status_code == 409

    # Duplicate slot for same doctor by another patient rejected with 409
    other = make_client()
    other_reg = other.post("/api/auth/register", json={
        "name": "Other Patient", "email": f"{uuid4().hex[:8]}@demo.example", "password": PASS, "role": "patient"
    })
    assert other_reg.status_code == 201
    assert other.post("/api/appointments", json={"doctor": doc_id, "when": ist_dt.isoformat()}).status_code == 409


def test_appointment_state_transitions_and_authorization(patient_client):
    doc_client, doc = make_verified_doctor()
    doc_id = doc["id"]

    future = (datetime.now(timezone.utc) + timedelta(days=2)).replace(second=0, microsecond=0).isoformat()
    assert doc_client.post("/api/doctor/availability", json={"when": future}).status_code == 200
    appt_id = patient_client.post("/api/appointments", json={"doctor": doc_id, "when": future}).json()["id"]

    # Unauthorized other patient cannot cancel or view
    other = make_client()
    other.post("/api/auth/register", json={
        "name": "Other", "email": f"{uuid4().hex[:8]}@demo.example", "password": PASS, "role": "patient"
    })
    assert other.patch(f"/api/appointments/{appt_id}", json={"status": "cancelled"}).status_code == 404

    # Other doctor cannot approve
    other_doc_client, _ = make_verified_doctor()
    assert other_doc_client.patch(f"/api/appointments/{appt_id}", json={"status": "approved"}).status_code == 404

    # Patient cannot approve or complete requested appointment
    assert patient_client.patch(f"/api/appointments/{appt_id}", json={"status": "approved"}).status_code == 409
    assert patient_client.patch(f"/api/appointments/{appt_id}", json={"status": "completed"}).status_code == 409

    # Doctor cannot complete requested appointment before approval
    assert doc_client.patch(f"/api/appointments/{appt_id}", json={"status": "completed"}).status_code == 409

    # Doctor approves future appointment
    assert doc_client.patch(f"/api/appointments/{appt_id}", json={"status": "approved"}).status_code == 200

    # Early completion (slot > now()) rejected
    assert doc_client.patch(f"/api/appointments/{appt_id}", json={"status": "completed"}).status_code == 409

    # Simulate scheduled time having arrived (slot <= now()) -> completion succeeds
    with connect() as db:
        db.execute("UPDATE appointments SET slot=? WHERE id=?", (now() - 60, appt_id))
    assert doc_client.patch(f"/api/appointments/{appt_id}", json={"status": "completed"}).status_code == 200

    # Cannot transition out of completed
    assert doc_client.patch(f"/api/appointments/{appt_id}", json={"status": "cancelled"}).status_code == 409

    # Expired approval (slot <= now() while still requested) rejected
    future2 = (datetime.now(timezone.utc) + timedelta(days=3)).replace(second=0, microsecond=0).isoformat()
    assert doc_client.post("/api/doctor/availability", json={"when": future2}).status_code == 200
    appt2_id = patient_client.post("/api/appointments", json={"doctor": doc_id, "when": future2}).json()["id"]
    with connect() as db:
        db.execute("UPDATE appointments SET slot=? WHERE id=?", (now() - 10, appt2_id))
    assert doc_client.patch(f"/api/appointments/{appt2_id}", json={"status": "approved"}).status_code == 409

    # External appointment: scheduled -> completed after scheduled time works for patient
    future3 = (datetime.now(timezone.utc) + timedelta(days=4)).replace(second=0, microsecond=0).isoformat()
    ext_id = patient_client.post("/api/appointments", json={"external": "Lab Clinic", "when": future3}).json()["id"]
    assert patient_client.patch(f"/api/appointments/{ext_id}", json={"status": "completed"}).status_code == 409
    with connect() as db:
        db.execute("UPDATE appointments SET slot=? WHERE id=?", (now() - 120, ext_id))
    assert patient_client.patch(f"/api/appointments/{ext_id}", json={"status": "completed"}).status_code == 200


def test_only_published_availability_can_be_booked_or_rescheduled(patient_client):
    clinician, doc = make_verified_doctor()
    doctor_id = doc["id"]
    availability = f"/api/doctors/{doctor_id}/slots"
    target = (datetime.now(timezone.utc) + timedelta(days=1)).replace(second=0, microsecond=0)
    later = target + timedelta(hours=30)
    payload = {"doctor": doctor_id, "when": target.isoformat()}
    assert patient_client.get(availability).json() == {"slots": [], "duration_minutes": 30}
    assert patient_client.post("/api/appointments", json=payload).status_code == 409
    assert patient_client.post("/api/doctor/availability", json=payload).status_code == 403
    for opened in (target, later):
        assert clinician.post("/api/doctor/availability", json={"when": opened.isoformat()}).status_code == 200
    assert clinician.post("/api/doctor/availability", json={"when": (target + timedelta(minutes=15)).isoformat()}).status_code == 409
    assert patient_client.get(availability).json()["slots"] == [target.timestamp(), later.timestamp()]
    confirmed_request = patient_client.post("/api/appointments", json=payload)
    assert confirmed_request.status_code == 201
    assert confirmed_request.json()["status"] == "requested"
    ident = confirmed_request.json()["id"]
    assert patient_client.get(availability).json()["slots"] == [later.timestamp()]
    assert patient_client.get(availability, params={"reschedule_id": ident}).json()["slots"] == [later.timestamp()]
    assert not any(it["id"] == "visit." + ident for it in patient_client.get("/api/health/workspace").json()["reminders"])
    assert clinician.patch("/api/appointments/" + ident, json={"status": "approved"}).status_code == 200
    reminder = next(it for it in patient_client.get("/api/health/workspace").json()["reminders"] if it["id"] == "visit." + ident)
    assert reminder["when"] == int(target.timestamp()) - 3600
    assert patient_client.patch("/api/appointments/" + ident + "/time", json={"when": (target + timedelta(hours=9)).isoformat()}).status_code == 409
    moved = patient_client.patch("/api/appointments/" + ident + "/time", json={"when": later.isoformat()})
    assert moved.json()["status"] == "requested"
    assert not any(it["id"] == "visit." + ident for it in patient_client.get("/api/health/workspace").json()["reminders"])
    assert patient_client.get(availability).json()["slots"] == [target.timestamp()]
    assert clinician.delete("/api/doctor/availability/" + str(int(target.timestamp()))).status_code == 200
    assert patient_client.get(availability).json()["slots"] == []
    assert patient_client.patch("/api/appointments/" + ident, json={"status":"cancelled"}).status_code == 200
    assert patient_client.get(availability, params={"reschedule_id": ident}).status_code == 409


# --- 2. Future-dose guard, measurements, patient-local dates, DST ---

def test_future_dose_and_measurement_guards(patient_client):
    tz = ZoneInfo("America/New_York")
    assert patient_client.put("/api/health/profile", json={"timezone": "America/New_York"}).status_code == 200

    local_now = datetime.now(tz)
    today = local_now.date()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)

    # Create medicine covering yesterday through tomorrow with a past time and a future time today
    past_t = (local_now - timedelta(minutes=10)).time().replace(second=0, microsecond=0)
    future_t = (local_now + timedelta(minutes=10)).time().replace(second=0, microsecond=0)
    # Handle near-midnight wrap cleanly by picking fixed times if needed
    if past_t >= local_now.time() or future_t <= local_now.time():
        past_t = time(0, 0)
        future_t = time(23, 59)

    med_res = patient_client.post("/api/health/medicines", json={
        "name": "Vitamin D",
        "dose": "1000 IU",
        "frequency": "Twice daily",
        "start": yesterday.isoformat(),
        "end": tomorrow.isoformat(),
        "times": [past_t.strftime("%H:%M"), future_t.strftime("%H:%M")],
        "quantity": 10,
        "threshold": 2,
    })
    assert med_res.status_code == 201, med_res.text
    med_id = med_res.json()["id"]
    doses = {row["time"][:5]: row for row in patient_client.get("/api/health/workspace").json()["doses"]
             if row["medicine"] == med_id}
    assert doses[past_t.strftime("%H:%M")]["recordable"]
    if future_t > local_now.time():
        assert not doses[future_t.strftime("%H:%M")]["recordable"]

    # Historical dose (yesterday) is valid
    assert patient_client.post(f"/api/health/medicines/{med_id}/dose", json={
        "day": yesterday.isoformat(), "time": future_t.strftime("%H:%M"), "status": "taken"
    }).status_code == 200

    # Today's past dose is valid
    assert patient_client.post(f"/api/health/medicines/{med_id}/dose", json={
        "day": today.isoformat(), "time": past_t.strftime("%H:%M"), "status": "taken"
    }).status_code == 200

    # Today's future dose is rejected (422)
    if future_t > local_now.time():
        assert patient_client.post(f"/api/health/medicines/{med_id}/dose", json={
            "day": today.isoformat(), "time": future_t.strftime("%H:%M"), "status": "taken"
        }).status_code == 422

    # Tomorrow's dose is rejected (422)
    assert patient_client.post(f"/api/health/medicines/{med_id}/dose", json={
        "day": tomorrow.isoformat(), "time": past_t.strftime("%H:%M"), "status": "taken"
    }).status_code == 422

    # Measurement guards: future day rejected
    assert patient_client.post("/api/health/metrics", json={
        "metric": "pulse", "value": 72, "day": tomorrow.isoformat()
    }).status_code == 422

    # Naive measured_at rejected
    assert patient_client.post("/api/health/metrics", json={
        "metric": "pulse", "value": 72, "day": today.isoformat(),
        "measured_at": local_now.replace(tzinfo=None).isoformat()
    }).status_code == 422

    # Future measured_at rejected
    assert patient_client.post("/api/health/metrics", json={
        "metric": "pulse", "value": 72, "day": today.isoformat(),
        "measured_at": (local_now + timedelta(minutes=5)).isoformat()
    }).status_code == 422

    # DST fallback instant comparison (2026-11-01 01:30 EDT vs EST in America/New_York)
    dst_edt = datetime(2026, 11, 1, 1, 30, tzinfo=timezone(timedelta(hours=-4)))
    dst_est = datetime(2026, 11, 1, 1, 30, tzinfo=timezone(timedelta(hours=-5)))
    assert dst_edt.timestamp() < dst_est.timestamp()
    r1 = patient_client.post("/api/health/metrics", json={
        "metric": "pulse", "value": 70, "day": "2026-11-01", "measured_at": dst_edt.isoformat()
    })
    r2 = patient_client.post("/api/health/metrics", json={
        "metric": "pulse", "value": 74, "day": "2026-11-01", "measured_at": dst_est.isoformat()
    })
    assert r1.status_code == 201 and r2.status_code == 201


# --- 3. Contracts to verify/implement: Weight sync, Optimistic lock, Conditions, Meds lifecycle, Grocery ---

def test_authoritative_weight_and_profile_version(patient_client):
    today = patient_client.get("/api/health/workspace").json()["today"]
    r = patient_client.put("/api/health/profile", json={
        "birth": "1990-01-01", "sex": "female", "height": 165, "weight": 60
    })
    assert r.status_code == 200
    ws = patient_client.get("/api/health/workspace").json()
    v1 = ws["profile"].get("version")
    assert v1 == 1
    assert ws["indicators"]["bmi"] == 22.0

    # Logging newer weight updates authoritative profile.weight and BMI
    assert patient_client.post("/api/health/metrics", json={
        "metric": "weight", "value": 80, "day": today
    }).status_code == 201
    ws2 = patient_client.get("/api/health/workspace").json()
    assert ws2["profile"]["weight"] == 80
    assert ws2["indicators"]["bmi"] == 29.4

    # Stale profile version rejected with 409
    stale = patient_client.put("/api/health/profile", json={
        "birth": "1990-01-01", "sex": "female", "height": 165, "weight": 61, "version": v1
    })
    assert stale.status_code == 409


def test_structured_medical_conditions(patient_client):
    res = patient_client.post("/api/health/conditions", json={
        "name": "Hypertension", "diagnosed_date": "2024-05-01", "status": "active", "notes": "Managed with diet"
    })
    assert res.status_code == 201, res.text
    cid = res.json()["id"]
    items = patient_client.get("/api/health/conditions").json()
    assert len(items) == 1 and items[0]["name"] == "Hypertension"
    assert patient_client.patch(f"/api/health/conditions/{cid}", json={"status": "remission"}).status_code == 200
    assert patient_client.get("/api/health/conditions").json()[0]["status"] == "remission"


def test_medicine_lifecycle_dosage_quantity_and_history(patient_client):
    today = patient_client.get("/api/health/workspace").json()["today"]
    med = patient_client.post("/api/health/medicines", json={
        "name": "Metformin", "dose": "500 mg", "frequency": "Daily",
        "start": today, "end": today, "times": ["00:00"],
        "quantity": 10, "threshold": 4, "dosage_quantity": 2.0, "dosage_unit": "tablet",
    })
    assert med.status_code == 201, med.text
    mid = med.json()["id"]

    # Take dose -> debits 2.0 (10 -> 8)
    assert patient_client.post(f"/api/health/medicines/{mid}/dose", json={
        "day": today, "time": "00:00", "status": "taken"
    }).status_code == 200
    ws = patient_client.get("/api/health/workspace").json()
    med_row = next(r for r in ws["rows"] if r["id"] == mid)
    assert med_row["quantity"] == 8

    # Reverse to skipped -> restores 2.0 (8 -> 10)
    assert patient_client.post(f"/api/health/medicines/{mid}/dose", json={
        "day": today, "time": "00:00", "status": "skipped"
    }).status_code == 200
    ws2 = patient_client.get("/api/health/workspace").json()
    assert next(r for r in ws2["rows"] if r["id"] == mid)["quantity"] == 10

    # History endpoint returns dose_events
    hist = patient_client.get(f"/api/health/medicines/{mid}/history")
    assert hist.status_code == 200, hist.text
    assert len(hist.json()) == 2

    # Stop medicine preserves history and removes from active doses/reminders
    assert patient_client.patch(f"/api/health/medicines/{mid}", json={"status": "stopped"}).status_code == 200
    assert len(patient_client.get(f"/api/health/medicines/{mid}/history").json()) == 2
    ws3 = patient_client.get("/api/health/workspace").json()
    assert not any(d["medicine"] == mid for d in ws3["doses"])


def test_grocery_list_persistence(patient_client):
    assert patient_client.get("/api/health/grocery-list").json()["items"] == []
    put_res = patient_client.put("/api/health/grocery-list", json={
        "items": [{"name": "Oats (dry)", "amount": "500 g", "checked": True}]
    })
    assert put_res.status_code == 200, put_res.text
    fetched = patient_client.get("/api/health/grocery-list").json()
    assert fetched["items"] == [{"name": "Oats (dry)", "amount": "500 g", "checked": True}]


def test_linked_record_deletion_and_notes_cleanup(patient_client):
    doc_client, doc = make_verified_doctor()
    today = patient_client.get("/api/health/workspace").json()["today"]

    # Create a lab and grant doctor access to labs so doctor can add a clinical note
    lab_res = patient_client.post("/api/health/labs", json={
        "name": "Hemoglobin", "value": 13.5, "unit": "g/dL", "low": 12.0, "high": 15.5, "day": today
    })
    assert lab_res.status_code == 201
    lab_id = lab_res.json()["id"]

    assert patient_client.post("/api/grants", json={
        "doctor": doc["id"], "categories": ["labs"], "days": 1
    }).status_code == 201
    assert doc_client.post(f"/api/doctor/patients/{patient_client.user['id']}/notes", json={
        "category": "labs", "record": lab_id, "body": "Within normal limits"
    }).status_code == 201

    ws = patient_client.get("/api/health/workspace").json()
    assert any(r["kind"] == "note" and r["record"] == lab_id for r in ws["rows"])

    # Deleting the lab also removes the linked clinical note
    assert patient_client.delete(f"/api/health/record/{lab_id}").status_code == 200
    ws_after = patient_client.get("/api/health/workspace").json()
    assert not any(r["id"] == lab_id or r.get("record") == lab_id for r in ws_after["rows"])


def test_preventive_analytics_and_fitness_bounds(patient_client):
    today_str = patient_client.get("/api/health/workspace").json()["today"]
    today_d = date.fromisoformat(today_str)

    # Adult profile (>= 18)
    assert patient_client.put("/api/health/profile", json={
        "birth": "1990-01-01", "sex": "male", "height": 175, "weight": 70
    }).status_code == 200

    # Fitness bounds: sleep > 24 rejected
    assert patient_client.post("/api/health/metrics", json={
        "metric": "sleep", "value": 25, "day": today_str
    }).status_code == 422

    # 3-point >10% upward trend in systolic BP and >= 130 ACC/AHA adult flag
    for offset, val in ((2, 100), (1, 115), (0, 132)):
        d = (today_d - timedelta(days=offset)).isoformat()
        assert patient_client.post("/api/health/metrics", json={
            "metric": "systolic", "value": val, "day": d
        }).status_code == 201

    prev = patient_client.get("/api/health/workspace").json()["preventive"]
    assert prev["averages"]["systolic"] == round((100 + 115 + 132) / 3, 2)
    reasons = [f["reason"] for f in prev["flags"] if f["name"] == "systolic"]
    assert any("130 mmHg" in r for r in reasons)
    assert any("10%" in r for r in reasons)


def test_nutrition_allergies_and_reminders(patient_client):
    today_str = patient_client.get("/api/health/workspace").json()["today"]
    assert patient_client.put("/api/health/profile", json={
        "birth": "1992-05-01", "sex": "female", "height": 165, "weight": 60,
        "allergies": ["dairy", "tree nut"], "diet": "vegetarian", "calories": 1800
    }).status_code == 200

    plan = patient_client.get("/api/health/meal-plan").json()
    names = {item["food"] for item in plan["items"]}
    assert "Plain yogurt" not in names and "Almonds" not in names

    # Reminder categories & snooze/dismiss
    future_rem = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    past_rem = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    assert patient_client.post("/api/health/reminders", json={
        "title": "Past lab", "when": past_rem, "category": "lab"
    }).status_code == 422

    for cat in ("checkup", "lab", "vaccination", "wellness"):
        r = patient_client.post("/api/health/reminders", json={
            "title": f"My {cat}", "when": future_rem, "category": cat
        })
        assert r.status_code == 201
        rid = r.json()["id"]
        assert patient_client.post(f"/api/health/reminders/{rid}", json={"action": "dismiss"}).status_code == 200


def test_sharing_consent_enforcement_blocks_and_restores_grants(patient_client):
    doc_client, doc = make_verified_doctor()
    today = patient_client.get("/api/health/workspace").json()["today"]
    assert patient_client.post("/api/health/labs", json={
        "name": "Hemoglobin", "value": 13.5, "unit": "g/dL", "day": today
    }).status_code == 201

    # Grant access while sharing is enabled
    assert patient_client.post("/api/grants", json={
        "doctor": doc["id"], "categories": ["labs"], "days": 7
    }).status_code == 201
    assert doc_client.get(f"/api/doctor/patients/{patient_client.user['id']}").status_code == 200

    # Disable doctor sharing in privacy preferences -> existing grant hidden & new grants blocked (403)
    assert patient_client.put("/api/health/consent", json={
        "allow_ai_analysis": False, "allow_doctor_sharing": False, "data_retention_days": 365
    }).status_code == 200
    assert doc_client.get(f"/api/doctor/patients/{patient_client.user['id']}").status_code == 404
    assert patient_client.post("/api/grants", json={
        "doctor": doc["id"], "categories": ["labs"], "days": 7
    }).status_code == 403

    # Re-enable doctor sharing -> access restored
    assert patient_client.put("/api/health/consent", json={
        "allow_ai_analysis": False, "allow_doctor_sharing": True, "data_retention_days": 365
    }).status_code == 200
    assert doc_client.get(f"/api/doctor/patients/{patient_client.user['id']}").status_code == 200


def test_natural_language_food_parsing(patient_client):
    res = patient_client.post("/api/health/foods/parse", json={
        "text": "I ate two rotis, one bowl of dal and 100 grams of paneer"
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["requires_confirmation"] is True
    foods = {item["food"]: item["grams"] for item in body["items"]}
    assert foods["Roti (whole wheat)"] == 80.0
    assert foods["Cooked dal (lentils)"] == 150.0
    assert foods["Paneer"] == 100.0


def test_fitness_uses_whole_steps_and_keeps_profile_weight_in_sync_after_delete(patient_client):
    from datetime import date, timedelta

    workspace = lambda: patient_client.get("/api/health/workspace").json()
    today = workspace()["today"]
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    log = lambda metric, value, day: patient_client.post("/api/health/metrics", json={"metric": metric, "value": value, "day": day})
    assert log("steps", 1.5, today).status_code == 422
    assert log("steps", 100, today).status_code == 201
    assert patient_client.put("/api/health/profile", json={"goals": {"sleep": 25}}).status_code == 422
    assert patient_client.put("/api/health/profile", json={"birth": "1990-01-01", "sex": "female", "height": 165, "goals": {"steps": 8000, "sleep": 8}}).status_code == 200
    older = log("weight", 60, yesterday)
    newer = log("weight", 80, today)
    assert older.status_code == newer.status_code == 201
    assert workspace()["profile"]["weight"] == 80
    assert patient_client.delete("/api/health/record/" + newer.json()["id"]).status_code == 200
    assert workspace()["profile"]["weight"] == 60
    assert workspace()["indicators"]["bmi"] == 22.0
    assert patient_client.delete("/api/health/record/" + older.json()["id"]).status_code == 200
    assert workspace()["profile"]["weight"] is None
    assert workspace()["indicators"]["bmi"] is None
