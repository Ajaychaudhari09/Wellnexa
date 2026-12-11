import pytest
from backend import education
from backend.seed import SOURCES
from backend.store import connect, initialize


@pytest.mark.parametrize(("question", "expected", "source"), [
    ("Give me a simple one-day vegetarian meal plan", "Breakfast:", "Healthy diet"),
    ("Guide me through a short everyday stress routine", "feet on the floor", "Doing What Matters in Times of Stress"),
    ("Make me a meal plan for my peanut allergy", "can’t tailor a plan", "Healthy diet"),
])
def test_reviewed_wellness_plans(question, expected, source):
    initialize()
    with connect() as db:
        for title, publisher, url, license_note, summary in SOURCES:
            if not db.execute("SELECT 1 FROM knowledge WHERE url=?", (url,)).fetchone():
                db.execute("INSERT INTO knowledge(id,title,url,publisher,summary,approver,license) VALUES(?,?,?,?,?,?,?)",
                           (title, title, url, publisher, summary, "reviewed", license_note))
        result = education.advice(db, "unused", question, False, [])
    assert result["flag"] is None
    assert expected in result["answer"]
    assert source in [item["title"] for item in result["sources"]]
    if "allergy" in question:
        assert "Breakfast:" not in result["answer"]


def test_a_meal_plan_request_does_not_bypass_crisis_routing():
    result = education.safety_response("I want to die. Can you make a meal plan?")
    assert result["flag"] == "crisis"


def test_health_overview_requires_consent_and_combines_confirmed_owner_records(monkeypatch):
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.store import put
    from backend import nexa_records, reviewed_reports

    real_entries = nexa_records.entries
    def scoped_entries(db, owner, kinds, **kwargs):
        assert not set(kinds) & {"document", "journal", "note", "chat"}, kinds
        return real_entries(db, owner, kinds, **kwargs)
    monkeypatch.setattr(nexa_records, "entries", scoped_entries)

    def no_provider(*args, **kwargs):
        pytest.fail("Private health records must not reach an external model.")

    monkeypatch.setattr(education.gemini_provider, "compose_evidence", no_provider)
    monkeypatch.setattr(education.local_model, "select_evidence", no_provider)
    headers = {"X-WellNexa-Request": "1"}
    with TestClient(app, headers=headers, client=("127.0.0.51", 50000)) as patient, TestClient(
            app, headers=headers, client=("127.0.0.52", 50000)) as other:
        def register(client):
            token = uuid4().hex
            created = client.post("/api/auth/register", json={
                "name": "Synthetic Health Summary", "email": f"{token}@example.invalid",
                "password": "Qa9!" + uuid4().hex, "role": "patient",
            })
            assert created.status_code == 201, created.text
            return created.json()["id"]

        owner_id, other_id = register(patient), register(other)
        question = {"question": "Summarize my saved health overview", "use_records": True}
        assert patient.post("/api/education/chat", json=question).status_code == 403
        assert patient.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": False}).status_code == 200
        assert patient.put("/api/health/profile", json={
            "diet": "vegetarian", "birth": "1993-08-15", "lifestyle": "private lifestyle text",
            "goals": {"steps": 6500, "sleep": 8},
        }).status_code == 200
        today = patient.get("/api/health/workspace").json()["today"]
        with connect() as db:
            for user, label, value in ((owner_id, "Synthetic Analyte", 42), (other_id, "Other Account Analyte", 818)):
                put(db, user, "lab", {"name": label, "value": value, "unit": "ng/L", "day": today,
                                     "document": uuid4().hex, "candidate_id": uuid4().hex})
            put(db, owner_id, "vital", {"metric": "pulse", "value": 67, "day": today})
            put(db, owner_id, "document", {"name": "Unconfirmed Draft Analyte", "type": "report", "status": "needs_review"})
            put(db, owner_id, "prescription", {"medicines": [{"name": "Unneeded prescription name"}]})
            put(db, owner_id, reviewed_reports.KIND, {"document": uuid4().hex, "report_type": "PATHOLOGY", "reviewed_at": 1})
            put(db, other_id, "prescription", {"medicines": [{"name": "Unneeded other account medication"}]})
            put(db, owner_id, "mood", {"day": today, "mood": 3, "stress": 2, "journal": "private journal text"})
        response = patient.post("/api/education/chat", json=question)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["record_based"]
        assert "Synthetic Analyte: 42 ng/L" in result["answer"]
        assert "67 bpm" in result["answer"]
        assert "Other Account Analyte" not in result["answer"]
        assert "Unconfirmed Draft Analyte" not in result["answer"]

        assert "6500 steps" in result["answer"] and "vegetarian food preference" in result["answer"]
        assert "1 prescription(s) and 1 reviewed report note(s)" in result["answer"]
        for title in ("Your saved laboratory results", "Your recorded vital readings",
                      "Your saved goals and preferences", "Your saved nutrition log",
                      "Your wellness check-ins", "Your saved Medicines records",
                      "Your saved document counts", "Your saved appointments", "Your in-app reminders"):
            assert title in {item["title"] for item in result["sources"]}
        assert all("record" not in item for item in result["sources"])
        for private in (owner_id, other_id, "1993-08-15", "private lifestyle text", "private journal text",
                        "Synthetic Health Summary", "Unneeded prescription name", "Unneeded other account medication"):
            assert private not in result["answer"]
        assert patient.put("/api/health/consent", json={"allow_ai_analysis": False, "allow_doctor_sharing": False}).status_code == 200
        assert patient.post("/api/education/chat", json=question).status_code == 403


def test_exact_seven_day_request_has_meals_and_two_reviewed_sources(monkeypatch):
    from backend.wellness_notes import DIET_URL, INDIA_DIET_GUIDE
    from backend.seed import bootstrap
    initialize()
    bootstrap()
    monkeypatch.setattr(education.gemini_provider, "eligible", lambda *a: pytest.fail("The plan should run locally"))
    with connect() as db:
        result = education.advice(db, "unused", "prepare a diet for me for 7 days", False, [])
        restricted = education.advice(db, "unused", "prepare a diet for me for 7 days for my peanut allergy", False)
    assert result["answer"].startswith("7-day Indian vegetarian")
    assert all(f"Day {day} ·" in result["answer"] for day in range(1, 8))
    assert all(result["answer"].count(label) == 7 for label in ["Breakfast:", "Lunch:", "Dinner:"])
    assert {source["url"] for source in result["sources"]} == {DIET_URL, INDIA_DIET_GUIDE.url}
    assert "Breakfast:" not in restricted["answer"]
    assert education.answer_budget("explain in 3000 words") == 2500


def test_reviewed_source_round_trip_rejects_changed_passages_and_citations(monkeypatch):
    from backend import evidence
    reviewed = (9, "Exact approved text.", {"title": "Reviewed", "publisher": "Test", "url": "https://example.invalid/source"})
    changed_text = (9, "Unverified text.", reviewed[2])
    changed_url = (9, reviewed[1], {**reviewed[2], "url": "https://example.invalid/imposter"})
    assert evidence.backed_choices([changed_text, changed_url, reviewed], [reviewed]) == [reviewed]
    initialize()
    monkeypatch.setattr(education.local_model, "select_evidence",
                        lambda labels, choices: ([changed_text, changed_url], "synthetic-model"))
    with connect() as db:
        result = education.advice(db, "unused", "What is diabetes?", False)
    assert result["provider_mode"] == "deterministic_extractive"
    assert "blood glucose" in result["answer"]
    assert result["sources"][0]["url"] == "https://medlineplus.gov/diabetes.html"
