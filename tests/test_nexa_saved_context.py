from datetime import date, timedelta
from io import BytesIO
import shutil
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend import education, files, nexa_records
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


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is required for OCR integration")
def test_confirmed_ocr_is_the_private_nexa_source_for_reports(monkeypatch):
    def outside(*_args, **_kwargs):
        raise AssertionError("Private report query reached a model")

    monkeypatch.setattr(education.gemini_provider, "compose_evidence", outside)
    monkeypatch.setattr(education.local_model, "select_evidence", outside)
    with TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.25", 50000)) as patient, TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.26", 50000)) as another:
        owner, other = register(patient), register(another)

        def ask(question, *, use_records=True, expected=200):
            reply = patient.post("/api/education/chat", json={"question": question, "use_records": use_records,
                                                             "gemini_consent": education.GEMINI_CONSENT})
            assert reply.status_code == expected, reply.text
            return reply.json()

        assert patient.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": False}).status_code == 200
        today = date.fromisoformat(patient.get("/api/health/workspace").json()["today"])

        image = Image.new("RGB", (1250, 330), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=44)
        draw.text((60, 40), "COMPLETE BLOOD COUNT", font=font, fill="black")
        draw.text((60, 120), "Hemoglobin 13.2 g/dL", font=font, fill="black")
        draw.text((60, 200), "Platelet Count 210000 cells/uL", font=font, fill="black")
        bitmap = BytesIO()
        image.save(bitmap, "PNG")
        scan = patient.post("/api/health/documents", data={"category": "report"},
                            files={"file": ("synthetic-nexa-report.png", bitmap.getvalue(), "image/png")})
        assert scan.status_code == 202, scan.text
        doc_id = scan.json()["id"]
        doc_path = f"/api/health/documents/{doc_id}"
        assert files.run_one()
        draft = patient.get(doc_path).json()
        hb = next(row for row in draft["candidates"] if row["name"] == "Hemoglobin")
        assert hb["value"] == 13.2
        no_draft = ask("Summarize my latest confirmed OCR report.")
        assert "No confirmed OCR" in no_draft["answer"] and "13.2" not in no_draft["answer"]
        assert "13.2" not in ask("Show my latest confirmed OCR report", use_records=False)["answer"]
        saved = patient.post(doc_path + "/confirm", json={"idempotency_key": "qa-nexa-confirm-ocr-01", "items": [{
            "candidate_id": hb["candidate_id"],
            "lab": {"name": "Hemoglobin", "unit": "g/dL", "value": 13.1, "day": today.isoformat()},
        }]})
        assert saved.status_code == 200, saved.text
        lab_id = saved.json()["items"][0]["linked_record_id"]
        with connect() as db:
            earlier_day = (today - timedelta(days=2)).isoformat()
            other_units_day = (today - timedelta(days=1)).isoformat()
            comparable = put(db, owner, "lab", {"name": "Haemoglobin", "unit": "g/dL", "value": 12.6, "day": earlier_day})
            put(db, owner, "lab", {"name": "Hemoglobin", "unit": "g/L", "value": 123, "day": other_units_day})
            put(db, other, "lab", {"name": "Hemoglobin", "unit": "g/dL", "value": 998, "day": today.isoformat(),
                                   "candidate_id": "other_ocr", "document": "other_document"})
            put(db, owner, "document", {"report_type": "XRAY", "review_note": "PRIVATE_NARRATIVE_DO_NOT_ECHO",
                                        "pages": [{"text": "RAW_DRAFT_DO_NOT_ECHO"}]})

        report = ask("Summarize my latest confirmed OCR report.")
        assert report["record_based"] and report["sources"][0]["record"] == doc_id
        assert "13.1 g/dL" in report["answer"] and "13.2" not in report["answer"] and "998" not in report["answer"]
        assert "210000" not in report["answer"]  # an unconfirmed candidate never enters chat
        trend = ask("How did my Hb change?")
        assert "13.1 g/dL" in trend["answer"] and "12.6 g/dL" in trend["answer"] and "higher" in trend["answer"]
        assert "123 g/L" not in trend["answer"]
        assert [s["record"] for s in trend["sources"]] == [lab_id, comparable]
        by_date = ask(f"What was my hemoglobin on {other_units_day}?")
        assert "123 g/L" in by_date["answer"] and "13.1 g/dL" not in by_date["answer"]
        denied = ask("What does my MRI report say?")
        assert "Health records" in denied["answer"]
        assert "PRIVATE_NARRATIVE_DO_NOT_ECHO" not in denied["answer"] and "RAW_DRAFT_DO_NOT_ECHO" not in denied["answer"]
        clinical = ask("Is my hemoglobin low?")
        assert "can’t interpret" in clinical["answer"] and "13.1" not in clinical["answer"]
        assert "own signed-in" in ask("Show my father's OCR report")["answer"]
        assert patient.put("/api/health/consent", json={"allow_ai_analysis": False, "allow_doctor_sharing": False}).status_code == 200
        ask("Show my confirmed OCR report", expected=403)


def test_lab_history_does_not_compare_nonmatching_units_or_pick_same_date_arbitrarily(monkeypatch):
    today = date(2026, 12, 7)
    old = {"id": "old", "name": "Creatinine", "value": 95, "unit": "umol/L", "day": "2026-12-05"}
    newest = {"id": "new", "name": "Creatinine", "value": 1.08, "unit": "mg/dL", "day": "2026-12-07"}
    labs = [newest, old]
    monkeypatch.setattr(nexa_records, "entries", lambda *_args: labs)
    only = nexa_records._lab_summary(None, "synthetic", "show my creatinine", today)
    assert len(only) == 1 and "different units" in only[0][1] and "95" not in only[0][1]
    labs.append({**newest, "id": "newer", "value": 1.10})
    same = nexa_records._lab_summary(None, "synthetic", "show my creatinine", today)
    assert len(same) == 1 and "cannot tell which reading came last" in same[0][1]


def test_nexa_summarizes_saved_fitness_mood_medicines_and_vitals_without_identity_or_journal(monkeypatch):
    def external(*_args, **_kwargs):
        raise AssertionError("private module context reached a model")

    monkeypatch.setattr(education.gemini_provider, "compose_evidence", external)
    monkeypatch.setattr(education.local_model, "select_evidence", external)
    with TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.58", 50000)) as patient, TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.59", 50000)) as other:
        owner, stranger = register(patient), register(other)

        def ask(question, expected=200):
            reply = patient.post("/api/education/chat", json={
                "question": question, "use_records": True, "gemini_consent": education.GEMINI_CONSENT,
            })
            assert reply.status_code == expected, reply.text
            if expected != 200:
                return ""
            result = reply.json()
            assert result["record_based"]
            assert all(secret not in result["answer"] for secret in (
                owner, stranger, "OTHER_USER_SECRET", "PRIVATE_JOURNAL_SENTINEL", "Synthetic Nexa user",
            ))
            return result["answer"]

        assert patient.put("/api/health/profile", json={"height": 169, "weight": 59, "timezone": "UTC"}).status_code == 200
        d = date.fromisoformat(patient.get("/api/health/workspace").json()["today"])
        yesterday = (d - timedelta(days=1)).isoformat()
        today = d.isoformat()
        ask("What were my steps over the past 7 days?", 403)
        assert patient.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": False}).status_code == 200

        def metric(name, value):
            response = patient.post("/api/health/metrics", json={"metric":name,"value":value,"day":today})
            assert response.status_code == 201, response.text
        for name, value in (("steps",2200),("water",.75),("sleep",6.5),("exercise",22),("systolic",117),("diastolic",76)):
            metric(name,value)
        with connect() as db:
            put(db, owner, "fitness", {"metric":"steps","value":6300,"day":today,"source":"health_connect","synced_at":100})
            put(db, owner, "fitness", {"metric":"steps","value":3700,"day":yesterday})
            put(db, stranger, "fitness", {"metric":"steps","value":99999,"day":today})
            put(db, stranger, "medicine", {"name":"OTHER_USER_SECRET"})
        for day, mood, stress in ((today,2,1),(today,4,3),(yesterday,5,4)):
            assert patient.post("/api/health/mood", json={"day":day,"mood":mood,"stress":stress}).status_code == 201
        assert patient.post("/api/health/journal", json={"day":today,"body":"PRIVATE_JOURNAL_SENTINEL"}).status_code == 201
        response = patient.post("/api/health/medicines", json={
            "name":"Synthetic tablet", "dose":"Recorded label only", "frequency":"Daily", "start":yesterday,
            "end":today,"times":["00:00","00:01"],"quantity":2,"threshold":1,
        })
        assert response.status_code == 201, response.text
        medicine_id = response.json()["id"]
        assert patient.post(f"/api/health/medicines/{medicine_id}/dose", json={
            "time":"00:00","day":yesterday,"status":"taken"}).status_code == 200
        assert patient.post(f"/api/health/medicines/{medicine_id}/dose", json={
            "time":"00:01","day":yesterday,"status":"skipped"}).status_code == 200
        fitness = ask("What were my steps over the past 7 days?")
        assert "5000 steps average on 2 logged day(s)" in fitness and "8500" not in fitness and "99999" not in fitness
        assert all(expected in ask("Show my fitness today") for expected in ("6300 steps", "0.75 L", "6.5 hr", "22 min", "59 kg"))
        assert "Steps: not logged" in ask("Show my steps on 2000-01-01")
        assert "Profile weight: 59.0 kg" in ask("Show my profile weight")
        wellness = ask("Show my mood and stress over the past 7 days")
        assert "2 logged day(s)" in wellness and "Average mood: 4/5; average stress: 3/5" in wellness
        assert "journal text stays" in ask("Show my private journal")
        medication = ask("Show my medicine doses yesterday")
        assert "Synthetic tablet at 00:00: taken" in medication and "Synthetic tablet at 00:01: skipped" in medication
        taken = ask("What medicine did I take yesterday?")
        assert "Synthetic tablet at 00:00: taken" in taken and "skipped" not in taken
        unsafe = patient.post("/api/education/chat", json={
            "question": "What medicine did I take yesterday and should I take more?",
            "use_records": True,
        }).json()
        assert unsafe["provider_mode"] == "safety_refusal" and "Synthetic tablet" not in unsafe["answer"]
        assert "1 of 2 scheduled doses" in ask("Show my medicine adherence yesterday")
        assert "1 unit remaining" in ask("Show my medicine refill stock")
        vitals = ask("Show my latest blood pressure")
        assert "Systolic: 117 mmHg" in vitals and "Diastolic: 76 mmHg" in vitals
        assert "not an interpretation or diagnosis" in vitals
        assert patient.put("/api/health/consent", json={"allow_ai_analysis": False, "allow_doctor_sharing": False}).status_code == 200
        ask("Show my mood", 403)


def test_reviewed_note_is_discoverable_and_private_in_generic_nexa_report_query(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Private account request reached a model")

    monkeypatch.setattr(education.gemini_provider, "compose_evidence", forbidden)
    monkeypatch.setattr(education.local_model, "select_evidence", forbidden)
    headers = {"X-WellNexa-Request": "1"}
    with TestClient(app, headers=headers) as a, TestClient(app, headers=headers) as b:
        owner, stranger = register(a), register(b)
        for client in (a, b):
            assert client.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": False}).status_code == 200
        with connect() as db:
            doc = put(db, owner, "document", {"type": "report", "status": "needs_review",
                             "report_review_mode": "lab", "report_type": "MIXED_REPORT"})
        path = "/api/health/documents/" + doc
        response = a.patch(path + "/review-note", json={"note": "SYNTHETIC_PRIVATE_NOTE"})
        assert response.status_code == 200 and response.json()["document_status"] == "needs_review"
        assert a.get(path).json()["review_note"] == "SYNTHETIC_PRIVATE_NOTE"
        assert b.get(path).status_code == 404
        query = {"question": "Summarize my latest uploaded report", "use_records": True, "gemini_consent": education.GEMINI_CONSENT}
        reply = a.post("/api/education/chat", json=query).json()
        assert reply["record_based"] and reply["sources"][0]["kind"] == "report"
        assert reply["sources"][0]["record"] == doc and "SYNTHETIC_PRIVATE_NOTE" not in reply["answer"]
        assert doc not in str(b.post("/api/education/chat", json=query).json())
        assert a.patch(path + "/review-note", json={"note": ""}).status_code == 200
        assert doc not in str(a.post("/api/education/chat", json=query).json())
