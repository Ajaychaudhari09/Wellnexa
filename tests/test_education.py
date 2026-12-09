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


def test_reviewed_followup_uses_only_the_latest_public_topic_in_the_same_chat(edu_client):
    c = edu_client
    first, second = uuid4().hex, uuid4().hex

    def ask(question, thread_id, **kwargs):
        response = c.post("/api/education/chat", json={"question": question, "thread_id": thread_id, **kwargs})
        assert response.status_code == 200, response.text
        return response.json()

    sleep = ask("How can I sleep better?", first)
    assert [source["title"] for source in sleep["sources"]] == ["About sleep"]
    assert ask("Tell me more", second)["sources"] == []
    diet = ask("What should I eat for dinner today?", second)
    assert [source["title"] for source in diet["sources"]] == ["Healthy diet"]
    follow = ask("Tell me more", first)
    assert follow["sources"] == sleep["sources"]
    assert follow["provider_mode"] == "deterministic_extractive"
    assert ask("Aur batao", second)["sources"] == diet["sources"]
    assert ask("Tell me more about the dosage", first)["flag"] == "referral"
    assert ask("Tell me more", first)["sources"] == []
    assert follow["created"] > sleep["created"]


def test_followup_does_not_reuse_a_removed_public_source(edu_client, monkeypatch):
    from backend import education

    thread = uuid4().hex
    endpoint = "/api/education/chat"
    first = edu_client.post(endpoint, json={"question": "How can I sleep better?", "thread_id": thread})
    assert first.status_code == 200 and first.json()["sources"]
    monkeypatch.setattr(education.evidence, "catalog", lambda _rows: [])
    follow = edu_client.post(endpoint, json={"question": "Tell me more", "thread_id": thread})
    assert follow.status_code == 200 and follow.json()["sources"] == []


def test_followup_never_reuses_another_account_or_a_private_record(edu_client, monkeypatch):
    c = edu_client
    thread = uuid4().hex
    endpoint = "/api/education/chat"
    first = c.post(endpoint, json={"question": "How can I sleep better?", "thread_id": thread})
    assert first.status_code == 200 and first.json()["sources"]
    with TestClient(app, headers=HEAD) as other:
        created = other.post("/api/auth/register", json={
            "name": "Other synthetic patient", "email": f"{uuid4().hex}@example.invalid",
            "password": PASS, "role": "patient",
        })
        assert created.status_code == 201
        response = other.post(endpoint, json={"question": "Tell me more", "thread_id": thread})
        assert response.status_code == 200 and response.json()["sources"] == []

    def never_calls_model(*_args, **_kwargs):
        pytest.fail("Same-thread follow-ups must not go to a model")

    monkeypatch.setattr(local_model, "select_evidence", never_calls_model)
    response = c.post(endpoint, json={"question": "Tell me more", "thread_id": thread})
    assert response.status_code == 200 and response.json()["sources"] == first.json()["sources"]
    today = c.get("/api/health/workspace").json()["today"]
    assert c.post("/api/health/metrics", json={"metric": "steps", "value": 4242, "day": today}).status_code == 201
    assert c.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": False}).status_code == 200
    record = c.post(endpoint, json={"question": "Show my steps", "thread_id": thread, "use_records": True})
    assert record.status_code == 200 and record.json()["record_based"]
    response = c.post(endpoint, json={"question": "Tell me more", "thread_id": thread})
    assert response.status_code == 200 and not response.json()["sources"] and "4242" not in response.json()["answer"]
