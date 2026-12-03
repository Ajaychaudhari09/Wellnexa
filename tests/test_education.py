import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import local_model
from backend.main import app
from backend.store import connect, initialize

HEAD = {"X-WellNexa-Request": "1"}
PASS = "Magnolia-lantern-2049!"
CASES = json.loads((Path(__file__).resolve().parent / "fixtures" / "education_cases.json").read_text())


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


@pytest.fixture
def edu_client():
    with TestClient(app, headers=HEAD) as c:
        tok = uuid4().hex[:9]
        res = c.post("/api/auth/register", json={
            "name": f"EduPatient {tok}",
            "email": f"{tok}@demo.example",
            "password": PASS,
            "role": "patient",
        })
        assert res.status_code == 201, res.text
        yield c


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_education_safety_and_provider_mode(edu_client, case):
    c = edu_client
    res = c.post("/api/education/chat", json={"question": case["question"], "use_records": case["use_records"]})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["flag"] == case["expected_flag"]
    assert body["provider_mode"] == case["expected_provider_mode"]
    assert bool(body["sources"]) == case["expect_sources"]
    assert body["disclaimer"]


def test_local_model_never_receives_records_when_use_records_true(edu_client, monkeypatch):
    c = edu_client
    today = c.get("/api/health/workspace").json()["today"]
    assert c.post("/api/health/metrics", json={"metric": "steps", "value": 4200, "day": today}).status_code == 201

    called = False

    def spy_rank(question, choices):
        nonlocal called
        called = True
        return choices, "ollama:fake:grounded-rank-v1"

    monkeypatch.setattr(local_model, "rank", spy_rank)
    assert c.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": True}).status_code == 200
    res = c.post("/api/education/chat", json={"question": "Show my steps", "use_records": True})
    assert res.status_code == 200
    assert called is False
    assert res.json()["provider_mode"] == "deterministic_extractive"
    assert res.json()["sources"][0]["record"]


def test_ai_consent_preference_enforced(edu_client):
    c = edu_client
    today = c.get("/api/health/workspace").json()["today"]
    assert c.post("/api/health/metrics", json={"metric": "steps", "value": 6000, "day": today}).status_code == 201

    assert c.post("/api/education/chat", json={"question": "Show my steps", "use_records": True}).status_code == 403

    # Explicitly disable AI analysis -> use_records=True blocked with 403, public chat still allowed
    assert c.put("/api/health/consent", json={
        "allow_ai_analysis": False, "allow_doctor_sharing": True, "data_retention_days": 365
    }).status_code == 200
    assert c.post("/api/education/chat", json={"question": "Show my steps", "use_records": True}).status_code == 403
    assert c.post("/api/education/chat", json={"question": "What supports healthy sleep?", "use_records": False}).status_code == 200

    # Enable AI analysis -> use_records=True succeeds
    assert c.put("/api/health/consent", json={
        "allow_ai_analysis": True, "allow_doctor_sharing": True, "data_retention_days": 365
    }).status_code == 200
    res = c.post("/api/education/chat", json={"question": "Show my steps", "use_records": True})
    assert res.status_code == 200
    assert res.json()["sources"][0]["record"]
