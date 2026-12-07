from datetime import date
from uuid import uuid4

import fitz
from fastapi.testclient import TestClient

from backend.main import app
from backend.store import connect, put

HEAD = {"X-WellNexa-Request": "1"}


def register(client, role="patient"):
    token = uuid4().hex
    email = f"{token}@demo.example"
    result = client.post("/api/auth/register", json={
        "name": "Fixture full account name " + token, "email": email,
        "password": "Fabricated-Waterfall-7399!", "role": role,
        **({"registration": "SYNTHETIC-" + token[:10]} if role == "doctor" else {}),
    })
    assert result.status_code == 201, result.text
    return result.json()["id"], email, token


def test_summary_formats_match_and_exclude_private_sources():
    with TestClient(app, headers=HEAD, client=("127.0.0.21", 50000)) as client, TestClient(app, headers=HEAD, client=("127.0.0.22", 50000)) as other:
        owner, email, token = register(client)
        another, _, _ = register(other)
        day = date(2026, 1, 2).isoformat()
        with connect() as db:
            doc = put(db, owner, "document", {"name": "PRIVATE_ORIGINAL_NAME", "pages": ["PRIVATE_RAW_OCR"],
                "review_note": "PRIVATE_REVIEW_NOTE", "candidates": [{"name": "PRIVATE_UNCONFIRMED_TEST"}]})
            saved = put(db, owner, "lab", {"name": "Blood <panel> & check", "unit": "g/dL",
                "value": 12.3, "low": 12, "high": 18, "day": day, "document": doc, "candidate_id": "PRIVATE_CANDIDATE_ID"})
            put(db, owner, "food", {"day": day, "meal": "Breakfast", "food": "Synthetic oats",
                "nutrients": {"kcal": 140, "protein": 5, "carbs": 20, "fat": 4, "PRIVATE_UNKNOWN_KEY": 123},
                "preview_token": "PRIVATE_SCAN_TOKEN"})
            put(db, owner, "fitness", {"day": day, "metric": "sleep", "value": 7, "detail": "PRIVATE_FITNESS_NOTE"})
            put(db, owner, "mood", {"day": day, "mood": 3, "stress": 2})
            put(db, owner, "journal", {"body": "PRIVATE_JOURNAL"})
            put(db, owner, "chat", {"message": "PRIVATE_CHAT"})
            put(db, owner, "device", {"device_id": "PRIVATE_DEVICE"})
            put(db, another, "lab", {"name": "PRIVATE_OTHER_PATIENT", "unit": "g/dL", "value": 123, "day": day})
        json_download = client.get("/api/account/export/json")
        pdf_download = client.get("/api/account/export/pdf")
        for result, extension in ((json_download, "json"), (pdf_download, "pdf")):
            assert result.status_code == 200, result.text if extension == "json" else result.status_code
            assert "no-store" in result.headers["cache-control"]
            assert result.headers["x-content-type-options"] == "nosniff"
            assert result.headers["content-disposition"] == f'attachment; filename="wellnexa-health.{extension}"'
        report = json_download.json()
        assert report["schema_version"] == 1
        assert report["tables"]["lab_results"]["rows"] == [
            {"day": day, "name": "Blood <panel> & check", "value": 12.3, "unit": "g/dL", "low": 12, "high": 18},
        ]
        assert report["tables"]["nutrition"]["rows"][0]["protein"] == 5
        assert report["tables"]["fitness"]["rows"][0]["unit"] == "hr"
        assert report["tables"]["wellness"]["rows"][0]["mood"] == 3
        with fitz.open(stream=pdf_download.content, filetype="pdf") as pdf:
            printed = " ".join(" ".join(page.get_text().split()) for page in pdf)
            assert "Result date" in printed and "Blood <panel> & check" in printed and "12.3" in printed
            assert "Synthetic oats" in printed and "Private health information" in printed
            assert not pdf.is_encrypted
        for result in (json_download.text, printed):
            assert all(marker not in result for marker in (email, token, owner, doc, saved, "PRIVATE_",
                                                           "original_documents_base64", "access_history"))
        other_summary = other.get("/api/account/export/json").json()
        assert [row["name"] for row in other_summary["tables"]["lab_results"]["rows"]] == ["PRIVATE_OTHER_PATIENT"]


def test_exports_need_patient_session():
    with TestClient(app, headers=HEAD, client=("127.0.0.23", 50000)) as anonymous, TestClient(app, headers=HEAD, client=("127.0.0.24", 50000)) as doctor:
        register(doctor, "doctor")
        for kind in ("json", "pdf"):
            assert anonymous.get(f"/api/account/export/{kind}").status_code == 401
            assert doctor.get(f"/api/account/export/{kind}").status_code == 403
