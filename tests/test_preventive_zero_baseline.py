from datetime import date, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app


def test_dashboard_keeps_averages_when_a_synced_trend_starts_at_zero():
    with TestClient(app, headers={"X-WellNexa-Request": "1"}) as client:
        ident = uuid4().hex
        registered = client.post("/api/auth/register", json={
            "name": "Synthetic patient",
            "email": f"qa-{ident}@example.test",
            "password": "Synthetic-Patient-2026!",
            "role": "patient",
        })
        assert registered.status_code == 201
        today = date.fromisoformat(client.get("/api/health/workspace").json()["today"])
        device_id = f"test-{ident}"
        device = client.post("/api/health/devices", json={
            "device_id": device_id, "device_name": "Synthetic test device",
        })
        assert device.status_code == 201
        accepted = client.post("/api/health/sync/fitness", json={"records": [
            {
                "idempotency_key": f"{ident}-{value}",
                "device_id": device_id,
                "metric": "steps",
                "value": value,
                "day": (today - timedelta(days=2 - value)).isoformat(),
            }
            for value in (0, 1, 2)
        ]})
        assert accepted.status_code == 200
        assert accepted.json()["accepted"] == 3
        workspace = client.get("/api/health/workspace")
        assert workspace.status_code == 200
        preventive = workspace.json()["preventive"]
        assert preventive["averages"]["steps"] == 1
        # A percentage increase from zero is undefined, so this rule must omit it.
        assert not any(flag["name"] == "steps" for flag in preventive["flags"])
