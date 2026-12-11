from uuid import uuid4

import pyotp
from fastapi.testclient import TestClient

from backend import auth, store
from backend.main import app
from backend.store import connect, seal

HEAD = {"X-WellNexa-Request": "1"}
PASSWORD = "Local-fixture-waterfall-2845!"


def browser(suffix=31):
    return TestClient(app, headers=HEAD, client=(f"127.0.0.{suffix}", 50111))


def patient(client):
    email = uuid4().hex + "@fixture.example"
    result = client.post("/api/auth/register", json={"name": "Synthetic Local Patient", "email": email,
                         "password": PASSWORD, "role": "patient"})
    assert result.status_code == 201, result.text
    return result.json()


def admin(client, enroll=True):
    email = uuid4().hex + "@fixture.example"
    secret = pyotp.random_base32()
    with connect() as db:
        ident = auth.create_user(db, name="Synthetic Local Operator", email=email,
                                 password=PASSWORD, role="admin", verified=True)
        if enroll:
            db.execute("UPDATE users SET totp=? WHERE id=?", (seal(secret, f"totp:{ident}"), ident))
    params = {"email": email, "password": PASSWORD}
    if enroll:
        challenge = client.post("/api/auth/login", json=params)
        assert challenge.status_code == 401 and challenge.json()["mfa_required"] is True
        params["code"] = pyotp.TOTP(secret).now()
    assert client.post("/api/auth/login", json=params).status_code == 200
    return ident


def test_admin_deactivates_and_restores_account_without_restoring_sessions_then_deletes():
    with browser() as admin_client, browser(32) as user_client, browser(33) as other_browser:
        actor = admin(admin_client)
        account = patient(user_client)
        ident = account["id"]
        path = f"/api/admin/users/{ident}"
        self_path = f"/api/admin/users/{actor}"
        assert admin_client.get("/api/status").json()["local_admin"] is True
        assert user_client.get("/api/admin/users").status_code == 403
        assert admin_client.get("/api/health/workspace").status_code == 403
        assert admin_client.patch(self_path + "/access", json={"active": False}).status_code == 409
        assert admin_client.request("DELETE", path, json={"confirmation": "DELETE ACCOUNT"}).status_code == 409
        assert other_browser.post("/api/auth/login", json={"email": account["email"], "password": PASSWORD}).status_code == 200
        access_old = account["access_token"]
        before_lifecycle = admin_client.get("/api/admin/account-activity").json()
        assert admin_client.patch(path + "/access", json={"active": False}).status_code == 200
        now_inactive = admin_client.get("/api/admin/account-activity").json()
        assert now_inactive["inactive_accounts"] == before_lifecycle["inactive_accounts"] + 1
        assert admin_client.patch(path + "/access", json={"active": "yes"}).status_code == 422
        assert user_client.get("/api/auth/me").status_code == 401
        assert user_client.get("/api/auth/me", headers={"Authorization": "Bearer " + access_old}).status_code == 401
        assert user_client.post("/api/auth/refresh").status_code == 401
        assert other_browser.get("/api/health/workspace").status_code == 401
        assert other_browser.post("/api/auth/login", json={"email": account["email"], "password": PASSWORD}).status_code == 401
        assert admin_client.patch(path + "/access", json={"active": True}).status_code == 200
        assert user_client.get("/api/auth/me", headers={"Authorization": "Bearer " + access_old}).status_code == 401
        assert user_client.post("/api/auth/refresh").status_code == 401
        assert user_client.post("/api/auth/login", json={"email": account["email"], "password": PASSWORD}).status_code == 200
        assert admin_client.post(path + "/revoke-sessions").json()["revoked"] == 1
        assert user_client.post("/api/auth/refresh").status_code == 401
        assert admin_client.patch(path + "/access", json={"active": False}).status_code == 200
        assert admin_client.request("DELETE", path, json={"confirmation": "delete account"}).status_code == 409
        assert admin_client.request("DELETE", path, json={"confirmation": "DELETE ACCOUNT"}).status_code == 200
        assert all(row["id"] != ident for row in admin_client.get("/api/admin/users").json())
        logs = admin_client.get("/api/admin/audit").json()
        assert {"account_deactivated", "account_reenabled", "revoked_sessions", "deleted_local_account"} <= {row["action"] for row in logs}
        assert all(row["subject"] != ident for row in logs)  # deletion anonymizes subject IDs


def test_quota_really_enforced_and_operations_only_return_aggregates():
    with browser(41) as staff, browser(42) as patient_client, browser(43) as other_patient:
        admin(staff)
        user = patient(patient_client)
        patient(other_patient)
        route = f"/api/admin/users/{user['id']}/limits"
        assert staff.patch(route, json={"nexa_limit": 0}).status_code == 422
        assert staff.patch(route, json={"nexa_limit": 21}).status_code == 422
        assert staff.patch(route, json={"nexa_limit": 1}).status_code == 200
        assert patient_client.patch(route, json={"nexa_limit": None}).status_code == 403
        baseline = staff.get("/api/admin/operations").json()
        marker = "What are general benefits of good sleep habits?"
        answer = {"question": marker}
        assert patient_client.post("/api/education/chat", json=answer).status_code == 200
        assert patient_client.post("/api/education/chat", json=answer).status_code == 429
        assert other_patient.post("/api/education/chat", json=answer).status_code == 200
        after = staff.get("/api/admin/operations")
        assert after.json()["activity"]["nexa_questions"] == baseline["activity"]["nexa_questions"] + 2
        assert marker not in after.text and user["email"] not in after.text
        assert staff.patch(route, json={"nexa_limit": None}).status_code == 200
        assert patient_client.post("/api/education/chat", json=answer).status_code == 200
        listed = next(row for row in staff.get("/api/admin/users").json() if row["id"] == user["id"])
        assert listed["active"] is True and listed["nexa_limit"] is None
        assert listed["usage"]["sign_ins"] == 0  # registration did not count as a sign-in
        assert listed["usage"]["nexa_questions"] == 2
        assert isinstance(listed["usage"]["last_active"], int)
        assert marker not in staff.get("/api/admin/users").text
        assert all(row["kind"] != store.OPERATOR_POLICY for row in patient_client.get("/api/health/workspace").json()["rows"])


def test_admin_routes_deny_remote_clients_unenrolled_admin_and_hosted_flags(monkeypatch):
    with browser(51) as no_mfa, browser(52) as enrolled:
        admin(no_mfa, enroll=False)
        ident = admin(enrolled)
        assert no_mfa.get("/api/admin/users").status_code == 403
        remote = TestClient(app, headers=HEAD, client=("198.51.100.4", 50122), cookies=enrolled.cookies)
        assert "local_admin" not in remote.get("/api/status").json()
        assert remote.get("/api/admin/users").status_code == 404
        assert remote.get("/api/auth/me").status_code == 401
        monkeypatch.setattr(store, "HOSTED_DEMO", True)
        assert "local_admin" not in enrolled.get("/api/status").json()
        assert enrolled.get(f"/api/admin/users/{ident}").status_code == 404
        assert enrolled.get("/api/admin/users").status_code == 404
        assert enrolled.get("/api/auth/me").status_code == 401


def test_seeded_clinician_cannot_be_permanently_deleted_and_flag_is_explicit(monkeypatch):
    from backend.demo_booking import EXTRA_MANUAL

    with browser(61) as clinician_operator:
        admin(clinician_operator)
        seeded_email = next(iter(EXTRA_MANUAL))
        with connect() as db:
            seeded = auth.create_user(db, name="Protected Demo Fixture", email=seeded_email, password=PASSWORD,
                                      role="doctor", registration="TEST-REGISTRATION", verified=True)
        route = f"/api/admin/users/{seeded}"
        assert clinician_operator.patch(route + "/access", json={"active": False}).status_code == 200
        listed = next(row for row in clinician_operator.get("/api/admin/users").json() if row["id"] == seeded)
        assert listed["protected"] is True and listed["active"] is False
        assert clinician_operator.request("DELETE", route, json={"confirmation": "DELETE ACCOUNT"}).status_code == 409
    monkeypatch.delenv("WELLNEXA_TESTING")
    monkeypatch.delenv("WELLNEXA_LOCAL_LAUNCH", raising=False)
    assert not store.local_admin_enabled()
    monkeypatch.setenv("WELLNEXA_LOCAL_LAUNCH", "1")
    assert store.local_admin_enabled()
