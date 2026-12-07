"""Single-port, synthetic-only college demo. Launch with python -m scripts.hosted_demo."""
import hashlib
import hmac
import os
import re
import subprocess
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs, unquote

import httpx
import uvicorn
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, StreamingResponse

COOKIE = "wn_college_access"
TTL = 8 * 60 * 60
CONFIG_FORBIDDEN = ("DATABASE_URL", "POSTGRES_URL", "SUPABASE_DB_URL", "SUPABASE_URL",
                    "SUPABASE_SERVICE_ROLE_KEY", "WELLNEXA_JWT_KEY", "WELLNEXA_DATA_KEY",
                    "JWT_SECRET_KEY", "RESEND_API_KEY", "GEMINI_API_KEY", "WELLNEXA_ADMIN_PASSWORD")
AUTH = {
    ("GET", "/api/auth/me"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/refresh"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/demo/patient"),
    ("POST", "/api/demo/doctor"),
    ("GET", "/api/demo/clinicians"),
}
HOP = {"connection", "keep-alive", "proxy-connection", "proxy-authenticate", "proxy-authorization",
       "te", "trailer", "transfer-encoding", "upgrade"}
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>WellNexa college demo</title>
</head><body><main><h1>WellNexa college demo</h1>
<p>Classroom simulation only. Use synthetic files and values. Anyone with the demo code can access
the shared test accounts. Do not enter real patient, clinician, or account information.</p>
<form method="post" action="/demo-access"><label>Demo access code
<input type="password" name="code" maxlength="128" autocomplete="off" required></label>
<button>Open classroom workspace</button></form></main></body></html>"""


def _headers():
    return {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
            "X-Robots-Tag": "noindex, nofollow", "X-Frame-Options": "DENY"}


class DemoGateway:
    def __init__(self, api, *, code, origin, web_port, lifespan=None, secure=True):
        self.api, self.origin, self.host, self.secure = api, origin, origin.split("://", 1)[1], secure
        self.digest = hashlib.sha256(code.encode()).digest()
        self.key = hmac.digest(self.digest, b"wellnexa-college-auth-v1", "sha256")
        self.fail_stamp, self.failures = 0, 0
        self.web = httpx.AsyncClient(base_url=f"http://127.0.0.1:{web_port}", trust_env=False, timeout=15)
        self.lifespan = lifespan

    def _token(self):
        exp = str(int(time.time()) + TTL)
        return exp + "." + hmac.new(self.key, exp.encode(), "sha256").hexdigest()

    def _valid(self, cookie):
        exp, sep, signature = (cookie or "").partition(".")
        if not sep or not re.fullmatch(r"[0-9]{10}", exp) or not re.fullmatch(r"[a-f0-9]{64}", signature):
            return False
        return (int(time.time()) <= int(exp) <= int(time.time()) + TTL
                and hmac.compare_digest(hmac.new(self.key, exp.encode(), "sha256").hexdigest(), signature))

    async def _admit(self, req):
        form_headers = {**_headers(), "Referrer-Policy": "same-origin", "Content-Security-Policy": "default-src 'none'; form-action 'self'; frame-ancestors 'none'"}
        if req.method in ("GET", "HEAD"):
            return HTMLResponse(PAGE, headers=form_headers)
        if req.method != "POST":
            return PlainTextResponse("Not found", 404, headers=form_headers)
        if req.headers.get("origin") != self.origin or req.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
            return PlainTextResponse("Invalid request", 403, headers=form_headers)
        stamp = int(time.monotonic())
        if stamp - self.fail_stamp > 300:
            self.fail_stamp, self.failures = stamp, 0
        if self.failures >= 20:
            return PlainTextResponse("Too many attempts. Wait five minutes.", 429, headers=form_headers)
        payload = bytearray()
        async for chunk in req.stream():
            payload.extend(chunk)
            if len(payload) > 2048:
                return PlainTextResponse("Invalid request", 413, headers=form_headers)
        try:
            submitted = parse_qs(payload.decode("utf-8"), max_num_fields=1).get("code", [""])[0]
        except (ValueError, UnicodeError):
            return PlainTextResponse("Invalid request", 400, headers=form_headers)
        if not hmac.compare_digest(hashlib.sha256(submitted.encode()).digest(), self.digest):
            self.failures += 1
            return HTMLResponse(PAGE + "<p>That code did not match.</p>", 401, headers=form_headers)
        response = RedirectResponse("/workspace", 303, headers=form_headers)
        response.set_cookie(COOKIE, self._token(), max_age=TTL, httponly=True, secure=self.secure, samesite="strict", path="/")
        return response

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            if self.lifespan is not None:
                async with self.lifespan():
                    await self.api(scope, receive, send)
            else:
                await self.api(scope, receive, send)
            await self.web.aclose()
            return
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        req = Request(scope, receive=receive)
        path, method = req.url.path, req.method
        async def reply(response):
            await response(scope, receive, send)

        if path in {"/ready", "/health"} and method in {"GET", "HEAD"}:
            # Render health probes need not present the external host header.
            if path == "/ready":
                try:
                    ready = await self.web.head("/workspace", timeout=2)
                    if ready.status_code != 200:
                        await reply(PlainTextResponse("Demo frontend is warming up", 503, headers=_headers()))
                        return
                except httpx.HTTPError:
                    await reply(PlainTextResponse("Demo frontend is warming up", 503, headers=_headers()))
                    return
            await self.api(scope, receive, send)
            return
        if req.headers.get("host", "").lower() != self.host:
            await reply(PlainTextResponse("Unknown demo host", 400, headers=_headers()))
            return
        if path == "/demo-access":
            await reply(await self._admit(req))
            return
        if not self._valid(req.cookies.get(COOKIE, "")):
            response = (PlainTextResponse("Classroom access required", 401, headers=_headers())
                        if path.startswith("/api/") else RedirectResponse("/demo-access", 303, headers=_headers()))
            await reply(response)
            return
        if path.startswith("/api/"):
            if ((path.startswith(("/api/auth/", "/api/demo/")) and (method, path) not in AUTH)
                    or path == "/api/admin" or path.startswith(("/api/admin/", "/api/internal/"))
                    or (method == "DELETE" and path.rstrip("/") == "/api/account")):
                await reply(PlainTextResponse("Unavailable in the classroom demo", 404, headers=_headers()))
                return
            if method in {"POST", "PUT", "PATCH", "DELETE"} and req.headers.get("origin") != self.origin:
                await reply(PlainTextResponse("Invalid demo request origin", 403, headers=_headers()))
                return
            await self.api(scope, receive, send)
            return
        if method not in {"GET", "HEAD"}:
            await reply(PlainTextResponse("Not found", 404, headers=_headers()))
            return
        if path == "/":
            await reply(RedirectResponse("/workspace", 303, headers=_headers()))
            return
        # Only request pages/assets from one fixed loopback Next process.
        # Building a full URL from that origin fixes authority even for '//'.
        raw = scope.get("raw_path", path.encode()).decode("ascii", "replace")
        if raw.startswith("//") or "\\" in unquote(raw) or any(part in {".", ".."} for part in path.split("/")):
            await reply(PlainTextResponse("Not found", 404, headers=_headers()))
            return
        upstream_headers = {key: value for key, value in req.headers.items()
                            if key in {"accept", "accept-language", "rsc", "next-router-state-tree", "next-router-prefetch", "next-url"}}
        try:
            request = self.web.build_request(method, str(self.web.base_url).rstrip("/") + raw, headers=upstream_headers)
            request.url = request.url.copy_with(query=scope["query_string"])
            result = await self.web.send(request, stream=True)
        except httpx.HTTPError:
            await reply(PlainTextResponse("Demo workspace is warming up. Refresh shortly.", 503, headers=_headers()))
            return
        location = result.headers.get("location")
        if location:
            clean_location = unquote(location)
            if not clean_location.startswith("/") or clean_location.startswith("//") or "\\" in clean_location:
                await result.aclose()
                await reply(PlainTextResponse("Unavailable redirect", 502, headers=_headers()))
                return
        headers = {key: value for key, value in result.headers.items()
                   if key.lower() not in HOP | {"set-cookie", "cache-control"}}
        headers.update(_headers())

        async def body():
            try:
                async for chunk in result.aiter_raw():
                    yield chunk
            finally:
                await result.aclose()
        await reply(StreamingResponse(body(), status_code=result.status_code, headers=headers))


def main():
    code = os.environ.get("WELLNEXA_DEMO_ACCESS_CODE", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{24,128}", code):
        raise SystemExit("Set a random WELLNEXA_DEMO_ACCESS_CODE (at least 24 URL-safe characters).")
    present = [name for name in CONFIG_FORBIDDEN if os.environ.get(name)]
    if present:
        raise SystemExit("Real-app environment settings are forbidden in the college demo: " + ", ".join(present))
    loopback = os.getenv("WELLNEXA_DEMO_LOOPBACK") == "1"
    port = int(os.getenv("PORT", "8000"))
    web_port = int(os.getenv("WELLNEXA_DEMO_NEXT_PORT", "8081"))
    if port == web_port or not (1024 <= port <= 65535 and 1024 <= web_port <= 65535):
        raise SystemExit("Use separate unprivileged HTTP and internal Next ports.")
    if loopback:
        if os.getenv("RENDER"):
            raise SystemExit("Plain HTTP loopback mode is not allowed on Render.")
        origin, bind = f"http://127.0.0.1:{port}", "127.0.0.1"
    else:
        host = (os.getenv("RENDER_EXTERNAL_HOSTNAME") or os.getenv("WELLNEXA_DEMO_HOST", "")).lower()
        if not re.fullmatch(r"[a-z0-9-]{1,63}\.onrender\.com", host):
            raise SystemExit("Set the dedicated demo's Render hostname.")
        origin, bind = "https://" + host, "0.0.0.0"
    base_env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE") if key in os.environ}
    revision = os.environ.get("RENDER_GIT_COMMIT", "").lower()
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="wellnexa-college-", dir="/tmp") as state:
        os.environ.clear()
        os.environ.update(base_env, WELLNEXA_LOCAL_LAUNCH="1", WELLNEXA_DEMO="1", WELLNEXA_ISOLATED_HOSTED_DEMO="1",
                          WELLNEXA_STATE=state, WELLNEXA_PUBLIC_URL=origin, FRONTEND_URL=origin,
                          ALLOWED_ORIGINS=origin, ENVIRONMENT="local" if loopback else "college-demo",
                          WELLNEXA_OCR_LANG="eng", OMP_THREAD_LIMIT="1", HOME=state,
                          **({"RENDER_GIT_COMMIT": revision} if re.fullmatch(r"[a-f0-9]{40}", revision) else {}))
        from backend.main import app

        @asynccontextmanager
        async def next_lifespan():
            web_env = dict(base_env, HOME=state, NODE_ENV="production", NEXT_TELEMETRY_DISABLED="1",
                           NODE_OPTIONS="--max-old-space-size=192")
            web = subprocess.Popen(["node", "node_modules/next/dist/bin/next", "start", "frontend",
                                    "-H", "127.0.0.1", "-p", str(web_port)], cwd=root, env=web_env)
            try:
                yield
            finally:
                if web.poll() is None:
                    web.terminate()
                    try:
                        web.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        web.kill()
                        web.wait()

        gateway = DemoGateway(app, code=code, origin=origin, web_port=web_port, lifespan=next_lifespan, secure=not loopback)
        uvicorn.run(gateway, host=bind, port=port, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
