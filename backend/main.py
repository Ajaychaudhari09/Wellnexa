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

from . import auth, care, education, files, health, schemas as S
from pydantic import Field

from .store import PRODUCTION, ROOT, audit, connect, entries, initialize, now, open_bytes, put, uid

STATIC = ROOT / "frontend" / "dist"
DEMO = not PRODUCTION and os.getenv("WELLNEXA_DEMO") == "1"
DEMO_SOURCE = os.getenv("WELLNEXA_DEMO_SOURCE") if DEMO else None
PUBLIC_URL = os.getenv("WELLNEXA_PUBLIC_URL", "").rstrip("/")
if PRODUCTION and (not PUBLIC_URL.startswith("https://") or not os.getenv("WELLNEXA_SMTP_HOST")):
    raise RuntimeError("Production requires an HTTPS public URL and SMTP settings.")


@asynccontextmanager
async def lifespan(app):
    initialize()
    from .seed import bootstrap
    bootstrap(DEMO)
    stop = threading.Event()
    thread = threading.Thread(target=files.work, args=(stop,), daemon=True)
    if not os.getenv("WELLNEXA_NO_WORKER"):
        thread.start()
    yield
    stop.set()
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
        is_api = request.url.path.startswith("/api/")
        unsafe = request.method in ("POST", "PUT", "PATCH", "DELETE")
        mime = request.headers.get("content-type", "").split(";")[0]
        maximum = files.LIMIT + 65536 if request.url.path == "/api/health/documents" and mime == "multipart/form-data" else 65536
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
                if is_api:
                    headers["Cache-Control"] = "no-store"
                if PRODUCTION:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        response = None
        body = bytearray()
        if PRODUCTION and request.headers.get("host", "") != host:
            response = JSONResponse({"detail": "Unknown application host."}, 400)
        elif unsafe and (request.headers.get("x-wellnexa-request") != "1" or request.headers.get("sec-fetch-site") == "cross-site" or
                         (origin and (urlsplit(origin).netloc != host or (PRODUCTION and origin != PUBLIC_URL)))):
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
    errors = [{"field": ".".join(str(part) for part in issue["loc"][1:]), "message": issue["msg"]}
              for issue in error.errors()]
    return JSONResponse({"detail": "Check the highlighted fields and try again.", "fields": errors}, 422)


for router in (auth.router, care.router, health.router, files.router, education.router):
    app.include_router(router)


@app.get("/api/status")
def status():
    return {"ok": True, "demo": DEMO, "source": bool(DEMO_SOURCE and Path(DEMO_SOURCE).is_file())}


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
    docs = db.execute("""SELECT d.id,d.body FROM documents d JOIN entries e ON e.id=d.id WHERE e.owner=?""", (user["id"],))
    data["original_documents_base64"] = {row["id"]: base64.b64encode(open_bytes(row["body"], f'file:{user["id"]}:{row["id"]}')).decode()
                                         for row in docs}
    return JSONResponse(data, headers=headers)


@app.delete("/api/account")
def delete_account(data: S.DeleteAccount, response: Response, user=Depends(care.patient), db=Depends(auth.transaction, scope="function")):
    ident = user["id"]
    if DEMO and user["email"] == "patient@wellnexa.example":
        raise HTTPException(409, "Create your own account to test account deletion.")
    if not auth.verify(data.password, user["password"]):
        raise HTTPException(401, "Check your password.")
    audit(db, ident, "deleted_account", "account")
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
