import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from datetime import date
from pathlib import PurePath
from typing import Literal

import httpx
from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import Field, model_validator

from . import reviewed_reports, schemas as S
from . import storage
from .auth import require_verified_email, attempt, authenticate, transaction
from .care import patient
from .health import get_profile, local_day, owned, payload
from .store import PRODUCTION, audit, connect, entries, now, open_bytes, put, seal_bytes, uid, unpack

router = APIRouter(prefix="/api/health/documents", tags=["Documents"])
LIMIT = 10 * 1024 * 1024
ACCOUNT_STORAGE_LIMIT = 24 * 1024 * 1024
PROJECT_STORAGE_LIMIT = 96 * 1024 * 1024


class ConfirmLab(S.Input):
    name: S.Text
    value: float = Field(ge=-1e7, le=1e7)
    unit: S.Text
    low: float | None = None
    high: float | None = None
    day: date

    @model_validator(mode="after")
    def bounds(self):
        if (self.low is None) != (self.high is None) or (self.low is not None and self.low >= self.high):
            raise ValueError("Enter both printed bounds, with the lower bound first.")
        return self


class DocumentReviewNote(S.Input):
    note: S.Note


class ConfirmPrescription(S.Input):
    medicines: list[S.Drug] = Field(min_length=1, max_length=24)
    instructions: S.Note = ""


class ConfirmItem(S.Input):
    candidate_id: str | None = Field(None, min_length=1, max_length=64)
    lab: ConfirmLab | None = None
    prescription: ConfirmPrescription | None = None

    @model_validator(mode="after")
    def exclusive(self):
        if (self.lab is None) == (self.prescription is None):
            raise ValueError("Provide exactly one of lab or prescription.")
        return self


class ConfirmRequest(S.Input):
    # The web client combines a document ID and a candidate ID into a 73-character key.
    idempotency_key: str = Field(min_length=1, max_length=96)
    items: list[ConfirmItem] = Field(min_length=1, max_length=100)


def worker(raw, media, category, action):
    allowed = ("PATH", "LANG", "LC_ALL", "TESSDATA_PREFIX", "WELLNEXA_OCR_LANG", "WELLNEXA_TESSERACT_CMD", "SYSTEMROOT", "WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "TEMP", "TMP", "PATHEXT")
    environment = {key: os.environ[key] for key in allowed if key in os.environ}
    try:
        result = subprocess.run([sys.executable, "-m", "backend.ocr_worker", action, media, category], check=True,
                                input=raw, capture_output=True, timeout=58 if action == "extract" else 6, env=environment)
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, ValueError):
        return {"error": "Document processing could not finish. You can enter details manually."}


def upload_user(request: Request):
    with connect(write=False) as db:
        user = authenticate(request, db)
        if user["role"] != "patient":
            raise HTTPException(403, "Patient access is required.")
        # This upload authorizes directly to avoid holding a DB transaction during OCR validation.
        require_verified_email(user)
        if PRODUCTION and storage.postgres_only() and not user["email_verified"]:
            raise HTTPException(403, "Verify your email in Settings before uploading a report.")
        return user


def detect_media(raw):
    if raw.startswith(b"%PDF-"):
        return "application/pdf"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"RIFF") and len(raw) >= 12 and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


@router.post("", status_code=202)
def upload(file: UploadFile = File(), category: Literal["report", "prescription"] = Form(...), user=Depends(upload_user)):
    # Release the auth transaction before document validation to avoid blocking other requests.
    ident = user["id"]
    if file.size is not None and file.size > LIMIT:
        raise HTTPException(413, "Upload a document of 10 MB or less.")
    raw = file.file.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise HTTPException(413, "Upload a document of 10 MB or less.")
    media = detect_media(raw)
    if not media:
        raise HTTPException(415, "Upload a valid PDF, JPEG, PNG or WEBP.")
    with connect() as db:
        allowed = attempt(db, f"upload:{ident}", 12, 3600)
    if not allowed:
        raise HTTPException(429, "Document limit reached. Try again later.")
    result = worker(raw, media, category, "validate")
    if result.get("error"):
        raise HTTPException(422, result["error"])
    digest = hashlib.sha256(raw).hexdigest()
    name = PurePath((file.filename or "").replace("\\", "/")).name
    name = re.sub(r"[^\w .()\-]", "_", name)[:150].strip(". ") or "Medical document"
    document_id = uid()
    with connect() as db:
        if not db.execute("""SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id
                             WHERE s.id=? AND s.user_id=? AND s.revoked=0 AND s.expires>? AND u.role='patient'""",
                          (user["session"], ident, now())).fetchone():
            raise HTTPException(401, "Sign in again to upload this document.")
        existing = next((item for item in entries(db, ident, ["document"]) if item.get("sha256") == digest and item.get("type") == category), None)
        if existing:
            return JSONResponse({"detail": "This file has already been uploaded.", "existing_id": existing["id"]}, 409)
        pending = db.execute("""SELECT count(*) FROM documents d JOIN entries e ON e.id=d.id
                                WHERE e.owner=? AND d.state<>'done'""", (ident,)).fetchone()[0]
        if pending >= 5:
            raise HTTPException(429, "Wait for your queued documents to finish.")
        put(db, ident, "document", {"name": name, "media": media, "type": category, "status": "queued", "sha256": digest}, document_id)
        if storage.is_configured():
            spath = storage.object_path(ident, document_id, name)
            storage.upload_bytes(spath, raw, media)
            db.execute("INSERT INTO documents(id,body,state,storage_path) VALUES(?,?,'queued',?)",
                       (document_id, b"", spath))
        else:
            encrypted = seal_bytes(raw, f"file:{ident}:{document_id}")
            if storage.postgres_only():
                # connect() serializes writes: quota check and insertion commit together.
                personal = db.execute("""SELECT coalesce(sum(length(d.body)),0)
                    FROM documents d JOIN entries e ON e.id=d.id WHERE e.owner=?""", (ident,)).fetchone()[0]
                if personal + len(encrypted) > ACCOUNT_STORAGE_LIMIT:
                    raise HTTPException(413, "Report storage limit reached. Delete an old report and try again.")
                total = db.execute("SELECT coalesce(sum(length(body)),0) FROM documents").fetchone()[0]
                if total + len(encrypted) > PROJECT_STORAGE_LIMIT:
                    raise HTTPException(507, "Report storage is full. Try again later.")
            db.execute("INSERT INTO documents(id,body,state,storage_path) VALUES(?,?,'queued',NULL)",
                       (document_id, encrypted))
        audit(db, ident, "uploaded", "document")
    return {"id": document_id, "status": "queued"}


@router.get("")
def list_documents(db=Depends(transaction, scope="function"), user=Depends(patient)):
    audit(db, user["id"], "viewed", "documents")
    return [{key: value for key, value in item.items() if key not in ("pages", "candidates", "eye_findings", "report_sections", "review_note", "retry_count", "idempotency_keys")}
            for item in entries(db, user["id"], ["document"], limit=100)]


@router.get("/{ident}")
def read_document(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    item = owned(db, user["id"], ident, "document")
    audit(db, user["id"], "viewed", "document")
    return {k: v for k, v in item.items() if k not in ("idempotency_keys", "retry_count")}


@router.get("/{ident}/signed-url")
def signed_url(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    owned(db, user["id"], ident, "document")
    row = db.execute("SELECT storage_path FROM documents WHERE id=?", (ident,)).fetchone()
    if not row or not row["storage_path"] or not storage.is_configured():
        return {"signed_url": f"/api/health/documents/{ident}/download?inline=true"}
    audit(db, user["id"], "signed_url", "document")
    return {"signed_url": storage.create_signed_url(row["storage_path"], expires_in=300), "expires_in": 300}


def original_document_bytes(row, owner_id: str) -> bytes:
    if row["storage_path"]:
        if not storage.is_configured():
            raise HTTPException(503, "Document storage is temporarily unavailable.")
        try:
            return storage.download_bytes(row["storage_path"])
        except httpx.HTTPError:
            raise HTTPException(503, "Document storage is temporarily unavailable.") from None
    try:
        return open_bytes(row["body"], f"file:{owner_id}:{row['id']}")
    except (InvalidTag, KeyError, ValueError):
        raise HTTPException(503, "The original document could not be read.") from None


@router.get("/{ident}/download")
def download(ident: str, inline: bool = False, db=Depends(transaction, scope="function"), user=Depends(patient)):
    doc = owned(db, user["id"], ident, "document")
    value = db.execute("SELECT id,body,storage_path FROM documents WHERE id=?", (ident,)).fetchone()
    if not value:
        raise HTTPException(404, "Document unavailable.")
    audit(db, user["id"], "downloaded", "document")
    extension = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[doc["media"]]
    content = original_document_bytes(value, user["id"])
    if inline:
        return Response(content, media_type=doc["media"],
                        headers={"Content-Disposition": f'inline; filename="wellnexa-document.{extension}"',
                                 "X-Content-Type-Options": "nosniff"})
    return Response(content, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="wellnexa-document.{extension}"'})


@router.patch("/{ident}/review-note")
def save_review_note(ident: str, data: DocumentReviewNote, db=Depends(transaction, scope="function"), user=Depends(patient)):
    doc = owned(db, user["id"], ident, "document")
    if doc.get("status") in ("queued", "running"):
        raise HTTPException(409, "Wait for document processing before saving your note.")
    if data.note:
        doc["review_note"] = data.note
    else:
        doc.pop("review_note", None)
    if doc.get("type") == "report":
        narrative = doc.get("report_review_mode") == "narrative"
        if data.note:
            doc["reviewed_at"] = now()
            if narrative and not any(c.get("status") != "confirmed" for c in doc.get("candidates", [])):
                doc["status"] = "confirmed"
        else:
            doc.pop("reviewed_at", None)
            if narrative and doc.get("status") == "confirmed":
                doc["status"] = "needs_review"
        reviewed_reports.synchronize(db, user["id"], doc)
    put(db, user["id"], "document", payload(doc), ident)
    audit(db, user["id"], "review_note_updated", "document")
    return {"review_note": data.note, "document_status": doc["status"]}


@router.post("/{ident}/confirm")
def confirm_document(ident: str, data: ConfirmRequest, db=Depends(transaction, scope="function"), user=Depends(patient)):
    doc = owned(db, user["id"], ident, "document")
    if doc.get("status") in ("queued", "running", "failed"):
        raise HTTPException(409, "Document is not ready for confirmation.")
    idemp = doc.get("idempotency_keys") or {}
    req_hash = hashlib.sha256(json.dumps(data.model_dump(mode="json")["items"], sort_keys=True).encode()).hexdigest()
    if data.idempotency_key in idemp:
        if idemp[data.idempotency_key]["hash"] != req_hash:
            raise HTTPException(409, "Idempotency key reused with a different payload.")
        return idemp[data.idempotency_key]["response"]

    candidates = doc.get("candidates") or []
    cand_map = {c.get("candidate_id"): c for c in candidates if c.get("candidate_id")}
    expected_kind = {"report": "lab", "prescription": "prescription"}.get(doc.get("type"))
    is_narrative = doc.get("report_review_mode") == "narrative"

    today = local_day(get_profile(db, user["id"]))
    results = []
    confirmed_at = now()

    for item in data.items:
        item_kind = "lab" if item.lab is not None else "prescription"
        candidate = cand_map.get(item.candidate_id)
        report_prescription = (doc.get("type") == "report" and item_kind == "prescription"
                               and candidate and candidate.get("kind") == "prescription")
        if not report_prescription and (is_narrative or item_kind != expected_kind):
            raise HTTPException(422, "Confirm the same kind of record as the uploaded document, or review its detected medicine rows.")
        if item.lab and item.lab.day > today:
            raise HTTPException(422, "Enter a result date that has already occurred.")
        if item.candidate_id is not None:
            cand = cand_map.get(item.candidate_id)
            if not cand:
                raise HTTPException(404, "Candidate unavailable.")
            if cand.get("kind", expected_kind) != item_kind:
                raise HTTPException(409, "Candidate category does not match this document.")
            if cand.get("status") == "confirmed":
                results.append({
                    "candidate_id": item.candidate_id,
                    "outcome": "duplicate",
                    "linked_record_id": cand.get("linked_record_id"),
                    "user_corrected": cand.get("user_corrected"),
                })
                continue
            detected = cand.get("detected") or {}
            if item.lab:
                confirmed_data = item.lab.model_dump(mode="json")
                user_corrected = (
                    any(confirmed_data.get(k) != detected.get(k) for k in ("name", "value", "unit", "low", "high"))
                    or bool(detected.get("day") and confirmed_data["day"] != detected["day"])
                )
                rec_id = put(db, user["id"], "lab", {**confirmed_data, "document": ident, "candidate_id": item.candidate_id})
            else:
                confirmed_data = item.prescription.model_dump(mode="json")
                first_med = confirmed_data["medicines"][0] if confirmed_data["medicines"] else {}
                user_corrected = len(confirmed_data["medicines"]) != 1 or any(
                    first_med.get(k) != detected.get(k) for k in ("name", "dose", "frequency", "duration")
                )
                rec_id = put(db, user["id"], "prescription", {
                    **confirmed_data, "author": "Patient-entered", "document": ident, "candidate_id": item.candidate_id
                })
            cand["confirmed"] = confirmed_data
            cand["user_corrected"] = user_corrected
            cand["status"] = "confirmed"
            cand["confirmed_at"] = confirmed_at
            cand["linked_record_id"] = rec_id
            results.append({
                "candidate_id": item.candidate_id,
                "outcome": "confirmed",
                "linked_record_id": rec_id,
                "user_corrected": user_corrected,
            })
        else:
            if item.lab:
                confirmed_data = item.lab.model_dump(mode="json")
                rec_id = put(db, user["id"], "lab", {**confirmed_data, "document": ident})
            else:
                confirmed_data = item.prescription.model_dump(mode="json")
                rec_id = put(db, user["id"], "prescription", {**confirmed_data, "author": "Patient-entered", "document": ident})
            results.append({
                "candidate_id": None,
                "outcome": "confirmed",
                "linked_record_id": rec_id,
                "user_corrected": None,
            })

    if candidates:
        doc_status = "confirmed" if all(c.get("status") == "confirmed" for c in candidates) else "partially_confirmed"
    else:
        doc_status = "confirmed"
    doc["status"] = doc_status
    doc["candidates"] = candidates
    response_body = {"document_id": ident, "document_status": doc_status, "items": results}
    idemp[data.idempotency_key] = {
        "hash": req_hash,
        "response": {"document_id": ident, "document_status": doc_status, "items": [{**r, "outcome": "duplicate"} for r in results]},
    }
    doc["idempotency_keys"] = idemp
    put(db, user["id"], "document", payload(doc), ident)
    audit(db, user["id"], "confirmed_document", "document")
    return response_body


@router.post("/{ident}/retry", status_code=202)
def retry_document(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    doc = owned(db, user["id"], ident, "document")
    reviewable = doc.get("status") in ("failed", "needs_review") or (
        doc.get("status") == "confirmed" and doc.get("report_review_mode") == "narrative")
    if not reviewable or doc.get("idempotency_keys"):
        raise HTTPException(409, "Retry is only available before structured records are confirmed.")
    retries = doc.get("retry_count", 0)
    if retries >= 3:
        raise HTTPException(429, "This document has reached its re-scan limit. Review the extracted text or enter details manually.")
    pending = db.execute("""SELECT count(*) FROM documents d JOIN entries e ON e.id=d.id
                            WHERE e.owner=? AND d.state<>'done'""", (user["id"],)).fetchone()[0]
    if pending >= 5:
        raise HTTPException(429, "Wait for your queued documents to finish.")
    db.execute("UPDATE documents SET state='queued', lease=0 WHERE id=?", (ident,))
    doc["status"] = "queued"
    doc["retry_count"] = retries + 1
    doc.pop("error", None)
    doc.pop("warnings", None)
    put(db, user["id"], "document", payload(doc), ident)
    audit(db, user["id"], "retried", "document")
    return {"id": ident, "status": "queued"}


def run_one():
    with connect() as db:
        lease = now() + 75
        row = db.execute("""SELECT e.*,d.body,d.storage_path FROM documents d JOIN entries e ON e.id=d.id
                            WHERE d.state='queued' OR (d.state='running' AND d.lease<?)
                            ORDER BY e.created LIMIT 1""", (now(),)).fetchone()
        if not row:
            return False
        db.execute("UPDATE documents SET state='running',lease=? WHERE id=?", (lease, row["id"]))
        item = unpack(row)
        if item.get("status") != "running":
            item["status"] = "running"
            put(db, row["owner"], "document", payload(item), row["id"])
    try:
        raw = original_document_bytes(row, row["owner"])
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        info = {"error": "The original document could not be read. Retry extraction when it is available."}
    else:
        info = worker(raw, item["media"], item["type"], "extract")
    with connect() as db:
        changed = db.execute("UPDATE documents SET state='done',lease=0 WHERE id=? AND lease=?", (row["id"], lease))
        if changed.rowcount:
            # Preserve the saved note while sending newly recovered rows through review.
            recovered_rows = item.get("type") == "report" and info.get("candidates")
            if item.get("reviewed_at") and item.get("report_review_mode") == "narrative" and not recovered_rows:
                info.update(report_type=item.get("report_type", "UNKNOWN"), report_review_mode="narrative", candidates=[])
            status = "failed" if "error" in info else "confirmed" if item.get("reviewed_at") and info.get("report_review_mode") == "narrative" and not recovered_rows else "needs_review"
            put(db, row["owner"], "document", {**{k: v for k, v in payload(item).items() if k not in ("error", "pages", "candidates", "eye_findings", "report_type", "report_review_mode", "report_sections", "warnings")}, **info, "status": status}, row["id"])
            audit(db, row["owner"], "extraction_complete", "document")
    return True


def work(stop: threading.Event):
    import logging
    last_cleanup = 0
    while not stop.is_set():
        try:
            if now() - last_cleanup >= 3600:
                with connect() as db:
                    db.execute("DELETE FROM audit WHERE time<?", (now() - 180 * 86400,))
                    db.execute("DELETE FROM sessions WHERE expires<?", (now(),))
                    db.execute("DELETE FROM resets WHERE expires<?", (now(),))
                    db.execute("DELETE FROM limits WHERE expires>0 AND expires<?", (now(),))
                last_cleanup = now()
            if run_one():
                continue
        except Exception:
            logging.getLogger("wellnexa").error("Document worker failed a job")
        stop.wait(2)
