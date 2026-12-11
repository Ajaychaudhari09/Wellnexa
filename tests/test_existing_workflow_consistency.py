from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import health
from backend.main import app
from backend.store import connect, put

HEADERS = {"X-WellNexa-Request": "1"}


@pytest.fixture
def patient():
    with TestClient(app, headers=HEADERS) as client:
        signed = client.post("/api/auth/register", json={
            "name": "Workflow check", "email": f"workflow-{uuid4().hex}@example.invalid",
            "password": "Synthetic-workflows!1202",
        })
        assert signed.status_code == 201, signed.text
        owner = signed.json()["id"]
        assert client.put("/api/health/profile", json={"timezone": "UTC"}).status_code == 200
        yield client, owner
        with connect() as db:
            db.execute("DELETE FROM users WHERE id=?", (owner,))


def test_reminder_becomes_due_after_snooze_without_allowing_a_second_snooze(patient, monkeypatch):
    client, owner = patient
    instant = [int(datetime.now(timezone.utc).timestamp())]
    monkeypatch.setattr(health, "now", lambda: instant[0])
    with connect() as db:
        ident = put(db, owner, "reminder", {"title": "Synthetic reminder", "category": "checkup", "when": instant[0] - 1})
    def current():
        return next(item for item in client.get("/api/health/workspace").json()["reminders"] if item["id"] == ident)
    assert current()["can_snooze"]
    assert client.post(f"/api/health/reminders/{ident}", json={"action": "snooze"}).status_code == 200
    assert current()["snoozed"] and not current()["due"] and not current()["can_snooze"]
    instant[0] += 901
    due = current()
    assert due["due"] and not due["snoozed"] and not due["can_snooze"]
    assert client.post(f"/api/health/reminders/{ident}", json={"action": "snooze"}).status_code == 409
    assert client.post(f"/api/health/reminders/{ident}", json={"action": "dismiss"}).status_code == 200


def test_mood_counts_distinct_days_and_waits_for_enough_data(patient):
    client, _ = patient
    started = date.fromisoformat(client.get("/api/health/workspace").json()["today"])
    for offset, mood, stress in [(0, 2, 4), (0, 4, 2), (1, 5, 1)]:
        assert client.post("/api/health/mood", json={"day": (started - timedelta(days=offset)).isoformat(),
                                                    "mood": mood, "stress": stress}).status_code == 201
    summary = client.get("/api/health/wellness/summary").json()
    assert summary["days_logged"] == 2
    assert summary["avg_mood"] == 4 and summary["avg_stress"] == 2
    assert "3 different days" in summary["pattern"]
    assert client.post("/api/health/mood", json={"day": (started - timedelta(days=2)).isoformat(),
                                                 "mood": 5, "stress": 1}).status_code == 201
    assert client.get("/api/health/wellness/summary").json()["days_logged"] == 3


def test_preventive_steps_agree_with_daily_fitness_aggregation():
    today = date(2026, 12, 4)
    rows = [
        {"kind": "fitness", "metric": "steps", "day": "2026-12-04", "value": 450, "created": 3},
        {"kind": "fitness", "metric": "steps", "day": "2026-12-04", "value": 1500, "created": 4, "source": "health_connect"},
        {"kind": "fitness", "metric": "steps", "day": "2026-12-03", "value": 300, "created": 1},
    ]
    assert health.preventive(rows, {}, today)["averages"]["steps"] == 900
    assert health.trend_summary(rows, today)["metrics"]["steps"]["moving_avg_7d"] == 900


def test_partial_legacy_profile_does_not_break_workspace(patient):
    client, owner = patient
    with connect() as db:
        profile = health.get_profile(db, owner)
        put(db, owner, "profile", {"birth": "1995-01-01", "sex": "female", "height": 160,
                                    "weight": 60, "timezone": "UTC"}, profile["id"])
    result = client.get("/api/health/workspace")
    assert result.status_code == 200, result.text
    assert result.json()["indicators"]["estimated_tdee"] is None


def test_revoked_device_id_cannot_be_reused_for_pairing(patient):
    client, _ = patient
    registration = {"device_id": "fixture-device-123", "device_name": "Synthetic device", "platform": "android"}
    route = "/api/health/devices"
    first = client.post(route, json=registration)
    assert first.status_code == 201, first.text
    assert client.post(route, json=registration).json()["id"] == first.json()["id"]
    assert client.delete(route + "/" + registration["device_id"]).status_code == 200
    assert client.post(route, json=registration).status_code == 409
    assert client.get(route).json() == []
    assert client.post(route, json={**registration, "device_id": "fixture-device-456"}).status_code == 201
