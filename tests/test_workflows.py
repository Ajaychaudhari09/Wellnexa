from datetime import datetime, timedelta, timezone
from uuid import uuid4

import fitz
import pyotp
import pytest
from fastapi.testclient import TestClient

from backend import auth, files
from backend.main import app
from backend.store import connect, now, seal

HEAD = {"X-WellNexa-Request": "1"}
PASS = "Magnolia-lantern-2049!"
DATE = "2025-10-01"


@pytest.fixture
def guest():
    with TestClient(app, headers=HEAD) as test:
        with connect() as db:
            db.execute("DELETE FROM limits WHERE key<>'seed:knowledge'")
        yield test


def client():
    return TestClient(app, headers=HEAD)


def register(browser, role="patient"):
    token = uuid4().hex[:9]
    response = browser.post("/api/auth/register", json={
        "name": f"Sample {role} {token}", "email": f"{token}@demo.example", "password": PASS, "role": role,
        "registration": f"SYNTHETIC-{token}" if role == "doctor" else None})
    assert response.status_code == 201, response.text
    return response.json()


def enroll(browser):
    response = browser.post("/api/auth/totp/setup")
    assert response.status_code == 200, response.text
    secret = response.json()["secret"]
    response = browser.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()})
    assert response.status_code == 200, response.text
    return secret


def administrator():
    browser = client()
    email = f"{uuid4().hex}@demo.example"
    secret = pyotp.random_base32()
    with connect() as db:
        ident = auth.create_user(db, name="Synthetic Administrator", email=email, password=PASS, role="admin", verified=True)
        db.execute("UPDATE users SET totp=? WHERE id=?", (seal(secret, f"totp:{ident}"), ident))
    response = browser.post("/api/auth/login", json={"email": email, "password": PASS, "code": pyotp.TOTP(secret).now()})
    assert response.status_code == 200, response.text
    return browser


def lab(browser, document=None):
    response = browser.post("/api/health/labs", json={"name": "Hemoglobin", "day": DATE, "value": 13.2,
                            "unit": "g/dL", "low": 12, "high": 15, "document": document})
    assert response.status_code == 201, response.text
    return response.json()["id"]



def test_admin_account_activity(guest):
    admin = administrator()
    before = admin.get("/api/admin/account-activity").json()
    patient = register(guest)
    assert guest.get("/api/admin/account-activity").status_code == 403
    second_browser = client()
    assert second_browser.post("/api/auth/login", json={"email": patient["email"], "password": PASS}).status_code == 200
    assert second_browser.post("/api/auth/login", json={"email": patient["email"], "password": PASS}).status_code == 200
    after = admin.get("/api/admin/account-activity").json()
    assert after["current_accounts"] == before["current_accounts"] + 1
    assert after["registrations"] == before["registrations"] + 1
    assert after["sign_ins"] == before["sign_ins"] + 2
    assert after["signed_in_users"] == before["signed_in_users"] + 1


def test_patient_doctor_admin_and_consent(guest):
    patient = register(guest)
    other = client()
    register(other)
    clinician = client()
    doctor = register(clinician, "doctor")
    assert clinician.get("/api/appointments").status_code == 403
    enroll(clinician)
    assert clinician.get("/api/appointments").status_code == 403
    assert guest.get("/api/doctors").json() == []
    admin = administrator()
    assert admin.get("/api/health/workspace").status_code == 403
    assert admin.post(f'/api/admin/users/{doctor["id"]}/approve').status_code == 200
    assert guest.get("/api/doctors").json()[0]["id"] == doctor["id"]

    row = lab(guest)
    slot = (datetime.now(timezone.utc) + timedelta(hours=4)).replace(second=0, microsecond=0)
    assert clinician.post("/api/doctor/availability", json={"when": slot.isoformat()}).status_code == 200
    visit = guest.post("/api/appointments", json={"doctor": doctor["id"], "when": slot.isoformat()})
    assert visit.status_code == 201, visit.text
    ident = visit.json()["id"]
    assert other.post("/api/appointments", json={"doctor": doctor["id"], "when": slot.isoformat()}).status_code == 409
    next_slot = datetime.fromtimestamp(guest.get("/api/appointments").json()[0]["when"], timezone.utc)
    overlaps = {"doctor": doctor["id"], "when": (next_slot + timedelta(minutes=15)).isoformat()}
    assert other.post("/api/appointments", json=overlaps).status_code == 409
    after_slot = {**overlaps, "when": (next_slot + timedelta(minutes=30)).isoformat()}
    assert clinician.post("/api/doctor/availability", json={"when": after_slot["when"]}).status_code == 200
    assert other.post("/api/appointments", json=after_slot).status_code == 201
    assert other.patch(f"/api/appointments/{ident}", json={"status": "cancelled"}).status_code == 404
    assert guest.patch(f"/api/appointments/{ident}", json={"status": "approved"}).status_code == 409
    rx = {"medicines": [{"name": "Synthetic medicine", "dose": "As recorded", "frequency": "As recorded", "duration": "As recorded"}]}
    assert clinician.post(f"/api/appointments/{ident}/prescriptions", json=rx).status_code == 409
    assert clinician.patch(f"/api/appointments/{ident}", json={"status": "approved"}).status_code == 200
    assert clinician.post(f"/api/appointments/{ident}/prescriptions", json=rx).status_code == 201
    assert clinician.get("/api/doctor/prescriptions").json()[0]["medicines"] == rx["medicines"]
    assert any(x["kind"] == "prescription" for x in guest.get("/api/health/workspace").json()["rows"])
    assert not any(x["kind"] == "prescription" for x in other.get("/api/health/workspace").json()["rows"])

    path = f'/api/doctor/patients/{patient["id"]}'
    assert clinician.get(path).status_code == 404
    assert other.get(f"/api/education/lab/{row}").status_code == 404
    assert guest.post("/api/grants", json={"doctor": doctor["id"], "categories": ["labs"], "days": 1}).status_code == 201
    assert clinician.get(path).json()["labs"][0]["id"] == row
    assert clinician.post(path + "/notes", json={"category": "vitals", "record": row, "body": "Denied"}).status_code == 404
    assert clinician.post(path + "/notes", json={"category": "labs", "record": row, "body": "Synthetic clinician note"}).status_code == 201
    assert any(row["action"] == "viewed_shared" for row in guest.get("/api/access").json())
    grant = guest.get("/api/grants").json()[0]["id"]
    assert other.delete(f"/api/grants/{grant}").status_code == 404
    with connect() as db:
        db.execute("UPDATE grants SET expires=? WHERE id=?", (now() - 1, grant))
    assert clinician.get(path).status_code == 404
    assert guest.post("/api/grants", json={"doctor": doctor["id"], "categories": ["labs"], "days": 1}).status_code == 201
    active = guest.get("/api/grants").json()[0]["id"]
    assert guest.delete(f"/api/grants/{active}").status_code == 200
    assert clinician.get(path).status_code == 404
    assert "Synthetic clinician note" in guest.get("/api/health/workspace").text
    assert "Synthetic clinician note" not in admin.get("/api/admin/audit").text


def test_report_review_and_delete(guest):
    register(guest)
    other = client()
    register(other)
    assert guest.post("/api/health/documents", data={"category":"report"}, files={"file":("report.pdf",b"MZ", "application/pdf")}).status_code == 415
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 60), "Hemoglobin 13.2 g/dL (12.0-15.0)")
        raw = pdf.tobytes()
    response = guest.post("/api/health/documents", data={"category":"report"}, files={"file":("report.pdf",raw,"application/pdf")})
    assert response.status_code == 202, response.text
    ident = response.json()["id"]
    assert files.run_one()
    assert other.get(f"/api/health/documents/{ident}").status_code == 404
    candidate = guest.get(f"/api/health/documents/{ident}").json()["candidates"][0]
    assert candidate["name"] == "Hemoglobin" and candidate["unit"] == "g/dL"
    assert not guest.get("/api/health/workspace").json()["rows"]
    result = lab(guest, ident)
    download = guest.get(f"/api/health/documents/{ident}/download")
    assert download.content == raw and "attachment" in download.headers["content-disposition"]
    assert guest.get(f"/api/education/lab/{result}").status_code == 200
    with connect() as db:
        assert bytes(db.execute("SELECT body FROM documents WHERE id=?", (ident,)).fetchone()[0]) != raw
    summary = guest.get("/api/account/export/json").json()
    assert ident not in str(summary) and "original_documents_base64" not in summary
    assert summary["tables"]["lab_results"]["rows"][0]["name"] == "Hemoglobin"
    assert guest.get("/api/account/export/pdf").content.startswith(b"%PDF")
    assert guest.delete(f"/api/health/record/{ident}").status_code == 200
    assert guest.get(f"/api/education/lab/{result}").status_code == 404
    assert guest.get(f"/api/health/documents/{ident}/download").status_code == 404


def test_medicine_food_fitness_wellness_and_assistant(guest):
    register(guest)
    date = guest.get("/api/health/workspace").json()["today"]
    response = guest.put("/api/health/profile", json={"birth":"1990-01-01","sex":"female","height":165,"weight":60,
                         "allergies":["Tofu"],"diet":"vegan","calories":1800,"goals":{"steps":5000}})
    assert response.status_code == 200, response.text
    med = guest.post("/api/health/medicines", json={"name":"Tofu","dose":"Synthetic","frequency":"Daily","start":date,"end":date,
                     "times":["00:00"], "quantity":2,"threshold":1})
    assert med.status_code == 201, med.text
    ident = med.json()["id"]
    endpoint = f"/api/health/medicines/{ident}/dose"
    for status in ("taken","taken"):
        assert guest.post(endpoint,json={"day":date,"time":"00:00","status":status}).status_code == 200
    snapshot = guest.get("/api/health/workspace").json()
    item = next(r for r in snapshot["rows"] if r["kind"] == "medicine")
    assert item["quantity"] == 1 and item["allergy"]
    assert snapshot["adherence"]["7"]["percent"] == 100
    assert any(r["category"] == "refill" and r["due"] for r in snapshot["reminders"])
    refill = next(r["id"] for r in snapshot["reminders"] if r["category"] == "refill")
    assert guest.post("/api/health/reminders/" + refill,json={"action":"snooze"}).status_code == 200
    assert guest.post("/api/health/reminders/" + refill,json={"action":"snooze"}).status_code == 409
    assert guest.post(endpoint,json={"day":date,"time":"00:00","status":"skipped"}).status_code == 200
    assert guest.post("/api/health/foods",json={"food":"Banana","day":date,"grams":200,"meal":"Breakfast"}).status_code == 201
    assert guest.post("/api/health/metrics",json={"day":date,"metric":"steps","value":5300}).status_code == 201
    assert guest.post("/api/health/mood",json={"day":date,"mood":4,"stress":2}).status_code == 201
    journal = guest.post("/api/health/journal",json={"day":date,"body":"Synthetic script literal <script>example</script>","tags":["test"]})
    assert journal.status_code == 201
    assert "<script>" in guest.get("/api/health/journal").json()[0]["body"]
    plan = guest.get("/api/health/meal-plan").json()
    assert abs(plan["total"] - 1800) < 180 and not any(item["food"] == "Firm tofu" for item in plan["items"])
    snapshot = guest.get("/api/health/workspace").json()
    assert snapshot["nutrition"]["kcal"] == 178 and snapshot["indicators"]["bmi"] == 22.0
    assert guest.post("/api/education/chat",json={"question":"What supports healthy sleep?"}).json()["sources"]
    assert guest.post("/api/education/chat",json={"question":"How many mg should I take?"}).json()["flag"] == "referral"
    assert guest.post("/api/education/chat",json={"question":"I have chest pain and shortness of breath"}).json()["flag"] == "emergency"
    assert guest.post("/api/education/chat",json={"question":"Show my steps","use_records":False}).json()["sources"] == []
    assert guest.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": True}).status_code == 200
    assert guest.post("/api/education/chat",json={"question":"Show my steps","use_records":True}).json()["sources"][0]["record"]
    assert guest.delete("/api/education/chat").status_code == 200
    assert guest.get("/api/education/chat").json() == []


def test_auth_lockout_refresh_csrf_and_data_deletion(guest):
    account = register(guest)
    assert client().get("/api/health/workspace").status_code == 401
    assert guest.post("/api/auth/logout",headers={"Origin":"https://foreign.invalid"}).status_code == 403
    assert guest.get("/api/health/workspace").headers["X-Frame-Options"] == "DENY"
    token = guest.cookies.get("wn_refresh")
    assert guest.post("/api/auth/refresh").status_code == 200
    assert guest.cookies.get("wn_refresh") != token
    assert client().post("/api/auth/refresh",headers={"Cookie":"wn_refresh=" + token}).status_code == 401
    assert guest.get("/api/auth/me").status_code == 401
    for _ in range(5):
        assert guest.post("/api/auth/login",json={"email":account["email"],"password":"bad"}).status_code == 401
    assert guest.post("/api/auth/login",json={"email":account["email"],"password":PASS}).status_code == 401
    with connect() as db:
        db.execute("UPDATE users SET locked=? WHERE id=?", (now()-1, account["id"]))
    assert guest.post("/api/auth/login",json={"email":account["email"],"password":PASS}).status_code == 200
    lab(guest)
    assert guest.request("DELETE","/api/account",json={"confirmation":"DELETE MY ACCOUNT","password":PASS}).status_code == 200
    assert guest.get("/api/auth/me").status_code == 401
    with connect() as db:
        assert not db.execute("SELECT 1 FROM entries WHERE owner=?", (account["id"],)).fetchone()
        assert not db.execute("SELECT 1 FROM audit WHERE actor=? OR subject=?", (account["id"],account["id"])).fetchone()


def test_password_reset_and_clinical_admin(guest, monkeypatch):
    import re
    import sqlite3

    messages = []
    monkeypatch.setattr(auth.email_service, "send_email", lambda *args: messages.append(args) or True)
    monkeypatch.setenv("FRONTEND_URL", "https://wellnexa.example")
    account = register(guest)
    response = guest.post("/api/auth/forgot", json={"email":account["email"]})
    assert response.status_code == 200
    assert messages[-1][0] == account["email"]
    assert "https://wellnexa.example/workspace#reset=" in messages[-1][2]
    token = re.search(r"#reset=([\w-]+)", messages[-1][2])[1]
    new_password = "Synthetic-reset-Phrase-2049!"
    assert guest.post("/api/auth/reset", json={"token":token,"password":new_password}).status_code == 200
    assert guest.get("/api/auth/me").status_code == 401
    assert guest.post("/api/auth/reset", json={"token":token,"password":new_password}).status_code == 400
    assert guest.post("/api/auth/login", json={"email":account["email"],"password":new_password}).status_code == 200
    admin = administrator()
    source = {"title":"Synthetic topic zephyr","publisher":"Synthetic publisher","url":"https://example.org/source",
              "license":"Synthetic test summary", "summary":"Zephyr represents a synthetic topic used to exercise the source index."}
    added = admin.post("/api/admin/knowledge",json=source)
    assert added.status_code == 201
    assert any(item["id"] == added.json()["id"] for item in admin.get("/api/admin/knowledge").json())
    assert guest.post("/api/education/chat",json={"question":"What is zephyr?"}).json()["sources"][0]["url"] == source["url"]
    assert admin.delete("/api/admin/knowledge/" + added.json()["id"]).status_code == 200
    assert guest.post("/api/education/chat",json={"question":"What is zephyr?"}).json()["sources"] == []
    with pytest.raises(sqlite3.IntegrityError), connect() as db:
        db.execute("UPDATE audit SET action='altered' WHERE id=(SELECT max(id) FROM audit)")
    with pytest.raises(sqlite3.IntegrityError), connect() as db:
        db.execute("DELETE FROM audit WHERE id=(SELECT max(id) FROM audit)")


def test_synthetic_scan_and_document_boundaries(guest):
    import io
    import shutil
    import time

    from PIL import Image, ImageDraw, ImageFont
    from backend import ocr_worker

    register(guest)
    assert guest.post("/api/health/documents", data={"category":"report"},
                      files={"file":("oversized.png", b"x" * (10 * 1024 * 1024 + 1),"image/png")}).status_code == 413
    with fitz.open() as pdf:
        for _ in range(21):
            pdf.new_page()
        raw = pdf.tobytes()
    assert guest.post("/api/health/documents", data={"category":"report"}, files={"file":("many.pdf",raw,"application/pdf")}).status_code == 422
    assert ocr_worker.parse("Synthetic item 2 mg once daily for 4 days", "prescription")[0]["frequency"] == "once daily"
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract is needed for the scanned-image check.")
    bitmap = Image.new("RGB", (1050, 250), "white")
    draw = ImageDraw.Draw(bitmap)
    draw.text((50,80), "Hemoglobin 13.2 g/dL", fill="black", font=ImageFont.load_default(size=48))
    png = io.BytesIO()
    bitmap.save(png, "PNG")
    text, confidence = ocr_worker.scan(bitmap, time.monotonic() + 30)
    assert "13.2" in text and confidence >= 60
    assert ocr_worker.extract(png.getvalue(),"image/png","report")["candidates"][0]["value"] == 13.2
    with fitz.open() as pdf:
        page = pdf.new_page(width=650,height=150)
        page.insert_image(page.rect,stream=png.getvalue())
        scan = ocr_worker.extract(pdf.tobytes(),"application/pdf","report")
    assert scan["pages"][0]["mode"] == "OCR" and scan["candidates"][0]["name"] == "Hemoglobin"


def test_external_care_and_data_read_controls(guest):
    register(guest)
    appointment = {"external":"Synthetic external clinic","when":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}
    created = guest.post("/api/appointments",json=appointment)
    assert created.status_code == 201, created.text
    upcoming = guest.get("/api/health/workspace").json()["reminders"]
    assert any(item["category"] == "appointment" for item in upcoming)
    reminder = guest.post("/api/health/reminders",json={**appointment,"title":"Synthetic checkup","category":"checkup"})
    assert reminder.status_code == 422
    reminder = guest.post("/api/health/reminders",json={"when":appointment["when"],"title":"Synthetic checkup","category":"checkup"})
    assert reminder.status_code == 201
    assert guest.post("/api/health/reminders/" + reminder.json()["id"],json={"action":"dismiss"}).status_code == 200
    assert guest.patch("/api/appointments/" + created.json()["id"],json={"status":"cancelled"}).status_code == 200
    assert guest.get("/api/health/workspace").json()["reminders"] == []
    assert guest.get("/api/health/foods").status_code == 200
    assert guest.get("/api/demo/source").status_code == 404
    assert guest.post("/api/demo/patient").status_code == 404
    assert guest.get("/api/status").json() == {"ok":True,"demo":False,"source":False,"local_admin":True}
    assert guest.post("/api/auth/logout").status_code == 200
    assert guest.get("/api/appointments").status_code == 401


def test_parallel_requests_keep_transactions_responsive(guest):
    from concurrent.futures import ThreadPoolExecutor

    register(guest)
    date = guest.get("/api/health/workspace").json()["today"]

    def operation(i):
        if i % 2:
            return guest.post("/api/health/metrics", json={"metric":"steps","value":i,"day":date}).status_code
        return guest.get("/api/health/workspace").status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        result = list(pool.map(operation, range(24)))
    assert result == [201 if i % 2 else 200 for i in range(24)]
    assert len([row for row in guest.get("/api/health/workspace").json()["rows"] if row["kind"] == "fitness"]) == 12


def test_local_model_can_only_rank_selected_sources(monkeypatch):
    import json
    from backend import local_model

    items = [(3, "Public summary", {"title":"Source A"}), (2, "Another summary", {"title":"Source B"})]

    class FakeConnection:
        status = 200
        ids = [1,0]

        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 11434

        def request(self, method, path, body, headers):
            assert path == "/api/chat"
            data = json.loads(body)
            assert data["model"] == "synthetic"
            assert not data["stream"]

        def getresponse(self):
            return self

        def read(self, limit):
            return json.dumps({"message":{"content":json.dumps({"ids":self.ids})}}).encode()

        def close(self):
            pass

    monkeypatch.setenv("WELLNEXA_OLLAMA_MODEL", "synthetic")
    monkeypatch.setattr(local_model.http.client,"HTTPConnection",FakeConnection)
    ranked, model = local_model.rank("Synthetic education question", items)
    assert ranked == list(reversed(items)) and model.startswith("ollama:")
    FakeConnection.ids = [99]
    assert local_model.rank("Synthetic education question", items) == (items, None)


def test_encrypted_backup_restores_synthetic_database(tmp_path):
    import os
    import sqlite3
    from contextlib import closing

    from cryptography.exceptions import InvalidTag
    from backend.backup import backup, restore

    source = tmp_path / "source.db"
    archive = tmp_path / "backup.sealed"
    restored = tmp_path / "restored.db"
    key = os.urandom(32)
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE samples(v TEXT)")
        db.execute("INSERT INTO samples VALUES('synthetic backup record')")
        db.commit()
    backup(source, archive, key)
    assert b"synthetic backup record" not in archive.read_bytes()
    with pytest.raises(InvalidTag):
        restore(archive, restored, os.urandom(32))
    assert not restored.exists()
    restore(archive, restored, key)
    with closing(sqlite3.connect(restored)) as db:
        assert db.execute("SELECT v FROM samples").fetchone()[0] == "synthetic backup record"
    with pytest.raises(FileExistsError):
        restore(archive, restored, key)


def test_sign_out_other_sessions_keeps_current_session(guest):
    reg = register(guest)
    other = client()
    assert other.post("/api/auth/login", json={"email": reg["email"], "password": PASS}).status_code == 200
    unrelated = client()
    register(unrelated)
    assert guest.get("/api/account/sessions").json() == {"other_active_sessions": 1}
    assert guest.post("/api/account/sessions/revoke-others").json() == {"revoked": 1}
    assert guest.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    assert unrelated.get("/api/auth/me").status_code == 200


def test_meal_batch_validates_all_items_before_logging(guest):
    register(guest)
    original = guest.get("/api/health/workspace").json()
    food = {"food": "Banana", "grams": 100, "meal": "Breakfast", "day": original["today"]}
    unknown = {**food, "food": "Not a catalog item"}
    assert guest.post("/api/health/foods/batch", json={"items": [food, unknown]}).status_code == 422
    assert guest.get("/api/health/workspace").json()["nutrition"]["kcal"] == original["nutrition"]["kcal"]
    assert guest.post("/api/health/foods/batch", json={"items": [food]}).status_code == 201
    assert guest.get("/api/health/workspace").json()["nutrition"]["kcal"] == original["nutrition"]["kcal"] + 89
