"""Synthetic capstone checks for the opt-in PostgreSQL rehearsal."""
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import shutil

import pyotp
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend import auth, files, store

HEADERS = {"X-WellNexa-Request": "1"}
PASSWORD = "SyntheticRehearsalOnly$1783"


def result(response, expected=200):
    assert response.status_code == expected, (
        f"{response.request.method} {response.request.url.path}: "
        f"expected {expected}, got {response.status_code}: {response.text}"
    )
    return response.json()


def create_account(client, label, role="patient"):
    return result(client.post("/api/auth/register", json={
        "name": f"Synthetic {label}",
        "email": f"rehearsal-{label.lower()}@example.invalid",
        "password": PASSWORD,
        "role": role,
        "registration": "GMC-SYNTHETIC-0001" if role == "doctor" else None,
    }), 201)


def review_local_doctor(admin, doctor):
    # Local-only administrator fixture. Do not imply it is a production review path.
    admin_email = "local-rehearsal-admin@example.invalid"
    secret = pyotp.random_base32()
    with store.connect() as db:
        admin_id = auth.create_user(db, name="Synthetic Local Admin", email=admin_email,
                                    password=PASSWORD, role="admin", verified=True)
        db.execute("UPDATE users SET totp=? WHERE id=?", (store.seal(secret, f"totp:{admin_id}"), admin_id))
    result(admin.post("/api/auth/login", json={
        "email": admin_email, "password": PASSWORD, "code": pyotp.TOTP(secret).now(),
    }))
    result(admin.post(f"/api/admin/users/{doctor['id']}/approve"))


def lab_scan(patient, today):
    assert shutil.which("tesseract"), "Install Tesseract with English OCR data for this rehearsal."
    bitmap = Image.new("RGB", (1050, 250), "white")
    ImageDraw.Draw(bitmap).text((50, 80), "Hemoglobin 13.2 g/dL", fill="black",
                                font=ImageFont.load_default(size=48))
    image = BytesIO()
    bitmap.save(image, "PNG")
    raw = image.getvalue()
    doc_id = result(patient.post("/api/health/documents", data={"category": "report"},
                           files={"file": ("synthetic.png", raw, "image/png")}), 202)["id"]
    assert files.run_one(), "OCR worker did not consume the queued synthetic report."
    doc_path = f"/api/health/documents/{doc_id}"
    candidates = result(patient.get(doc_path))["candidates"]
    item = next(c for c in candidates if c["name"] == "Hemoglobin")
    assert item["value"] == 13.2 and item["unit"] == "g/dL"
    assert not any(row["kind"] == "lab" for row in result(patient.get("/api/health/workspace"))["rows"])
    confirmation = {"idempotency_key": "pg-synthetic-confirm-1", "items": [{
        "candidate_id": item["candidate_id"],
        "lab": {"name": item["name"], "value": 13.1, "unit": item["unit"], "day": today},
    }]}
    confirmed = result(patient.post(f"{doc_path}/confirm", json=confirmation))["items"][0]
    lab = confirmed["linked_record_id"]
    assert confirmed["user_corrected"] and confirmed["outcome"] == "confirmed"
    assert result(patient.post(f"{doc_path}/confirm", json=confirmation))["items"][0] == {
        **confirmed, "outcome": "duplicate",
    }
    time_line = result(patient.get("/api/health/workspace"))["rows"]
    labs = [r for r in time_line if r["kind"] == "lab"]
    assert [(r["id"], r["value"]) for r in labs] == [(lab, 13.1)]
    assert patient.get(f"{doc_path}/download").content == raw
    return doc_id, lab


def proposal_flows(app, verify=None, packaged_food=False):
    with (
        TestClient(app, headers=HEADERS) as patient,
        TestClient(app, headers=HEADERS) as doctor,
        TestClient(app, headers=HEADERS) as admin,
    ):
        patient_account = create_account(patient, "Patient")
        if verify:
            verify(patient, patient_account)
        profile = result(patient.put("/api/health/profile", json={
            "timezone": "UTC", "birth": "1990-01-01", "sex": "female", "height": 165,
            "weight": 60, "calories": 1800, "goals": {"steps": 5000}
        }))
        ws = result(patient.get("/api/health/workspace"))
        assert ws["profile"]["id"] == profile["id"] and ws["indicators"]["bmi"] == 22.0
        today = ws["today"]
        assert result(patient.get("/api/auth/me"))["id"] == patient_account["id"]
        print("Proposal: profile persisted with computed BMI and timeline reloaded")

        doc_id, lab = lab_scan(patient, today)
        print("Proposal: real Tesseract OCR → edit → confirm → repeat safely → timeline")

        doc_account = create_account(doctor, "Doctor", "doctor")
        result(doctor.get("/api/appointments"), 403)
        if verify:
            verify(doctor, doc_account)
        result(doctor.get("/api/appointments"), 403)
        secret = result(doctor.post("/api/auth/totp/setup"))["secret"]
        result(doctor.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()}))
        review_local_doctor(admin, doc_account)
        assert any(d["id"] == doc_account["id"] for d in result(patient.get("/api/doctors")))
        slot = (datetime.now(timezone.utc) + timedelta(days=2)).replace(second=0, microsecond=0)
        result(doctor.post("/api/doctor/availability", json={"when": slot.isoformat()}))
        visit = result(patient.post("/api/appointments", json={"doctor": doc_account["id"], "when": slot.isoformat()}), 201)
        result(doctor.patch(f"/api/appointments/{visit['id']}", json={"status": "approved"}))
        assert result(patient.get("/api/appointments"))[0]["status"] == "approved"
        prescription = {"medicines": [{"name": "Synthetic Item", "dose": "Synthetic only",
                                         "frequency": "Daily", "duration": "2 days"}]}
        rx = result(doctor.post(f"/api/appointments/{visit['id']}/prescriptions", json=prescription), 201)
        assert any(r["id"] == rx["id"] for r in result(patient.get("/api/health/workspace"))["rows"])

        record_path = f"/api/doctor/patients/{patient_account['id']}"
        result(doctor.get(record_path), 404)
        result(patient.post("/api/grants", json={"doctor": doc_account["id"],
                                                  "categories": ["labs"], "days": 1}), 201)
        shared = result(doctor.get(record_path))
        assert {k for k in shared if k != "notes"} == {"labs"} and shared["labs"][0]["id"] == lab
        grant = result(patient.get("/api/grants"))[0]["id"]
        result(patient.delete(f"/api/grants/{grant}"))
        result(doctor.get(record_path), 404)
        counts = result(admin.get("/api/admin/account-activity"))
        assert counts["current_accounts"] >= 3 and counts["registrations"] >= 2
        print("Proposal: local doctor approval/MFA, booking, prescribing, consent and revoke, admin counts")

        yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
        meds = result(patient.post("/api/health/medicines", json={
            "name": "Synthetic Item", "dose": "Synthetic only", "frequency": "Daily",
            "start": yesterday, "end": today, "times": ["00:00"], "quantity": 2,
            "threshold": 1, "prescription": rx["id"],
        }), 201)
        med = meds["id"]
        dose = {"day": today, "time": "00:00", "status": "taken"}
        for _ in range(2):
            result(patient.post(f"/api/health/medicines/{med}/dose", json=dose))
        ws = result(patient.get("/api/health/workspace"))
        assert next(r for r in ws["rows"] if r["id"] == med)["quantity"] == 1
        reminder = next(r for r in ws["reminders"] if r["category"] == "refill" and r["due"])
        result(patient.post(f"/api/health/reminders/{reminder['id']}", json={"action": "snooze"}))
        result(patient.post(f"/api/health/reminders/{reminder['id']}", json={"action": "dismiss"}))
        assert not any(r["id"] == reminder["id"] for r in result(patient.get("/api/health/workspace"))["reminders"])
        print("Proposal: linked prescription, dose retry only decrements stock once, refill snooze/dismiss")

        food = {"food": "Banana", "grams": 100, "meal": "Breakfast", "day": today}
        result(patient.post("/api/health/foods/batch", json={"items": [food]}), 201)
        assert result(patient.get("/api/health/workspace"))["nutrition"]["kcal"] == 89
        if packaged_food:
            barcode = result(patient.post("/api/health/foods/barcode", json={"barcode": "3017620422003"}))
            assert result(patient.get("/api/health/workspace"))["nutrition"]["kcal"] == 89
            assert barcode["nutrients"]["sugars"] is None
            result(patient.post("/api/health/foods/barcode/log", json={"preview_token": barcode["preview_token"],
                   "day": today, "meal": "Lunch", "unit": "g", "amount": 40}), 201)
            dashboard = result(patient.get("/api/health/workspace"))
            assert dashboard["nutrition"]["kcal"] == 169
            assert any(r.get("barcode") == barcode["barcode"] for r in dashboard["rows"])
        assert abs(result(patient.get("/api/health/meal-plan"))["total"] - 1800) < 180
        result(patient.post("/api/health/metrics", json={"value": 5300, "metric": "steps", "day": today}), 201)
        device = "pg-synthetic-fitness-01"
        result(patient.post("/api/health/devices", json={"device_id": device, "device_name": "Synthetic browser"}), 201)
        fitness = {"records": [{"idempotency_key": "pg-sync-positive-1", "device_id": device,
                                "metric": "active_minutes", "unit": "min", "day": today, "value": 25}]}
        assert result(patient.post("/api/health/sync/fitness", json=fitness))["accepted"] == 1
        assert result(patient.post("/api/health/sync/fitness", json=fitness))["deduplicated"] == 1
        result(patient.delete(f"/api/health/devices/{device}"))
        result(patient.post("/api/health/sync/fitness", json=fitness), 403)
        result(patient.post("/api/health/mood", json={"day": today, "mood": 4, "stress": 2}), 201)
        journal = result(patient.post("/api/health/journal", json={"day": today, "body": "Synthetic reflection"}), 201)
        assert result(patient.get("/api/health/journal"))[0]["id"] == journal["id"]
        result(doctor.get("/api/health/journal"), 403)
        assert result(patient.get("/api/health/wellness/summary"))["days_logged"] == 1
        print("Proposal: nutrition logging/meal plan, fitness sync deduplication/disconnect, mood and private journal")

        assert result(patient.post("/api/education/chat", json={"question": "What supports healthy sleep?"}))["sources"]
        unrelated = result(patient.post("/api/education/chat", json={"question": "Write a Python function."}))
        assert not unrelated["sources"] and unrelated["provider_mode"] == "unavailable_fallback", unrelated
        query = {"question": "Show my steps", "use_records": True}
        result(patient.post("/api/education/chat", json=query), 403)
        result(patient.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": True}))
        assert result(patient.post("/api/education/chat", json=query))["sources"][0]["record"]
        result(patient.delete(f"/api/health/record/{doc_id}"))
        result(patient.get(f"/api/education/lab/{lab}"), 404)
        assert patient.get(f"/api/health/documents/{doc_id}/download").status_code == 404
        print("Proposal: cited education, topic refusal, record opt-in, report cascades to confirmed lab on deletion")
