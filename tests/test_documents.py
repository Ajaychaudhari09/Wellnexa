import io
import shutil
from uuid import uuid4

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import files
from backend.main import app
from backend.store import connect, entries, initialize

HEAD = {"X-WellNexa-Request": "1"}


@pytest.fixture(autouse=True)
def reset_limits_and_users():
    initialize()
    with connect() as db:
        existing = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        db.execute("DELETE FROM limits WHERE key <> 'seed:knowledge'")
    yield
    with connect() as db:
        db.execute("DELETE FROM limits WHERE key <> 'seed:knowledge'")
        current = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        for uid_val in current - existing:
            db.execute("DELETE FROM users WHERE id=?", (uid_val,))


def register_patient():
    c = TestClient(app, headers=HEAD)
    tok = uuid4().hex[:9]
    res = c.post("/api/auth/register", json={
        "name": f"DocPatient {tok}",
        "email": f"{tok}@demo.example",
        "password": "Qa9!" + uuid4().hex,
        "role": "patient",
    })
    assert res.status_code == 201, res.text
    return c, res.json()


def make_pdf(text: str, encrypted: bool = False) -> bytes:
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 60), text)
        if encrypted:
            return pdf.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
        return pdf.tobytes()


def test_webp_upload_owner_dedup_and_inline_preview():
    c1, _ = register_patient()
    c2, _ = register_patient()

    # Valid WEBP upload accepted (202)
    img = Image.new("RGB", (120, 60), "white")
    buf = io.BytesIO()
    img.save(buf, format="WEBP")
    webp_bytes = buf.getvalue()

    r1 = c1.post("/api/health/documents", data={"category": "report"}, files={"file": ("scan.webp", webp_bytes, "image/webp")})
    assert r1.status_code == 202, r1.text
    doc_id = r1.json()["id"]

    # Duplicate upload by same owner returns 409 with existing_id
    dup = c1.post("/api/health/documents", data={"category": "report"}, files={"file": ("scan2.webp", webp_bytes, "image/webp")})
    assert dup.status_code == 409
    assert dup.json()["existing_id"] == doc_id

    # Same bytes uploaded by another owner succeeds (owner-scoped dedup, no cross-user leak)
    r2 = c2.post("/api/health/documents", data={"category": "report"}, files={"file": ("scan.webp", webp_bytes, "image/webp")})
    assert r2.status_code == 202
    assert r2.json()["id"] != doc_id

    # Inline preview returns image/webp + Content-Disposition: inline + X-Content-Type-Options: nosniff
    preview = c1.get(f"/api/health/documents/{doc_id}/download?inline=1")
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/webp")
    assert "inline" in preview.headers["content-disposition"]
    assert preview.headers["x-content-type-options"] == "nosniff"


def test_encrypted_pdf_and_corrupted_file_rejected():
    c, _ = register_patient()
    enc_pdf = make_pdf("Hemoglobin 13.2 g/dL", encrypted=True)
    res = c.post("/api/health/documents", data={"category": "report"}, files={"file": ("enc.pdf", enc_pdf, "application/pdf")})
    assert res.status_code == 422

    # Corrupted PNG magic bytes
    bad_png = b"\x89PNG\r\n\x1a\ncorrupted"
    assert c.post("/api/health/documents", data={"category": "report"}, files={"file": ("bad.png", bad_png, "image/png")}).status_code == 422


def test_report_type_inference_idempotent_confirm_and_foreign_denial():
    c1, account = register_patient()
    c2, _ = register_patient()

    raw = make_pdf("Hemoglobin 13.2 g/dL (12.0-15.0)\nGlucose 95 mg/dL (70-99)")
    up = c1.post("/api/health/documents", data={"category": "report"}, files={"file": ("cbc.pdf", raw, "application/pdf")})
    assert up.status_code == 202
    doc_id = up.json()["id"]
    assert files.run_one()

    doc = c1.get(f"/api/health/documents/{doc_id}").json()
    assert doc["report_type"] == "CBC"
    assert doc["status"] == "needs_review"
    cands = doc["candidates"]
    assert len(cands) == 2
    cand0 = cands[0]
    assert cand0["candidate_id"] and cand0["source_page"] == 1 and cand0["detected"]["value"] == 13.2

    # Foreign user denied
    assert c2.post(f"/api/health/documents/{doc_id}/confirm", json={
        "idempotency_key": "k1",
        "items": [{"candidate_id": cand0["candidate_id"], "lab": {
            "name": "Hemoglobin", "value": 13.5, "unit": "g/dL", "low": 12.0, "high": 15.0, "day": "2026-11-30"
        }}]
    }).status_code == 404

    # Confirm first candidate with user correction -> partially_confirmed
    payload1 = {
        "idempotency_key": "key-1",
        "items": [{"candidate_id": cand0["candidate_id"], "lab": {
            "name": "Hemoglobin", "value": 13.5, "unit": "g/dL", "low": 12.0, "high": 15.0, "day": "2026-11-30"
        }}]
    }
    conf1 = c1.post(f"/api/health/documents/{doc_id}/confirm", json=payload1)
    assert conf1.status_code == 200, conf1.text
    body1 = conf1.json()
    assert body1["document_status"] == "partially_confirmed"
    assert body1["items"][0]["outcome"] == "confirmed"
    assert body1["items"][0]["user_corrected"] is True
    rec_id = body1["items"][0]["linked_record_id"]

    # Replay same idempotency_key + same payload -> 200 duplicate, same linked_record_id
    replay = c1.post(f"/api/health/documents/{doc_id}/confirm", json=payload1)
    assert replay.status_code == 200
    assert replay.json()["items"][0]["outcome"] == "duplicate"
    assert replay.json()["items"][0]["linked_record_id"] == rec_id

    # Reuse same idempotency_key with different payload -> 409
    bad_reuse = c1.post(f"/api/health/documents/{doc_id}/confirm", json={
        "idempotency_key": "key-1",
        "items": [{"candidate_id": cand0["candidate_id"], "lab": {
            "name": "Hemoglobin", "value": 14.0, "unit": "g/dL", "low": 12.0, "high": 15.0, "day": "2026-11-30"
        }}]
    })
    assert bad_reuse.status_code == 409

    # Confirm second candidate -> document becomes confirmed
    cand1 = cands[1]
    conf2 = c1.post(f"/api/health/documents/{doc_id}/confirm", json={
        "idempotency_key": "key-2",
        "items": [{"candidate_id": cand1["candidate_id"], "lab": {
            "name": "Glucose", "value": 95, "unit": "mg/dL", "low": 70, "high": 99, "day": "2026-11-30"
        }}]
    })
    assert conf2.status_code == 200
    assert conf2.json()["document_status"] == "confirmed"
    with connect() as db:
        rows = {row["id"]: row for row in entries(db, account["id"], ["lab"])}
    assert len(rows) == 2
    confirmed = rows[rec_id]
    assert (confirmed["document"], confirmed["candidate_id"]) == (doc_id, cand0["candidate_id"])
    assert {key: confirmed[key] for key in ("name", "value", "unit", "low", "high", "day")} == payload1["items"][0]["lab"]


def test_failed_document_retry():
    c, _ = register_patient()
    raw = make_pdf("Hemoglobin 13.2 g/dL")
    up = c.post("/api/health/documents", data={"category": "report"}, files={"file": ("r.pdf", raw, "application/pdf")})
    doc_id = up.json()["id"]

    # Not failed -> retry returns 409
    assert c.post(f"/api/health/documents/{doc_id}/retry").status_code == 409

    # Force failed state in DB and retry
    from backend.store import put
    me_id = c.get("/api/auth/me").json()["id"]
    with connect() as db:
        db.execute("UPDATE documents SET state='done', lease=0 WHERE id=?", (doc_id,))
        put(db, me_id, "document", {
            "name": "r.pdf", "media": "application/pdf", "type": "report", "status": "failed", "error": "OCR timeout"
        }, doc_id)
    retry = c.post(f"/api/health/documents/{doc_id}/retry")
    assert retry.status_code == 202
    assert retry.json()["status"] == "queued"
    assert files.run_one()
    assert c.get(f"/api/health/documents/{doc_id}").json()["status"] == "needs_review"


def test_tesseract_availability_note():
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract binary not installed in sandbox environment.")


@pytest.mark.parametrize("cloud", [False, True])
def test_owner_original_export_matches_uploaded_file(cloud, monkeypatch):

    patient, _ = register_patient()
    other, _ = register_patient()
    originals = {}
    monkeypatch.setattr(files.storage, "is_configured", lambda: cloud)
    monkeypatch.setattr(files.storage, "upload_bytes", lambda key, body, media: originals.__setitem__(key, body))
    monkeypatch.setattr(files.storage, "download_bytes", originals.__getitem__)
    monkeypatch.setattr(files.storage, "delete_object", originals.pop)
    original = make_pdf("Synthetic lab report")
    upload = patient.post("/api/health/documents", data={"category": "report"},
                          files={"file": ("report.pdf", original, "application/pdf")})
    assert upload.status_code == 202, upload.text
    ident = upload.json()["id"]
    export = patient.get("/api/account/export/json")
    assert export.status_code == 200, export.text
    assert "original_documents_base64" not in export.json() and ident not in export.text
    assert patient.get(f"/api/health/documents/{ident}/download").content == original
    assert ident not in other.get("/api/account/export/json").text
    assert patient.delete(f"/api/health/record/{ident}").status_code == 200
    assert not originals


def test_postgres_report_mode_seals_bytes_and_restricts_reads(monkeypatch):
    monkeypatch.setattr(files.storage, "DOCUMENT_STORAGE", "postgres")
    monkeypatch.setattr(files, "PRODUCTION", True)
    monkeypatch.setattr(files.storage, "upload_bytes", lambda *args: pytest.fail("unexpected bucket upload"))
    owner, account = register_patient()
    other, _ = register_patient()
    guest = TestClient(app, headers=HEAD)
    raw = make_pdf("Synthetic no private data")
    up = lambda: owner.post("/api/health/documents", data={"category": "report"},
                           files={"file": ("fixture.pdf", raw, "application/pdf")})
    assert up().status_code == 403
    with connect() as db:
        db.execute("UPDATE users SET email_verified=1 WHERE id=?", (account["id"],))
    saved = up()
    assert saved.status_code == 202, saved.text
    ident = saved.json()["id"]
    with connect(write=False) as db:
        row = db.execute("SELECT body,storage_path FROM documents WHERE id=?", (ident,)).fetchone()
        assert row["storage_path"] is None and bytes(row["body"]) != raw
    path = f"/api/health/documents/{ident}/download"
    assert guest.get(path).status_code == 401
    assert other.get(path).status_code == 404
    received = owner.get(path)
    assert received.status_code == 200 and received.content == raw
    assert received.headers["cache-control"] == "no-store"
    assert other.delete(f"/api/health/record/{ident}").status_code == 404
    assert owner.delete(f"/api/health/record/{ident}").status_code == 200
    with connect(write=False) as db:
        assert not db.execute("SELECT 1 FROM documents WHERE id=?", (ident,)).fetchone()


@pytest.mark.parametrize(("limit", "status"), [("ACCOUNT_STORAGE_LIMIT", 413), ("PROJECT_STORAGE_LIMIT", 507)])
def test_postgres_report_quota_is_enforced_transactionally(monkeypatch, limit, status):
    monkeypatch.setattr(files.storage, "DOCUMENT_STORAGE", "postgres")
    monkeypatch.setattr(files, limit, 32)
    owner, account = register_patient()
    response = owner.post("/api/health/documents", data={"category": "report"},
                          files={"file": ("quota.pdf", make_pdf("Quota fixture"), "application/pdf")})
    assert response.status_code == status, response.text
    with connect(write=False) as db:
        assert not db.execute("SELECT 1 FROM entries WHERE owner=? AND kind='document'",
                              (account["id"],)).fetchone()


def test_verified_signup_can_ocr_a_scanned_report_and_save_only_after_confirmation(monkeypatch):
    from PIL import ImageDraw, ImageFont
    from backend import email_service

    if not shutil.which("tesseract"):
        pytest.skip("Real Tesseract is not installed")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 36)
    except OSError:
        pytest.skip("DejaVu Sans font is required for the synthetic scan")
    monkeypatch.setattr(files, "PRODUCTION", True)
    monkeypatch.setattr(files.storage, "postgres_only", lambda: True)
    monkeypatch.setattr(files.storage, "is_configured", lambda: False)
    captured = {}
    def capture(recipient, kind, token, *_):
        assert kind == "verify_email"
        captured[recipient] = token
        return True
    monkeypatch.setattr(email_service, "send_account_mail", capture)
    client, account = register_patient()
    outsider, _ = register_patient()
    image = Image.new("RGB", (1300, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.text((42, 38), "LAB RESULTS", font=font, fill="black")
    draw.text((42, 109), "Collection date: 2026-10-27", font=font, fill="black")
    draw.text((42, 181), "Hemoglobin 13.2 g/dL (12.0-15.0)", font=font, fill="black")
    draw.text((42, 253), "Alanine aminotransferase 35 U/L (7-56)", font=font, fill="black")
    buf = io.BytesIO()
    image.save(buf, format="PNG", dpi=(300, 300))
    def upload():
        return client.post("/api/health/documents", data={"category": "report"},
                           files={"file": ("synthetic-scan.png", buf.getvalue(), "image/png")})
    assert upload().status_code == 403
    assert client.post("/api/auth/verify-email/request").status_code == 200
    token = captured[account["email"]]
    assert outsider.post("/api/auth/verify-email/confirm", json={"token": token}).status_code == 400
    assert client.post("/api/auth/verify-email/confirm", json={"token": token}).status_code == 200
    assert client.get("/api/auth/me").json()["email_verified"]
    up = upload()
    assert up.status_code == 202, up.text
    path = f"/api/health/documents/{up.json()['id']}"
    assert files.run_one()
    review = client.get(path).json()
    assert review["status"] == "needs_review", review
    candidate = next(item for item in review["candidates"] if item["name"].casefold() == "hemoglobin")
    assert candidate["value"] == 13.2
    assert candidate["day"] == "2026-10-27"
    assert {item["name"] for item in review["candidates"]} == {"Hemoglobin", "Alanine aminotransferase"}
    assert outsider.get(path).status_code == 404
    workspace = client.get("/api/health/workspace").json()
    assert not any(row["kind"] == "lab" for row in workspace["rows"])
    payload = {
        "idempotency_key": "verified-scan-batch",
        "items": [{"candidate_id": item["candidate_id"], "lab": item["detected"]}
                  for item in review["candidates"]],
    }
    confirmation = client.post(f"{path}/confirm", json=payload)
    assert confirmation.status_code == 200, confirmation.text
    assert confirmation.json()["document_status"] == "confirmed"
    assert client.post(f"{path}/confirm", json=payload).status_code == 200
    rows = [row for row in client.get("/api/health/workspace").json()["rows"] if row["kind"] == "lab"]
    assert {(row["name"], row["value"], row["unit"], row["day"], row["document"]) for row in rows} == {
        ("Hemoglobin", 13.2, "g/dL", "2026-10-27", up.json()["id"]),
        ("Alanine aminotransferase", 35.0, "U/L", "2026-10-27", up.json()["id"]),
    }


@pytest.mark.parametrize("category, text, expected_kind", [
    ("report", "Hemoglobin 13.2 g/dL (12.0-15.0)", "lab"),
    ("prescription", "Synthetic Product 10 mg once daily for 5 days", "prescription"),
])
def test_document_confirmation_requires_matching_category(category, text, expected_kind):
    client, _ = register_patient()
    upload = client.post("/api/health/documents", data={"category": category},
                         files={"file": ("synthetic.pdf", make_pdf(text), "application/pdf")})
    assert upload.status_code == 202, upload.text
    assert files.run_one()
    path = f"/api/health/documents/{upload.json()['id']}"
    document = client.get(path).json()
    candidate, = document["candidates"]
    today = client.get("/api/health/workspace").json()["today"]
    lab = {"lab": {"name": "Hemoglobin", "value": 13.2, "unit": "g/dL", "day": today}}
    prescription = {"prescription": {"medicines": [
        {"name": "Synthetic Product", "dose": "10 mg", "frequency": "once daily", "duration": "5 days"},
    ]}}
    correct, wrong = (lab, prescription) if expected_kind == "lab" else (prescription, lab)
    valid = {**correct, "candidate_id": candidate["candidate_id"]}

    # Reject a wrong manual entry and a wrong candidate entry together with an
    # otherwise valid entry, without partially saving the batch.
    for overlap in ({**wrong}, {**wrong, "candidate_id": candidate["candidate_id"]}):
        response = client.post(path + "/confirm", json={
            "idempotency_key": "mismatched-document-category", "items": [valid, overlap],
        })
        assert response.status_code == 422
        assert "same kind" in response.json()["detail"]
    assert client.get(path).json()["status"] == "needs_review"
    count = [r for r in client.get("/api/health/workspace").json()["rows"] if r["kind"] in ("lab", "prescription")]
    assert not count

    response = client.post(path + "/confirm", json={"idempotency_key": "matching-document-category", "items": [valid]})
    assert response.status_code == 200, response.text
    record_id = response.json()["items"][0]["linked_record_id"]
    records = [r for r in client.get("/api/health/workspace").json()["rows"] if r["id"] == record_id]
    assert len(records) == 1 and records[0]["kind"] == expected_kind


def test_processing_document_exposes_running_stage(monkeypatch):
    client, _ = register_patient()
    upload = client.post("/api/health/documents", data={"category": "report"},
                         files={"file": ("synthetic.pdf", make_pdf("Hemoglobin 13.2 g/dL"), "application/pdf")})
    assert upload.status_code == 202, upload.text
    path = f"/api/health/documents/{upload.json()['id']}"
    assert client.get(path).json()["status"] == "queued"
    extract = files.worker

    def check_stage(raw, media, category, action):
        assert action == "extract"
        assert client.get(path).json()["status"] == "running"
        return extract(raw, media, category, action)

    monkeypatch.setattr(files, "worker", check_stage)
    assert files.run_one()
    assert client.get(path).json()["status"] == "needs_review"


def test_eye_exam_scanned_image_reviews_exact_visible_fields_and_private_note():
    if not shutil.which("tesseract"):
        pytest.skip("Tesseract is required for scanned-image QA")
    from PIL import ImageDraw, ImageFont

    model = "DejaVuSans.ttf"
    try:
        font = ImageFont.truetype(model, 45)
    except OSError:
        pytest.skip(f"{model} not installed")
    image = Image.new("RGB", (1250, 620), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(("SYNTHETIC EYE REPORT", "OD Visual acuity: 6/12", "OS IOP: 16 mmHg", "OU Axis: unreadable")):
        draw.text((70, 80 + 95 * i), line, fill="black", font=font)
    blob = io.BytesIO()
    image.save(blob, format="PNG")
    patient, _ = register_patient()
    other, _ = register_patient()
    response = patient.post("/api/health/documents", data={"category": "report"},
                            files={"file": ("synthetic-eye.png", blob.getvalue(), "image/png")})
    assert response.status_code == 202, response.text
    path = f"/api/health/documents/{response.json()['id']}"
    assert files.run_one()
    row = patient.get(path).json()
    assert row["report_type"] == "EYE_EXAM" and not row["candidates"] and row["status"] == "needs_review"
    assert [(f["laterality"], f["value"], f["unit"]) for f in row["eye_findings"]] == [
        ("Right eye (OD)", "6/12", ""), ("Left eye (OS)", "16", "mmHg")]
    assert all(f["source_page"] == 1 and f["source_text"] for f in row["eye_findings"])
    body = {"note": "Compared with original: OD visual acuity 6/12."}
    assert other.patch(path + "/review-note", json=body).status_code == 404
    assert patient.patch(path + "/review-note", json=body).json()["review_note"] == body["note"]
    reviewed = patient.get(path).json()
    assert reviewed["status"] == "confirmed"
    assert patient.post(path + "/retry", json={}).status_code == 202
    assert files.run_one()
    rescanned = patient.get(path).json()
    assert rescanned["status"] == "confirmed" and rescanned["review_note"] == body["note"]
    assert "review_note" not in patient.get("/api/health/documents").json()[0]
    assert not [r for r in patient.get("/api/health/workspace").json()["rows"] if r["kind"] == "lab"]


@pytest.mark.parametrize("category, text", [
    ("report", "Unrecognized report format\nSynthetic narrative with no structured readings."),
    ("prescription", "SyntheticDrops 0.5% eye drops: 1 drop in left eye twice daily for 5 days\n"
                     "SyntheticCream 1% cream: Apply a thin layer on affected area as needed\n"
                     "Synthetic Product 10 mg once daily for 5 days\n"
                     "Weight 70 kg\nInstructions: apply cream as needed"),
])
def test_document_unstructured_report_and_prescription_source_fields(category, text):
    patient, _ = register_patient()
    response = patient.post("/api/health/documents", data={"category": category},
                            files={"file": ("synthetic.pdf", make_pdf(text), "application/pdf")})
    assert response.status_code == 202, response.text
    path = f"/api/health/documents/{response.json()['id']}"
    assert files.run_one()
    row = patient.get(path).json()
    assert row["status"] == "needs_review"
    if category == "report":
        assert row["report_type"] == "UNKNOWN" and not row["candidates"]
        assert text.splitlines()[1] in row["pages"][0]["text"]
    else:
        drops, topical, ambiguous = row["candidates"]
        assert drops["name"] == "SyntheticDrops"
        assert (drops["strength"], drops["form"], drops["dose"]) == ("0.5%", "eye drops", "1 drop in left eye")
        assert drops["source_text"] in row["pages"][0]["text"]
        assert (topical["strength"], topical["form"], topical["dose"], topical["duration"]) == (
            "1%", "cream", "Apply a thin layer on affected area", "")
        assert ambiguous["strength"] == "10 mg" and ambiguous["dose"] == ""
    assert not [r for r in patient.get("/api/health/workspace").json()["rows"] if r["kind"] in ("lab", "prescription")]


def test_eye_chart_preserves_column_order_without_inventing_units():
    from backend.ocr_worker import eye_findings

    rows = eye_findings("SPH CYL AXIS\nOD -1.00 -0.50 170\nOS -2.00 120", 2)
    assert [(r["label"], r["value"], r["unit"], r["source_page"]) for r in rows] == [
        ("SPH", "-1.00", "", 2), ("CYL", "-0.50", "", 2), ("AXIS", "170", "", 2)]


def test_document_upload_rechecks_session_after_file_validation(monkeypatch):
    patient, info = register_patient()

    def validate_and_suspend(raw, media, category, action):
        assert action == "validate"
        with connect() as db:
            db.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (info["id"],))
        return {"ok": True}

    monkeypatch.setattr(files, "worker", validate_and_suspend)
    response = patient.post("/api/health/documents", data={"category": "report"},
                            files={"file": ("synthetic.pdf", make_pdf("Synthetic report"), "application/pdf")})
    assert response.status_code == 401, response.text
    with connect() as db:
        count = db.execute("SELECT count(*) FROM entries WHERE owner=? AND kind='document'",
                           (info["id"],)).fetchone()[0]
    assert count == 0



def test_report_ocr_never_invents_unit_or_ambiguous_date():
    from backend.ocr_worker import parse

    parsed = parse("""Collection date: 06/07/2025
Alanine aminotransferase 35 U / L 7–56
Glucose 95 70–99
Glucose <95 mg/dL
Reference range 95 mg/dL
WBC 7.2 109/L
Platelets 250,000 cells/mm³
WBC 7.2 × 10⁹/L (4–11)
""", "report")
    assert [(item["name"], item["value"], item["unit"]) for item in parsed] == [
        ("Alanine aminotransferase", 35.0, "U/L"), ("Platelets", 250000.0, "cells/mm3"),
        ("White blood cell count", 7.2, "10^9/L"),
    ]
    assert all("day" not in item for item in parsed)


@pytest.mark.parametrize(("title", "expected"), [
    ("Radiology Report\nX-ray left wrist", "BONE_XRAY"),
    ("DEXA Bone Density Scan", "DEXA"),
    ("MRI brain", "MRI"),
    ("CT chest with contrast", "CT"),
    ("Ultrasound abdomen", "ULTRASOUND"),
    ("Unspecified clinical report", "UNKNOWN"),
    ("12-lead ECG report", "ECG"),
    ("Hospital discharge", "DISCHARGE_SUMMARY"),
    ("2D Echocardiography report", "ECHOCARDIOGRAM"),
    ("Laboratory Report\nHistopathology Report", "PATHOLOGY"),
    ("Laboratory Report\nRadiology Report", "IMAGING"),
])
def test_narrative_report_sections_are_private_and_cannot_be_saved_as_labs(title, expected):
    patient, account = register_patient()
    other, _ = register_patient()
    raw = make_pdf(title + "\nFindings: Synthetic finding.\nSoft tissue reviewed.\n"
                   "Impression: Printed synthetic impression.\nDoctor: do not copy.\nHemoglobin 13.2 g/dL")
    up = patient.post("/api/health/documents", data={"category": "report"},
                      files={"file": ("report.pdf", raw, "application/pdf")})
    assert up.status_code == 202, up.text
    path = "/api/health/documents/" + up.json()["id"]
    assert files.run_one()
    review = patient.get(path).json()
    assert review["report_type"] == expected and review["report_review_mode"] == "narrative"
    assert review["status"] == "needs_review"
    assert review["report_sections"] == [
        {"label": "Findings", "text": "Synthetic finding.\nSoft tissue reviewed.", "source_page": 1},
        {"label": "Impression", "text": "Printed synthetic impression.", "source_page": 1},
    ]
    assert not review["candidates"] and "review_note" not in review
    assert "report_sections" not in patient.get("/api/health/documents").json()[0]
    assert other.get(path).status_code == 404
    lab = {"name":"Hemoglobin", "value":13.2, "unit":"g/dL", "day":"2026-10-27"}
    assert patient.post(path + "/confirm", json={"idempotency_key": "not-a-lab", "items": [{"lab": lab}]}).status_code == 422
    note = "Findings (page 1)\nSynthetic finding checked."
    assert patient.patch(path + "/review-note", json={"note": note}).status_code == 200
    saved = patient.get(path).json()
    assert saved["review_note"] == note
    assert saved["status"] == "confirmed"
    with connect() as db:
        [persisted] = entries(db, account["id"], ["document", "lab", "note"])
    assert persisted["id"] == up.json()["id"] and persisted["kind"] == "document"
    assert persisted["report_type"] == expected and persisted["review_note"] == note
    assert persisted["status"] == "confirmed"
    assert persisted["report_sections"] == review["report_sections"]
    assert persisted["candidates"] == []
    original = patient.get(path + "/download")
    assert original.status_code == 200 and original.content == raw
    assert other.get(path + "/download").status_code == 404
    assert not [row for row in patient.get("/api/health/workspace").json()["rows"] if row["kind"] in {"lab", "note"}]


def test_pathology_uses_only_labeled_source_excerpts():
    from backend.ocr_worker import extract

    result = extract(make_pdf("Biopsy Report\nGross description: Synthetic sample excerpt.\n"
                              "Microscopic examination: Synthetic slide excerpt.\n"
                              "Final diagnosis: Not part of this extract.\nKi-67 15 %"),
                     "application/pdf", "report")
    assert result["report_type"] == "PATHOLOGY" and result["report_review_mode"] == "narrative"
    assert result["candidates"] == []
    assert result["report_sections"] == [
        {"label": "Gross description", "text": "Synthetic sample excerpt.", "source_page": 1},
        {"label": "Microscopic examination", "text": "Synthetic slide excerpt.", "source_page": 1},
    ]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is required for scanned-image QA")
def test_scanned_echo_keeps_written_percentage_in_private_review():
    with fitz.open(stream=make_pdf("ECHOCARDIOGRAM REPORT\nFindings: Sample teaching text.\n"
                                  "Ejection fraction 65 %\nImpression: Simulation fixture."), filetype="pdf") as pdf:
        raw = pdf[0].get_pixmap(matrix=fitz.Matrix(3, 3)).tobytes("png")
    patient, _ = register_patient()
    up = patient.post("/api/health/documents", data={"category": "report"},
                      files={"file": ("synthetic-echo.png", raw, "image/png")})
    assert up.status_code == 202, up.text
    assert files.run_one()
    review = patient.get("/api/health/documents/" + up.json()["id"]).json()
    assert review["pages"][0]["mode"] == "OCR"
    assert review["report_type"] == "ECHOCARDIOGRAM" and review["report_review_mode"] == "narrative"
    assert not review["candidates"] and "review_note" not in review
    section = review["report_sections"][0]
    assert section["label"] == "Findings" and section["source_page"] == 1
    assert "Ejection fraction 65%" in section["text"].replace("65 %", "65%")


def test_urine_numeric_rows_preserve_units_and_do_not_route_on_incidental_mri():
    from backend.ocr_worker import extract

    result = extract(make_pdf("Urinalysis report\nRBC 2 /HPF\nProtein | 9O.O | mg/dL | 7O.O - 99.O\n"
                              "Protein 1OO mg/dL\nOD 1O.O mg/dL\n"
                              "Finding: Prior MRI report was reviewed."), "application/pdf", "report")
    assert result["report_type"] == "URINALYSIS" and result["report_review_mode"] == "lab"
    assert [(row["name"], row["value"], row["unit"]) for row in result["candidates"]] == [
        ("RBC", 2, "/HPF"), ("Protein", 90, "mg/dL"),
    ]
    assert result["candidates"][1]["possible_ocr_character_correction"] is True
    assert "9O.O" in result["candidates"][1]["source_text"]


def test_kidney_bone_blood_and_eye_reports_extract_and_save():
    patient, account = register_patient()

    # 1. Kidney Function Test (KFT) -> KIDNEY_PANEL -> autofill & confirm into Lab results
    kft_pdf = make_pdf(
        "KIDNEY FUNCTION TEST\nCollection date: 2026-12-01\n"
        "Serum Creatinine 1.1 mg/dL (0.7-1.3)\n"
        "eGFR 82 mL/min/1.73m2\n"
        "BUN 14 mg/dL (7-20)\n"
        "Uric acid 5.8 mg/dL (3.5-7.2)\n"
        "Microalbumin 18 mg/g (0-30)\n"
    )
    up_kft = patient.post("/api/health/documents", data={"category": "report"}, files={"file": ("kft.pdf", kft_pdf, "application/pdf")})
    assert up_kft.status_code == 202
    assert files.run_one()
    kft_doc = patient.get("/api/health/documents/" + up_kft.json()["id"]).json()
    assert kft_doc["report_type"] == "KIDNEY_PANEL" and kft_doc["report_review_mode"] == "lab"
    assert [(c["name"], c["value"], c["unit"]) for c in kft_doc["candidates"]] == [
        ("Creatinine", 1.1, "mg/dL"),
        ("eGFR", 82.0, "mL/min/1.73m2"),
        ("BUN", 14.0, "mg/dL"),
        ("Uric acid", 5.8, "mg/dL"),
        ("Microalbumin", 18.0, "mg/g"),
    ]
    conf_kft = patient.post(
        f"/api/health/documents/{up_kft.json()['id']}/confirm",
        json={
            "idempotency_key": "kft-all",
            "items": [
                {"candidate_id": c["candidate_id"], "lab": {
                    "name": c["name"], "value": c["value"], "unit": c["unit"],
                    "low": c.get("low"), "high": c.get("high"), "day": c.get("day", "2026-12-01"),
                }}
                for c in kft_doc["candidates"]
            ],
        },
    )
    assert conf_kft.status_code == 200 and conf_kft.json()["document_status"] == "confirmed"

    # 2. Bone & Mineral Panel -> BONE_PROFILE -> autofill & confirm into Lab results
    bone_pdf = make_pdf(
        "BONE PROFILE\nCollection date: 2026-12-01\n"
        "25-OH Vitamin D 28.5 ng/mL (30-100)\n"
        "Calcium 9.4 mg/dL (8.5-10.5)\n"
        "Alkaline phosphatase 72 U/L (44-147)\n"
    )
    up_bone = patient.post("/api/health/documents", data={"category": "report"}, files={"file": ("bone.pdf", bone_pdf, "application/pdf")})
    assert up_bone.status_code == 202
    assert files.run_one()
    bone_doc = patient.get("/api/health/documents/" + up_bone.json()["id"]).json()
    assert bone_doc["report_type"] == "BONE_PROFILE" and bone_doc["report_review_mode"] == "lab"
    assert len(bone_doc["candidates"]) == 3

    # 3. Eye Exam -> EYE_EXAM -> structured eye_findings + private review note
    eye_pdf = make_pdf("EYE EXAM REPORT\nOD IOP 15 mmHg\nOS Sphere -1.25 D\nFindings: Normal optic disc.\n")
    up_eye = patient.post("/api/health/documents", data={"category": "report"}, files={"file": ("eye.pdf", eye_pdf, "application/pdf")})
    assert up_eye.status_code == 202
    assert files.run_one()
    eye_doc = patient.get("/api/health/documents/" + up_eye.json()["id"]).json()
    assert eye_doc["report_type"] == "EYE_EXAM" and eye_doc["report_review_mode"] == "narrative"
    assert len(eye_doc["eye_findings"]) == 2
    assert patient.patch(f"/api/health/documents/{up_eye.json()['id']}/review-note", json={"note": "Checked eye exam."}).status_code == 200


def test_real_tesseract_ocr_extracts_blood_and_kidney_image():
    from backend.ocr_worker import resolve_tesseract
    try:
        resolve_tesseract()
    except FileNotFoundError:
        pytest.skip("Tesseract binary not available.")
    with fitz.open(stream=make_pdf("KIDNEY FUNCTION TEST\nCreatinine 1.2 mg/dL (0.7-1.3)\nHemoglobin 13.4 g/dL (12.0-15.5)"), filetype="pdf") as pdf:
        raw = pdf[0].get_pixmap(matrix=fitz.Matrix(3, 3)).tobytes("png")
    patient, _ = register_patient()
    up = patient.post("/api/health/documents", data={"category": "report"}, files={"file": ("kft-scan.png", raw, "image/png")})
    assert up.status_code == 202
    assert files.run_one()
    doc = patient.get("/api/health/documents/" + up.json()["id"]).json()
    assert doc["pages"][0]["mode"] == "OCR"
    assert doc["status"] == "needs_review"
    names = {c["name"] for c in doc["candidates"]}
    assert {"Creatinine", "Hemoglobin"} <= names



@pytest.mark.parametrize(("category", "printed", "expected"), [
    ("report", "COMPLETE BLOOD COUNT\nCollection date: 2026-12-01\nHemoglobin | 13.6 | 12.0 - 15.5 | g/dL",
     {"name": "Hemoglobin", "value": 13.6, "unit": "g/dL", "day": "2026-12-01", "low": 12.0, "high": 15.5}),
    ("prescription", "PRESCRIPTION\nTab. SyntheticMed | 20 mg | 1 tablet | once daily at 08:00 | 7 days",
     {"name": "SyntheticMed", "strength": "20 mg", "dose": "1 tablet",
      "frequency": "once daily at 08:00", "duration": "7 days"}),
])
def test_tabular_document_fills_editable_candidate_without_saving(category, printed, expected):
    patient, _ = register_patient()
    response = patient.post("/api/health/documents", data={"category": category},
                            files={"file": ("tabular.pdf", make_pdf(printed), "application/pdf")})
    assert response.status_code == 202, response.text
    path = f"/api/health/documents/{response.json()['id']}"
    assert files.run_one()
    review = patient.get(path).json()
    assert review["status"] == "needs_review"
    assert len(review["candidates"]) == 1
    candidate = review["candidates"][0]
    assert {key: candidate[key] for key in expected} == expected
    assert candidate["source_text"] == printed.splitlines()[-1]
    assert not [r for r in patient.get("/api/health/workspace").json()["rows"] if r["kind"] in ("lab", "prescription")]


@pytest.mark.parametrize(("header", "row", "expected"), [
    ("Investigation | Units | Observed value | Biological reference interval",
     "TSH | mIU/L | 2.4 | 0.4 to 4.0", ("TSH", 2.4, "mIU/L", 0.4, 4.0)),
    ("Test  Unit  Result  Flag  Reference range",
     "ALT  U/L  84  H  7-56", ("ALT", 84, "U/L", 7., 56.)),
    ("Reference interval | Analyte | Result | Units",
     "70-99 | Fasting glucose | 102 | mg/dL", ("Fasting glucose", 102, "mg/dL", 70., 99.)),
    ("Test | Result | Unit | Reference range",
     "RBC | 3 | /HPF | 0 to 2", ("RBC", 3, "/HPF", 0., 2.)),
    ("Parameter | Results | Units | Ref. range",
     "Troponin I | 8 | ng/L | < 15", ("Troponin I", 8, "ng/L", None, None)),
])
def test_lab_table_uses_named_columns_without_inventing_values(header, row, expected):
    from backend.ocr_worker import extract

    body = make_pdf(f"Diagnostic results\nCollection date: 2026-12-01\n{header}\n{row}\n\nInterpretation: Sample note.")
    result = extract(body, "application/pdf", "report")
    assert result["report_review_mode"] == "lab"
    assert len(result["candidates"]) == 1
    candidate = result["candidates"][0]
    assert tuple(candidate[key] for key in ("name", "value", "unit", "low", "high")) == expected
    assert candidate["day"] == "2026-12-01"
    assert candidate["status"] == "needs_review"


def test_lab_table_does_not_convert_qualitative_results_or_imaging_to_numbers():
    from backend.ocr_worker import extract

    header = "Test | Result | Unit | Reference range"
    for text in (f"URINALYSIS\n{header}\nUrine glucose | Negative | mg/dL | Negative",
                 f"X-RAY CHEST\n{header}\nCreatinine | 1.2 | mg/dL | 0.6-1.3"):
        result = extract(make_pdf(text), "application/pdf", "report")
        assert not result["candidates"]


def test_qualitative_lab_results_prefill_only_a_private_note():
    from backend.ocr_worker import extract

    body = make_pdf("URINALYSIS\nTest | Result\nUrine glucose | Negative\nProtein | Trace")
    result = extract(body, "application/pdf", "report")
    assert result["report_review_mode"] == "narrative"
    assert result["candidates"] == []
    assert result["report_sections"] == [{
        "label": "Reported qualitative results", "text": "Urine glucose: Negative\nProtein: Trace", "source_page": 1,
    }]


def test_same_scan_can_be_uploaded_as_a_prescription_after_report():
    patient, _ = register_patient()
    content = make_pdf("SYNTHETIC PRESCRIPTION\nSyntheticDrops 0.5% eye drops: 1 drop in left eye twice daily for 5 days")
    def upload(category):
        return patient.post("/api/health/documents", data={"category": category},
                            files={"file": ("synthetic-drops.pdf", content, "application/pdf")})
    report = upload("report")
    prescription = upload("prescription")
    assert report.status_code == prescription.status_code == 202
    assert report.json()["id"] != prescription.json()["id"]
    assert upload("prescription").status_code == 409
    assert files.run_one() and files.run_one()
    review = patient.get(f"/api/health/documents/{prescription.json()['id']}").json()
    assert review["type"] == "prescription"
    candidate = review["candidates"][0]
    assert (candidate["dose"], candidate["frequency"], candidate["duration"]) == (
        "1 drop in left eye", "twice daily", "5 days")
    report_review = patient.get(f"/api/health/documents/{report.json()['id']}").json()
    assert report_review["type"] == "report" and not report_review["candidates"]


def test_mixed_report_upload_keeps_lab_and_imaging_pages_separate():
    with fitz.open() as pdf:
        pdf.new_page().insert_text((55, 55), "X-RAY CHEST\nFindings: Lungs are clear.\nEjection fraction 61 %")
        pdf.new_page().insert_text((55, 55),
            "CLINICAL BIOCHEMISTRY REPORT\nCollection date: 2026-12-01\n"
            "Investigation | Unit of measure | Reported value | Reference range\n"
            "Creatinine | mg/dL | 1.1 | 0.7-1.3")
        raw = pdf.tobytes()
    patient, _ = register_patient()
    response = patient.post("/api/health/documents", data={"category": "report"},
                            files={"file": ("mixed.pdf", raw, "application/pdf")})
    assert response.status_code == 202, response.text
    path = f"/api/health/documents/{response.json()['id']}"
    assert files.run_one()
    review = patient.get(path).json()
    assert review["report_type"] == "MIXED_REPORT" and review["report_review_mode"] == "lab"
    [row] = review["candidates"]
    assert (row["name"], row["value"], row["unit"], row["source_page"]) == ("Creatinine", 1.1, "mg/dL", 2)
    assert review["report_sections"][0]["source_page"] == 1
    assert "Lungs are clear." in review["report_sections"][0]["text"]
    assert not [r for r in patient.get("/api/health/workspace").json()["rows"] if r["kind"] == "lab"]
    payload = {k: row[k] for k in ("name", "value", "unit", "low", "high", "day")}
    saved = patient.post(path + "/confirm", json={"idempotency_key": uuid4().hex,
                         "items": [{"candidate_id": row["candidate_id"], "lab": payload}]})
    assert saved.status_code == 200, saved.text
    [lab] = [r for r in patient.get("/api/health/workspace").json()["rows"] if r["kind"] == "lab"]
    assert lab["name"] == "Creatinine" and lab["value"] == 1.1


def test_unrecognized_lab_title_keeps_measured_results_before_interpretation():
    from backend.ocr_worker import extract
    raw = make_pdf("Annual review\nHemoglobin 13.2 g/dL\nInterpretation: Review with clinician.\nHbA1c 5.1 %")
    result = extract(raw, "application/pdf", "report")
    assert result["report_review_mode"] == "lab"
    assert [row["name"] for row in result["candidates"]] == ["Hemoglobin"]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract required for scans")
def test_real_scan_keeps_named_columns_in_unit_before_value_order():
    from backend.ocr_worker import extract
    from PIL import ImageDraw, ImageFont
    img = Image.new("RGB", (1670, 650), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=40)
    draw.text((45, 55), "LABORATORY REPORT", fill="black", font=font)
    for y, row in [(184, ("Investigation", "Units", "Observed value", "Reference range")),
                   (253, ("Creatinine", "mg/dL", "1.1", "0.7-1.3")),
                   (322, ("Fasting glucose", "mg/dL", "83", "70-99"))]:
        for x, value in zip((45, 445, 785, 1225), row):
            draw.text((x, y), value, fill="black", font=font)
    b = io.BytesIO()
    img.save(b, format="PNG")
    out = extract(b.getvalue(), "image/png", "report")
    assert out["report_review_mode"] == "lab", out["pages"]
    assert [(r["name"], r["value"], r["unit"]) for r in out["candidates"]] == [
        ("Creatinine", 1.1, "mg/dL"), ("Fasting glucose", 83, "mg/dL")], out["pages"]


def test_rescan_recovers_structured_review_without_overwriting_private_note(monkeypatch):
    real_worker = files.worker
    def old_worker(raw, media, kind, command):
        if command == "extract":
            return {"pages": [], "candidates": [], "report_type": "UNKNOWN", "report_review_mode": "narrative"}
        return real_worker(raw, media, kind, command)

    monkeypatch.setattr(files, "worker", old_worker)
    patient, _ = register_patient()
    response = patient.post("/api/health/documents", data={"category": "report"}, files={
        "file": ("older-upload.pdf", make_pdf("LABORATORY REPORT\nHemoglobin 13.2 g/dL"), "application/pdf"),
    })
    assert response.status_code == 202, response.text
    path = f"/api/health/documents/{response.json()['id']}"
    assert files.run_one()
    note = "Original private note."
    assert patient.patch(path + "/review-note", json={"note": note}).status_code == 200
    assert patient.get(path).json()["status"] == "confirmed"
    monkeypatch.setattr(files, "worker", real_worker)
    assert patient.post(path + "/retry", json={}).status_code == 202
    assert files.run_one()
    rescanned = patient.get(path).json()
    assert rescanned["status"] == "needs_review" and rescanned["report_review_mode"] == "lab"
    assert rescanned["review_note"] == note
    assert [row["name"] for row in rescanned["candidates"]] == ["Hemoglobin"]
    assert not [r for r in patient.get("/api/health/workspace").json()["rows"] if r["kind"] == "lab"]


def test_wrapped_lab_values_prefill_only_with_printed_unit_and_keep_source():
    from backend.ocr_worker import extract
    raw = make_pdf("Annual laboratory results\nCollection date: 2026-12-01\n"
                   "Hemoglobin\n13.2\ng/dL (12-16)\n"
                   "Creatinine\n1.1 mg/dL\n"
                   "HbA1c\n6.2\nFerritin\n\n15 ng/mL\n"
                   "Some unlabelled reading\n20 mg/dL")
    result = extract(raw, "application/pdf", "report")
    assert result["report_review_mode"] == "lab"
    assert [(r["name"], r["value"], r["unit"]) for r in result["candidates"]] == [
        ("Hemoglobin", 13.2, "g/dL"), ("Creatinine", 1.1, "mg/dL")]
    assert result["candidates"][0]["source_text"] == "Hemoglobin\n13.2\ng/dL (12-16)"
    assert all(r["status"] == "needs_review" for r in result["candidates"])


def test_mixed_eye_report_reopens_for_detected_medicine_without_creating_lab_or_reminder(monkeypatch):
    source = ("Retina services\nIpthalmology\nSSES PRESCRIPTIONS\nOD VA: 6/6\n"
              "Medication(Rx)\nPNo. | Name | Quantity Frequency | Duration | Eye\n"
              "~~ Sample-KT EYE DROPS - E - | ?) Stimesa | 10 Days | Both Eyes |\n"
              "DemoTears EYE DROPS | 1 drop | 3 times a day | 5 days | Left Eye |\n"
              "Printed on: 04 Sep 2026\n")
    real_worker = files.worker

    def old_worker(raw, media, kind, command):
        if command == "extract":
            return {"pages": [], "candidates": [], "report_type": "UNKNOWN", "report_review_mode": "narrative"}
        return real_worker(raw, media, kind, command)

    monkeypatch.setattr(files, "worker", old_worker)
    patient, _ = register_patient()
    response = patient.post("/api/health/documents", data={"category": "report"},
                            files={"file": ("synthetic-eye.pdf", make_pdf(source), "application/pdf")})
    assert response.status_code == 202, response.text
    path = f"/api/health/documents/{response.json()['id']}"
    assert files.run_one()
    assert patient.patch(path + "/review-note", json={"note": "Previously reviewed."}).status_code == 200
    monkeypatch.setattr(files, "worker", real_worker)
    assert patient.post(path + "/retry", json={}).status_code == 202
    assert files.run_one()
    review = patient.get(path).json()
    assert review["report_type"] == "EYE_EXAM" and review["status"] == "needs_review", review
    assert review["review_note"] == "Previously reviewed."
    assert [finding["value"] for finding in review["eye_findings"]] == ["6/6"]
    first, second = review["candidates"]
    assert first["name"] == "Sample-KT"
    assert tuple(first[k] for k in ("dose", "frequency", "duration", "laterality")) == ("", "", "10 Days", "Both Eyes")
    assert tuple(second[k] for k in ("dose", "frequency", "duration", "laterality")) == ("1 drop", "3 times a day", "5 days", "Left Eye")
    draft = {"medicines": [{"name": second["name"], "dose": second["dose"],
                           "frequency": second["frequency"], "duration": second["duration"]}],
             "instructions": "Printed eye: Left Eye"}
    saved = patient.post(path + "/confirm", json={"idempotency_key": "synthetic-eye-row",
                          "items": [{"candidate_id": second["candidate_id"], "prescription": draft}]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["document_status"] == "partially_confirmed"
    rows = patient.get("/api/health/workspace").json()["rows"]
    assert len([r for r in rows if r["kind"] == "prescription"]) == 1
    assert not [r for r in rows if r["kind"] in ("lab", "reminder")]
