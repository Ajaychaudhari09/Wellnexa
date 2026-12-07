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
