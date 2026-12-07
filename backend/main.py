import io
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.datastructures import MutableHeaders

from . import auth, care, education, email_service, files, food_label, health, reminders, schemas as S, storage
from pydantic import Field

from .store import ON_RENDER, PRODUCTION, ROOT, audit, connect, entries, initialize, now, put, uid

STATIC = ROOT / "frontend" / "dist"
DEMO = not PRODUCTION and os.getenv("WELLNEXA_DEMO") == "1"
DEMO_SOURCE = os.getenv("WELLNEXA_DEMO_SOURCE") if DEMO else None
PUBLIC_URL = os.getenv("WELLNEXA_PUBLIC_URL", "").rstrip("/")
FRONTEND_URL = os.getenv("FRONTEND_URL", "").rstrip("/")
_RAW_ORIGINS = [
    o.strip().rstrip("/")
    for o in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]
ALLOWED_ORIGINS = set(filter(None, [PUBLIC_URL, FRONTEND_URL, *_RAW_ORIGINS]))
if not PRODUCTION:
    ALLOWED_ORIGINS.update({"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:8000", "http://127.0.0.1:8000"})

_has_mail = bool(os.getenv("WELLNEXA_SMTP_HOST") or os.getenv("EMAIL_HOST") or os.getenv("EMAIL_PROVIDER", "").lower() in ("resend", "gmail_smtp", "gmail_vercel"))
if PRODUCTION and (not PUBLIC_URL.startswith("https://") or not FRONTEND_URL.startswith("https://") or not _has_mail):
    raise RuntimeError("Production requires HTTPS API and frontend URLs and transactional email settings.")
if ON_RENDER and not email_service.hosted_mail_configured():
    raise RuntimeError("Render requires a configured Resend API or authenticated Vercel Gmail bridge; direct SMTP is unsupported on Free.")
if PRODUCTION and storage.DOCUMENT_STORAGE not in ("", "postgres", "supabase"):
    raise RuntimeError("Use a supported private document storage mode.")
if PRODUCTION and storage.postgres_only() and storage.SUPABASE_SERVICE_ROLE_KEY:
    raise RuntimeError("PostgreSQL report mode must not have a Supabase service-role key.")
if PRODUCTION and not (storage.postgres_only() or storage.is_configured()):
    raise RuntimeError("Production requires private document storage configuration.")


def _is_allowed_origin(origin: str | None) -> bool:
    if not origin:
        return False
    clean = origin.rstrip("/")
    return clean in ALLOWED_ORIGINS


@asynccontextmanager
async def lifespan(app):
    initialize()
    if PRODUCTION and storage.postgres_only():
        from .store import verify_private_report_database
        verify_private_report_database()
    from .seed import bootstrap
    bootstrap(DEMO)
    stop = threading.Event()
    threads = [threading.Thread(target=work, args=(stop,), daemon=True) for work in (files.work, reminders.work)]
    if not os.getenv("WELLNEXA_NO_WORKER"):
        for thread in threads:
            thread.start()
    yield
    stop.set()
    for thread in threads:
        if thread.is_alive():
            thread.join(timeout=2)


app = FastAPI(title="WellNexa API", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


class Security:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        request_id = uid()
        host = urlsplit(PUBLIC_URL).netloc if PUBLIC_URL else request.url.netloc
        origin = request.headers.get("origin")
        origin_allowed = _is_allowed_origin(origin)
        is_api = request.url.path.startswith("/api/")
        unsafe = request.method in ("POST", "PUT", "PATCH", "DELETE")
        mime = request.headers.get("content-type", "").split(";")[0]
        maximum = 65536
        if mime == "multipart/form-data":
            upload_limits = {"/api/health/documents": files.LIMIT, "/api/health/foods/label": food_label.IMAGE_LIMIT}
            maximum += upload_limits.get(request.url.path, 0)
        started = False

        async def protected_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers.update({
                    "X-Request-ID": request_id,
                    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                    "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
                })
                if origin and origin_allowed:
                    headers["Access-Control-Allow-Origin"] = origin.rstrip("/")
                    headers["Access-Control-Allow-Credentials"] = "true"
                    headers["Vary"] = "Origin"
                if is_api:
                    headers["Cache-Control"] = "no-store"
                if PRODUCTION:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        if request.method == "OPTIONS" and is_api:
            cors_headers = {
                "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization, X-WellNexa-Request",
                "Access-Control-Max-Age": "600",
                "Vary": "Origin",
            }
            if origin and origin_allowed:
                cors_headers["Access-Control-Allow-Origin"] = origin.rstrip("/")
                cors_headers["Access-Control-Allow-Credentials"] = "true"
            await Response(status_code=204, headers=cors_headers)(scope, receive, protected_send)
            return

        response = None
        body = bytearray()
        # Render's internal health probes need not use the public Host header.
        is_probe = request.method in ("GET", "HEAD") and request.url.path in ("/health", "/ready")
        if PRODUCTION and not is_probe and request.headers.get("host", "").lower() != host.lower():
            response = JSONResponse({"detail": "Unknown application host."}, 400)
        elif unsafe and (
            request.headers.get("x-wellnexa-request") != "1"
            or (origin and not origin_allowed and urlsplit(origin).netloc != host)
            or (not origin and request.headers.get("sec-fetch-site") == "cross-site")
        ):
            response = JSONResponse({"detail": "The request origin could not be verified."}, 403)
        elif unsafe:
            size = request.headers.get("content-length")
            if size and (not size.isdecimal() or len(size) > 12 or int(size) > maximum):
                response = JSONResponse({"detail": "The request is too large."}, 413)
            else:
                while True:
                    frame = await receive()
                    if frame["type"] == "http.disconnect":
                        return
                    chunk = frame.get("body", b"")
                    if len(body) + len(chunk) > maximum:
                        response = JSONResponse({"detail": "The request is too large."}, 413)
                        break
                    body.extend(chunk)
                    if not frame.get("more_body"):
                        break
        if response:
            await response(scope, receive, protected_send)
            return
        pending = unsafe

        async def buffered_receive():
            nonlocal pending
            if pending:
                pending = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        try:
            await self.app(scope, buffered_receive, protected_send)
        except Exception:
            logging.getLogger("wellnexa").error("Request failed: %s", request_id)
            if not started:
                await JSONResponse({"detail": "The request could not be completed."}, 500)(scope, receive, protected_send)


app.add_middleware(Security)


@app.exception_handler(RequestValidationError)
async def validation_errors(request, error):
    errors = []
    medicine = request.url.path.startswith("/api/health/medicines")
    for issue in error.errors():
        location = issue["loc"][1:]
        label = ".".join(str(part) for part in location)
        message = issue["msg"].removeprefix("Value error, ")
        if medicine and len(location) == 2 and location[0] == "times" and isinstance(location[1], int):
            label = f"Reminder time {location[1] + 1}"
        errors.append({"field": label, "message": message})
    return JSONResponse({"detail": "Check your entries and try again.", "fields": errors}, 422)


for router in (auth.router, care.router, health.router, files.router, education.router, reminders.router):
    app.include_router(router)
if not PRODUCTION:
    app.include_router(care.admin_router)


@app.get("/health")
def health_check():
    return {"ok": True}


@app.get("/ready")
def readiness():
    """Check database reachability without writing data or exposing connection details."""
    try:
        with connect(write=False) as db:
            db.execute("SELECT 1").fetchone()
    except Exception:
        return JSONResponse({"ok": False}, status_code=503)
    return {"ok": True}


@app.get("/api/status")
def status():
    git_revision = os.getenv("RENDER_GIT_COMMIT", "").lower()
    result = {"ok": True, "demo": DEMO, "source": bool(DEMO_SOURCE and Path(DEMO_SOURCE).is_file())}
    if auth.email_verification_required():
        result["email_verification_required"] = True
    if len(git_revision) == 40 and all(c in "0123456789abcdef" for c in git_revision):
        result["revision"] = git_revision
    return result


@app.get("/api/demo/source")
def download_source():
    if not DEMO_SOURCE or not Path(DEMO_SOURCE).is_file():
        raise HTTPException(404, "Source archive unavailable.")
    return FileResponse(DEMO_SOURCE, media_type="application/zip", filename="WellNexa.zip")


@app.post("/api/demo/{role}")
def demo(role: str, request: Request, response: Response):
    if not DEMO or role not in ("patient", "doctor", "admin"):
        raise HTTPException(404, "Demo access unavailable.")
    auth.rate(request, "synthetic", 36, 600)
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email=? AND role=?",
                          (f"{role}@wellnexa.example", role)).fetchone()
        if not user:
            raise HTTPException(404, "Demo account unavailable.")
        auth.fresh(db, response, user["id"])
        audit(db, user["id"], "synthetic_sign_in", "account")
        return auth.public(user)


def collect(db, user):
    rows = entries(db, user["id"], (*health.HEALTH, "dose_event", "reminder_state"))
    return {"exported_at": now(), "account": auth.public(user), "records": rows,
            "appointments": care.appointments(db, user),
            "consents": [dict(row) for row in db.execute(
                "SELECT id,doctor,category,expires,revoked FROM grants WHERE patient=?", (user["id"],))],
            "access_history": [dict(row) for row in db.execute(
                "SELECT time,actor,action,category FROM audit WHERE subject=? ORDER BY id DESC", (user["id"],))]}


def export_pdf(data):
    from xml.sax.saxutils import escape

    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    result = io.BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("WellNexa health data export", styles["Title"])]
    for key, value in data.items():
        story.append(Paragraph(escape(key.replace("_", " ").title()), styles["Heading2"]))
        items = value if isinstance(value, list) else [value]
        for item in items:
            raw = json.dumps(item, ensure_ascii=False, indent=2) if isinstance(item, dict) else str(item)
            for line in raw.splitlines():
                story.append(Paragraph(escape(line), styles["BodyText"]))
            story.append(Spacer(1, 6))
    SimpleDocTemplate(result, title="WellNexa health data export").build(story)
    return result.getvalue()




class ConsentPreferences(S.Input):
    allow_ai_analysis: bool
    allow_doctor_sharing: bool
    data_retention_days: int | None = Field(None, ge=30, le=3650)


@app.get("/api/health/consent")
def get_consent(user=Depends(care.patient), db=Depends(auth.transaction, scope="function")):
    existing = next(iter(entries(db, user["id"], ["consent_prefs"])), None)
    if not existing:
        return {"allow_ai_analysis": False, "allow_doctor_sharing": True, "data_retention_days": 365}
    return {
        "allow_ai_analysis": bool(existing.get("allow_ai_analysis", False)),
        "allow_doctor_sharing": bool(existing.get("allow_doctor_sharing", True)),
        "data_retention_days": existing.get("data_retention_days", 365),
    }


@app.put("/api/health/consent")
def update_consent(data: ConsentPreferences, user=Depends(care.patient), db=Depends(auth.transaction, scope="function")):
    existing = next(iter(entries(db, user["id"], ["consent_prefs"])), None)
    payload = data.model_dump(mode="json")
    put(db, user["id"], "consent_prefs", payload, existing and existing["id"])
    audit(db, user["id"], "updated_consent", "privacy")
    return payload


@app.get("/api/account/sessions")
def account_sessions(db=Depends(auth.transaction, scope="function"),
                     user=Depends(auth.authorization("patient", "doctor", require_email=False))):
    count = db.execute(
        "SELECT count(*) FROM sessions WHERE user_id=? AND id<>? AND revoked=0 AND expires>?",
        (user["id"], user["session"], now()),
    ).fetchone()[0]
    return {"other_active_sessions": count}


@app.post("/api/account/sessions/revoke-others")
def revoke_other_sessions(db=Depends(auth.transaction, scope="function"),
                          user=Depends(auth.authorization("patient", "doctor", require_email=False))):
    revoked = db.execute(
        "UPDATE sessions SET revoked=1 WHERE user_id=? AND id<>? AND revoked=0 AND expires>?",
        (user["id"], user["session"], now()),
    ).rowcount
    audit(db, user["id"], "revoked_other_sessions", "account")
    return {"revoked": revoked}


@app.get("/api/account/export/{format}")
def export(format: str, user=Depends(care.patient), db=Depends(auth.transaction, scope="function")):
    if format not in ("json", "pdf"):
        raise HTTPException(404, "Choose JSON or PDF.")
    audit(db, user["id"], "exported", "account")
    data = collect(db, user)
    headers = {"Content-Disposition": f'attachment; filename="wellnexa-health.{format}"'}
    if format == "pdf":
        return Response(export_pdf(data), media_type="application/pdf", headers=headers)
    import base64
    docs = db.execute("""SELECT d.id,d.body,d.storage_path FROM documents d JOIN entries e ON e.id=d.id WHERE e.owner=?""", (user["id"],))
    originals = {}
    total = 0
    for row in docs:
        original = files.original_document_bytes(row, user["id"])
        total += len(original)
        if total > 64 * 1024 * 1024:
            raise HTTPException(413, "Export is too large. Download original documents individually.")
        originals[row["id"]] = base64.b64encode(original).decode("ascii")
    data["original_documents_base64"] = originals
    return JSONResponse(data, headers=headers)


@app.delete("/api/account")
def delete_account(data: S.DeleteAccount, response: Response,
                   user=Depends(auth.authorization("patient", require_email=False)),
                   db=Depends(auth.transaction, scope="function")):
    ident = user["id"]
    if DEMO and user["email"] == "patient@wellnexa.example":
        raise HTTPException(409, "Create your own account to test account deletion.")
    if not auth.verify(data.password, user["password"]):
        raise HTTPException(401, "Check your password.")
    audit(db, ident, "deleted_account", "account")
    for row in db.execute("SELECT d.storage_path FROM documents d JOIN entries e ON e.id=d.id WHERE e.owner=? AND d.storage_path IS NOT NULL", (ident,)):
        storage.delete_object(row["storage_path"])
    db.execute("DELETE FROM users WHERE id=?", (ident,))
    response.delete_cookie("wn_access", path="/api")
    response.delete_cookie("wn_refresh", path="/api/auth")
    return {"ok": True}


@app.get("/{path:path}", include_in_schema=False)
async def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "API route unavailable.")
    path_value = (STATIC / path).resolve()
    if path_value.is_relative_to(STATIC.resolve()) and path_value.is_file():
        return FileResponse(path_value)
    if (STATIC / "index.html").exists():
        return FileResponse(STATIC / "index.html")
    return Response("Build the frontend with npm run build.", media_type="text/plain", status_code=503)
