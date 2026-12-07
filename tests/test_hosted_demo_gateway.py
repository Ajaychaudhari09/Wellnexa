import httpx
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from scripts.hosted_demo import COOKIE, DemoGateway

CODE = "TestOnlySyntheticAccessCode27"
ORIGIN = "https://wellnexa-classroom-test.onrender.com"


def test_hosted_gate_allows_only_classroom_auth_actions_after_unlock():
    seen = []

    async def api(scope, receive, send):
        if scope["type"] == "http":
            seen.append(scope["path"])
            await PlainTextResponse("Synthetic API")(scope, receive, send)
        elif scope["type"] == "lifespan":
            await receive()
            await send({"type": "lifespan.startup.complete"})
            await receive()
            await send({"type": "lifespan.shutdown.complete"})

    gateway = DemoGateway(api, code=CODE, origin=ORIGIN, web_port=12346)

    with TestClient(gateway, base_url=ORIGIN, follow_redirects=False) as client:
        assert client.get("/workspace").headers["location"] == "/demo-access"
        assert client.get("/demo-access").headers["referrer-policy"] == "same-origin"
        assert client.get("/api/status").status_code == 401
        assert client.get("/api/demo/clinicians").status_code == 401
        assert client.post("/api/auth/register", headers={"Origin": ORIGIN}).status_code == 401
        assert client.post("/demo-access", headers={"Origin": "https://wrong.example"}, data={"code": CODE}).status_code == 403
        assert client.post("/demo-access", headers={"Origin": ORIGIN}, data={"code": "no"}).status_code == 401
        assert not seen
        admitted = client.post("/demo-access", headers={"Origin": ORIGIN}, data={"code": CODE})
        assert admitted.status_code == 303
        assert all(part in admitted.headers["set-cookie"] for part in ("Secure", "HttpOnly", "SameSite=strict"))
        assert client.get("/api/status").status_code == 200
        assert client.get("/api/demo/clinicians").status_code == 200
        assert client.post("/api/demo/patient", headers={"Origin": ORIGIN}).status_code == 200
        assert client.post("/api/demo/doctor", headers={"Origin": ORIGIN}).status_code == 200
        assert client.post("/api/demo/patient").status_code == 403
        for path in ("/api/auth/register", "/api/auth/login"):
            assert client.post(path, headers={"Origin": ORIGIN}).status_code == 200
            assert client.post(path, headers={"Origin": "https://wrong.example"}).status_code == 403
        for path in ("/api/demo/admin", "/api/auth/forgot", "/api/auth/reset-password", "/api/auth/verify-email/request", "/api/internal/account-mail"):
            assert client.post(path, headers={"Origin": ORIGIN}).status_code == 404
        assert client.get("/api/admin/users").status_code == 404
        assert client.delete("/api/account", headers={"Origin": ORIGIN}).status_code == 404
        assert seen == ["/api/status", "/api/demo/clinicians", "/api/demo/patient", "/api/demo/doctor", "/api/auth/register", "/api/auth/login"]
        client.cookies.set(COOKIE, "1234567890.invalid")
        # Use a fresh client to avoid ambiguous domain cookies.
        forged = TestClient(gateway, base_url=ORIGIN, cookies={COOKIE: "1234567890.invalid"})
        assert forged.get("/api/status").status_code == 401


def test_ready_requires_next_and_gateway_rejects_external_location():
    async def api(scope, receive, send):
        await PlainTextResponse("Healthy backend")(scope, receive, send)

    gateway = DemoGateway(api, code=CODE, origin=ORIGIN, web_port=12346)
    transport = httpx.MockTransport(
        lambda req: httpx.Response(503) if req.method == "HEAD" else httpx.Response(302, headers={"Location": "https://outside.example"})
    )
    gateway.web = httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:12346")
    client = TestClient(gateway, base_url=ORIGIN, follow_redirects=False, cookies={COOKIE: gateway._token()})
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503
    assert client.get("/workspace").status_code == 502
