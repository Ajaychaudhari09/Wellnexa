from fastapi.testclient import TestClient

from backend.fitness_sync import HISTORY_LIMIT, fingerprint, remember_key
from backend.main import app


def test_bounded_key_history_and_unambiguous_digest():
    keys = [f"previous-{i}" for i in range(HISTORY_LIMIT + 2)]
    written = remember_key(keys, "latest")
    assert len(written) == HISTORY_LIMIT
    assert written[0] == "previous-3"
    assert written[-1] == "latest"
    assert fingerprint("a:b", "c") != fingerprint("a", "b:c")


def test_sync_updates_same_daily_row_and_replays_do_not_restore_old_value():
    headers = {"X-WellNexa-Request": "1"}
    with TestClient(app) as client:
        register = client.post("/api/auth/register", headers=headers, json={
            "name": "Local Sync Test", "email": "local-fitness-replay@example.test",
            "password": "Synthetic-Strong-Password-123!", "role": "patient",
        })
        assert register.status_code == 201, register.text
        day = client.get("/api/health/workspace").json()["today"]
        device_id = "synthetic-health-connect"
        device = client.post("/api/health/devices", headers=headers, json={
            "device_id": device_id, "device_name": "Local test device", "platform": "android",
        })
        assert device.status_code == 201, device.text

        def record(key, value):
            return {"idempotency_key": key, "device_id": device_id, "source": "health_connect",
                    "metric": "steps", "value": value, "unit": "count", "day": day}

        manual = client.post("/api/health/metrics", headers=headers, json={
            "metric": "steps", "day": day, "value": 150,
        })
        assert manual.status_code == 201
        unsupported = record("steps-unknown-source", 9000)
        unsupported["source"] = "unrecognized"
        assert client.post("/api/health/sync/fitness", headers=headers, json={"records": [unsupported]}).status_code == 422

        first = record("steps-old-key", 100)
        second = record("steps-new-key", 3_000)
        response = client.post("/api/health/sync/fitness", headers=headers, json={
            "records": [first, second, first],
        })
        assert response.status_code == 200, response.text
        assert (response.json()["accepted"], response.json()["deduplicated"]) == (2, 1)

        replay = client.post("/api/health/sync/fitness", headers=headers, json={"records": [first]})
        assert replay.status_code == 200, replay.text
        assert replay.json()["accepted"] == 0
        assert replay.json()["deduplicated"] == 1

        workspace = client.get("/api/health/workspace")
        assert workspace.status_code == 200
        steps = [row for row in workspace.json()["rows"] if row.get("metric") == "steps"]
        assert len(steps) == 2  # Manual history is retained without inflating the chart total.
        assert next(row for row in steps if row.get("source") == "health_connect")["value"] == 3_000
        trends = client.get("/api/health/analytics/trends")
        assert trends.status_code == 200
        assert trends.json()["metrics"]["steps"]["moving_avg_7d"] == 3_000
        assert "steps-old-key" not in workspace.text
        assert "steps-new-key" not in workspace.text
        assert "fitness_sync_history" not in workspace.text
