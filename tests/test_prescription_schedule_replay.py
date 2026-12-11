from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from backend.main import app


def test_prescription_needs_schedule_and_replaying_it_does_not_duplicate_reminders():
    # Isolate this test's signup bucket from other TestClient registrations.
    with TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.31", 50000)) as client:
        r = client.post("/api/auth/register", json={
            "name": "Synthetic schedule QA", "role": "patient",
            "email": f"replay-{uuid4().hex}@example.test", "password": "SyntheticSchedule-A5!Only",
        })
        assert r.status_code == 201, r.text
        drug = {"name": "TrainingDrops", "dose": "1 drop",
                "frequency": "twice daily at 08:00 and 20:00", "duration": "4 days"}
        prescription = client.post("/api/health/prescriptions", json={"medicines": [drug]})
        assert prescription.status_code == 201, prescription.text
        before = client.get("/api/health/workspace").json()
        assert not any(row["category"] == "medicine" for row in before["reminders"])
        today = date.fromisoformat(before["today"])
        draft = {
            **{k: drug[k] for k in ("name", "dose", "frequency")},
            "prescription": prescription.json()["id"], "start": today.isoformat(),
            "end": (today + timedelta(days=3)).isoformat(), "times": ["08:00", "20:00"],
            "quantity": None, "dosage_quantity": None, "dosage_unit": None,
        }
        saved = client.post("/api/health/medicines", json=draft)
        assert saved.status_code == 201, saved.text
        med_id = saved.json()["id"]
        stocked = client.patch(f"/api/health/medicines/{med_id}/stock",
                               json={"quantity": 10, "dosage_quantity": 1, "dosage_unit": "drop"})
        assert stocked.status_code == 200, stocked.text
        repeated = client.post("/api/health/medicines", json={**draft, "times": list(reversed(draft["times"]))})
        assert repeated.status_code == 201 and repeated.json()["id"] == med_id
        snapshot = client.get("/api/health/workspace").json()
        schedules = [row for row in snapshot["rows"] if row["kind"] == "medicine"]
        assert len(schedules) == 1 and schedules[0]["quantity"] == 10
        tomorrow = today + timedelta(days=1)
        local = [datetime.fromtimestamp(item["when"], ZoneInfo("Asia/Kolkata")) for item in snapshot["reminders"]
                 if item["category"] == "medicine"]
        assert [time.strftime("%H:%M") for time in local if time.date() == tomorrow] == ["08:00", "20:00"]
        changed = client.post("/api/health/medicines", json={**draft, "times": ["09:00"]})
        assert changed.status_code == 201 and changed.json()["id"] != med_id
