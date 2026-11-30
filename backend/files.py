import json
import os
import re
import subprocess
import sys
import threading
from pathlib import PurePath
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response

from .auth import attempt, authenticate, transaction
from .care import patient
from .health import owned, payload
from .store import audit, connect, entries, now, open_bytes, put, seal_bytes, uid, unpack

router = APIRouter(prefix="/api/health/documents", tags=["Documents"])
LIMIT = 10 * 1024 * 1024


def worker(raw, media, category, action):
    allowed = ("PATH", "LANG", "LC_ALL", "TESSDATA_PREFIX", "WELLNEXA_OCR_LANG", "SYSTEMROOT")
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
        return user


@router.post("", status_code=202)
def upload(file: UploadFile = File(), category: Literal["report", "prescription"] = Form(...), user=Depends(upload_user)):
    # Release the auth transaction before document validation to avoid blocking other requests.
    ident = user["id"]
    if file.size is not None and file.size > LIMIT:
        raise HTTPException(413, "Upload a document of 10 MB or less.")
    raw = file.file.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise HTTPException(413, "Upload a document of 10 MB or less.")
    signatures = ((b"%PDF-", "application/pdf"), (b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"))
    media = next((kind for signature, kind in signatures if raw.startswith(signature)), None)
    if not media:
        raise HTTPException(415, "Upload a valid PDF, JPEG or PNG.")
    with connect() as db:
        allowed = attempt(db, f"upload:{ident}", 12, 3600)
    if not allowed:
        raise HTTPException(429, "Document limit reached. Try again later.")
    result = worker(raw, media, category, "validate")
    if result.get("error"):
        raise HTTPException(422, result["error"])
    name = PurePath((file.filename or "").replace("\\", "/")).name
    name = re.sub(r"[^\w .()\-]", "_", name)[:150].strip(". ") or "Medical document"
    document_id = uid()
    with connect() as db:
        if not db.execute("""SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id
                             WHERE s.id=? AND s.user_id=? AND s.revoked=0 AND s.expires>? AND u.role='patient'""",
                          (user["session"], ident, now())).fetchone():
            raise HTTPException(401, "Sign in again to upload this document.")
        pending = db.execute("""SELECT count(*) FROM documents d JOIN entries e ON e.id=d.id
                                WHERE e.owner=? AND d.state<>'done'""", (ident,)).fetchone()[0]
        if pending >= 5:
            raise HTTPException(429, "Wait for your queued documents to finish.")
        put(db, ident, "document", {"name": name, "media": media, "type": category, "status": "queued"}, document_id)
        db.execute("INSERT INTO documents(id,body,state) VALUES(?,?,'queued')",
                   (document_id, seal_bytes(raw, f"file:{ident}:{document_id}")))
        audit(db, ident, "uploaded", "document")
    return {"id": document_id, "status": "queued"}


@router.get("")
def list_documents(db=Depends(transaction, scope="function"), user=Depends(patient)):
    audit(db, user["id"], "viewed", "documents")
    return [{key: value for key, value in item.items() if key not in ("pages", "candidates")} for item in entries(db, user["id"], ["document"])]


@router.get("/{ident}")
def read_document(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    item = owned(db, user["id"], ident, "document")
    audit(db, user["id"], "viewed", "document")
    return item


@router.get("/{ident}/download")
def download(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    doc = owned(db, user["id"], ident, "document")
    value = db.execute("SELECT body FROM documents WHERE id=?", (ident,)).fetchone()
    if not value:
        raise HTTPException(404, "Document unavailable.")
    audit(db, user["id"], "downloaded", "document")
    extension = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg"}[doc["media"]]
    return Response(open_bytes(value["body"], f'file:{user["id"]}:{ident}'), media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="wellnexa-document.{extension}"'})


def run_one():
    with connect() as db:
        lease = now() + 75
        row = db.execute("""SELECT e.*,d.body FROM documents d JOIN entries e ON e.id=d.id
                            WHERE d.state='queued' OR (d.state='running' AND d.lease<?)
                            ORDER BY e.created LIMIT 1""", (now(),)).fetchone()
        if not row:
            return False
        db.execute("UPDATE documents SET state='running',lease=? WHERE id=?", (lease, row["id"]))
        item = unpack(row)
    raw = open_bytes(row["body"], f'file:{row["owner"]}:{row["id"]}')
    info = worker(raw, item["media"], item["type"], "extract")
    with connect() as db:
        changed = db.execute("UPDATE documents SET state='done',lease=0 WHERE id=? AND lease=?", (row["id"], lease))
        if changed.rowcount:
            put(db, row["owner"], "document", {**payload(item), **info, "status": "failed" if "error" in info else "needs_review"}, row["id"])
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
