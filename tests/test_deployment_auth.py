from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import email_service, storage
from backend.main import app
from backend.store import connect, initialize

HEAD = {"X-WellNexa-Request": "1"}
PASS = "Magnolia-lantern-2049!"


@pytest.fixture(autouse=True)
def clean_db():
    initialize()
    with connect() as db:
        existing = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        db.execute("DELETE FROM limits WHERE key <> 'seed:knowledge'")
    yield
    with connect() as db:
        db.execute("DELETE FROM limits WHERE key <> 'seed:knowledge'")
        cur = {r["id"] for r in db.execute("SELECT id FROM users").fetchall()}
        for u in cur - existing:
            db.execute("DELETE FROM users WHERE id=?", (u,))


def test_health_and_cors_preflight(monkeypatch):
    from backend import main
    monkeypatch.setattr(main, "ALLOWED_ORIGINS", {"https://wellnexa-preview.vercel.app"})
    c = TestClient(app)
    r = c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}

    opt = c.options(
        "/api/auth/login",
        headers={
            "Origin": "https://wellnexa-preview.vercel.app",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert opt.status_code == 204
    assert opt.headers.get("access-control-allow-origin") == "https://wellnexa-preview.vercel.app"
    assert opt.headers.get("access-control-allow-credentials") == "true"
    unknown = c.options("/api/auth/login", headers={
        "Origin": "https://unlisted-preview.vercel.app",
        "Access-Control-Request-Method": "POST",
    })
    assert "access-control-allow-origin" not in unknown.headers

    bad = c.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": PASS},
        headers={**HEAD, "Origin": "https://evil.example.com"},
    )
    assert bad.status_code == 403


def test_bearer_token_and_refresh_flow():
    tok = uuid4().hex[:9]
    email = f"{tok}@demo.example"
    c = TestClient(app, headers=HEAD)
    reg = c.post("/api/auth/register", json={"name": f"Pat {tok}", "email": email, "password": PASS, "role": "patient"})
    assert reg.status_code == 201
    access_token = reg.json()["access_token"]
    assert access_token

    # Use Bearer token in a fresh client without cookies
    bearer_client = TestClient(app, headers={**HEAD, "Authorization": f"Bearer {access_token}"})
    me = bearer_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == email

    ref = c.post("/api/auth/refresh")
    assert ref.status_code == 200
    assert ref.json()["access_token"]


def test_forgot_password_otp_full_flow():
    tok = uuid4().hex[:9]
    email = f"{tok}@demo.example"
    c = TestClient(app, headers=HEAD)
    reg = c.post("/api/auth/register", json={"name": f"Otp {tok}", "email": email, "password": PASS, "role": "patient"})
    assert reg.status_code == 201

    captured = {}

    def fake_send(to_email, otp):
        captured["to"] = to_email
        captured["otp"] = otp
        return True

    with patch("backend.email_service.send_password_reset_otp", side_effect=fake_send):
        r1 = c.post("/api/auth/forgot-password", json={"email": email})
        assert r1.status_code == 200
        assert captured["to"] == email
        assert len(captured["otp"]) == 6 and captured["otp"].isdigit()

        # Non-existent email returns same generic 200 OK
        r_unknown = c.post("/api/auth/forgot-password", json={"email": f"missing-{tok}@demo.example"})
        assert r_unknown.status_code == 200
        assert r_unknown.json() == r1.json()

    # Wrong OTP increments attempts
    wrong = c.post("/api/auth/verify-otp", json={"email": email, "otp": "000000" if captured["otp"] != "000000" else "111111"})
    assert wrong.status_code == 400
    with connect(write=False) as db:
        row = db.execute("SELECT attempts, used, otp_hash FROM password_reset_otps WHERE email=? ORDER BY created_at DESC LIMIT 1", (email,)).fetchone()
        assert row["attempts"] == 1
        assert row["used"] == 0
        assert row["otp_hash"] != captured["otp"]

    # Valid OTP returns reset_token
    ok = c.post("/api/auth/verify-otp", json={"email": email, "otp": captured["otp"]})
    assert ok.status_code == 200
    reset_token = ok.json()["reset_token"]

    # Reset password updates password, marks OTP used, revokes old session
    new_pass = "Cedar-summit-2049!"
    res = c.post("/api/auth/reset-password", json={"reset_token": reset_token, "new_password": new_pass})
    assert res.status_code == 200

    # Old session is revoked
    assert c.get("/api/auth/me").status_code == 401
    # Reusing reset_token fails
    assert c.post("/api/auth/reset-password", json={"reset_token": reset_token, "new_password": new_pass}).status_code == 400
    # Login with new password succeeds
    assert c.post("/api/auth/login", json={"email": email, "password": new_pass}).status_code == 200


def test_email_service_resend_and_gmail_alias(monkeypatch):
    assert email_service._gmail_alias("ajay@gmail.com") == "ajay+wellnexa@gmail.com"
    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    with patch("backend.email_service.httpx.post", return_value=mock_resp) as post_mock:
        assert email_service.send_password_reset_otp("user@example.com", "123456") is True
        assert post_mock.called


def test_storage_object_path_is_per_user():
    p = storage.object_path("user123", "doc456", "../../etc/passwd.pdf")
    assert p.startswith("user123/doc456_")
    assert ".." not in p


def test_logout_revokes_authenticated_session_without_refresh_cookie():
    email = f"logout-{uuid4().hex[:12]}@demo.example"
    browser = TestClient(app, headers=HEAD)
    registration = browser.post("/api/auth/register", json={
        "name": "Synthetic patient", "email": email, "password": PASS, "role": "patient",
    })
    assert registration.status_code == 201
    token = registration.json()["access_token"]
    bearer = TestClient(app, headers={**HEAD, "Authorization": f"Bearer {token}"})
    assert bearer.get("/api/auth/me").status_code == 200
    assert bearer.post("/api/auth/logout").status_code == 200
    assert bearer.get("/api/auth/me").status_code == 401
    assert browser.post("/api/auth/refresh").status_code == 401


def test_readiness_is_noisy_only_in_status_not_response_details(monkeypatch):
    from backend import main
    client = TestClient(app)
    assert client.get("/ready").json() == {"ok": True}

    def unavailable(**_):
        raise RuntimeError("internal diagnostic should not be disclosed")

    monkeypatch.setattr(main, "database_ping", unavailable)
    result = client.get("/ready")
    assert result.status_code == 503
    assert result.json() == {"ok": False}


def test_status_only_exposes_a_well_formed_build_revision(monkeypatch):
    client = TestClient(app)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "b" * 40)
    assert client.get("/api/status").json()["revision"] == "b" * 40
    monkeypatch.setenv("RENDER_GIT_COMMIT", "invalid-provider-value")
    assert "revision" not in client.get("/api/status").json()


def test_signed_out_session_probe_skips_database_without_breaking_refresh(monkeypatch):
    from backend import auth

    client = TestClient(app, headers=HEAD)
    response = client.post("/api/auth/register", json={
        "name": "Synthetic Session Test", "email": f"session-{uuid4().hex}@example.invalid",
        "password": PASS, "role": "patient",
    })
    assert response.status_code == 201
    client.cookies.delete("wn_access", path="/api")

    def no_database(*_args, **_kwargs):
        raise AssertionError("A sessionless request must not wait on the database")

    with monkeypatch.context() as isolated:
        isolated.setattr(auth, "connect", no_database)
        guest = TestClient(app, headers=HEAD)
        check = guest.get("/api/auth/me")
        assert check.status_code == 401 and check.headers["X-WellNexa-Refresh"] == "none"
        startup = guest.get("/api/auth/me?startup=1")
        assert startup.status_code == 200 and startup.json() == {"signed_out": True}
        assert guest.post("/api/auth/refresh").status_code == 401
        recoverable = client.get("/api/auth/me")
        assert recoverable.status_code == 401 and "X-WellNexa-Refresh" not in recoverable.headers
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_startup_mode_is_attested_only_by_normal_production(monkeypatch):
    from backend import main as server

    client = TestClient(app, headers=HEAD)
    for production, demo in [(False, False), (False, True), (True, False)]:
        monkeypatch.setattr(server, "PRODUCTION", production)
        monkeypatch.setattr(server, "DEMO", demo)
        result = client.get("/api/auth/me")
        assert result.status_code == 401
        expected = "normal" if production and not demo else None
        assert result.headers.get("X-WellNexa-Workspace-Mode") == expected
        assert result.headers.get("Cache-Control") == "no-store"
