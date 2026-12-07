from datetime import date, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import education, nexa_records
from backend.main import app
from backend.store import connect, put


def register(client):
    identity = uuid4().hex
    res = client.post("/api/auth/register", json={
        "name": "Synthetic Nexa user", "email": f"nexa-{identity}@example.invalid",
        "password": "Synthetic-Nexa-Passphrase!39", "role": "patient",
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_saved_context_updates_from_persisted_food_and_remains_owner_local(monkeypatch):
    monkeypatch.setattr(education.gemini_provider, "compose_evidence", lambda *a, **k: (_ for _ in ()).throw(AssertionError("private query reached Gemini")))
    monkeypatch.setattr(education.local_model, "select_evidence", lambda *a, **k: (_ for _ in ()).throw(AssertionError("private query reached local model")))
    with TestClient(app, headers={"X-WellNexa-Request": "1"}) as a, TestClient(app, headers={"X-WellNexa-Request": "1"}) as b:
        owner, other = register(a), register(b)
        def ask(question):
            return a.post("/api/education/chat", json={
                "question": question, "use_records": True, "gemini_consent": education.GEMINI_CONSENT,
            })

        assert ask("My saved nutrition today").status_code == 403
        assert a.put("/api/health/consent", json={"allow_ai_analysis": True,"allow_doctor_sharing": False}).status_code == 200
        assert a.put("/api/health/profile", json={"height": 168, "weight": 61, "diet": "vegetarian", "calories": 1900}).status_code == 200
        profile = ask("What are my profile and calorie target?").json()
        assert profile["record_based"] and "1900 kcal/day" in profile["answer"]
        d = a.get("/api/health/workspace").json()["today"]
        previous = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        assert a.post("/api/health/foods", json={"food": "Banana", "grams": 100, "meal": "Breakfast", "day": previous}).status_code == 201
        assert "Banana" in ask("What did I eat yesterday?").json()["answer"]
        assert "89 kcal" in ask("How many calories did I log yesterday?").json()["answer"]
        assert "No food entries" in ask("My calories today").json()["answer"]

        # Mimic amounts already written by a successful barcode flow. Sodium is stored in grams.
        with connect() as db:
            put(db, owner, "food", {"day": d, "nutrients": {"kcal": 200, "protein": 2, "carbs": 20, "fat": 1, "sodium": .01725, "sugars": 4}})
            put(db, owner, "food", {"day": d, "nutrients": {"kcal": 100, "protein": 1, "carbs": 10, "fat": 0}})
            put(db, other, "food", {"day": d, "nutrients": {"kcal": 9876, "sodium": 99}})
        latest = ask("How much sodium and sugar are in my nutrition log today?").json()["answer"]
        assert "17.25 mg" in latest and "4 g" in latest and "partial" in latest and "99000" not in latest
        assert "300 kcal" in ask("My calories today").json()["answer"]
        assert "own signed-in" in ask("Show my wife's calories").json()["answer"]
        assert a.put("/api/health/consent", json={"allow_ai_analysis": False,"allow_doctor_sharing": False}).status_code == 200
        assert ask("My calories today").status_code == 403


def test_appointment_and_reminder_context_share_saved_schedule(monkeypatch):
    stamp = 1796666400
    monkeypatch.setattr(nexa_records, "now", lambda: stamp)
    monkeypatch.setattr(nexa_records, "get_profile", lambda _db, owner: {"timezone": "Asia/Kolkata"} if owner == "own" else {})
    monkeypatch.setattr(nexa_records, "appointments", lambda _db, user: [
        {"id": "cancelled", "when": stamp + 1000, "status": "cancelled"},
        {"id": "future", "when": stamp + 7200, "status": "scheduled", "doctor_name": None, "external": "Fixture Clinic"}
    ] if user == {"id": "own", "role": "patient"} else [])
    monkeypatch.setattr(nexa_records, "entries", lambda _db, owner, kinds: [])
    answer = education.advice(None, "own", "Show my next appointment and reminders", True)
    assert answer["record_based"]
    assert "status: scheduled" in answer["answer"]
    assert "1 upcoming" in answer["answer"] and "Asia/Kolkata" in answer["answer"]
    assert "cancelled" not in answer["answer"]
