from datetime import date, timedelta

from fastapi.testclient import TestClient

from backend.main import app


def test_medicine_times_require_explicit_clock_input():
    client = TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.38", 4400))
    with client:
        assert client.post("/api/auth/register", json={
            "name": "Synthetic schedule tester",
            "email": "schedule-qa@example.com",
            "password": "Synthetic-schedule-check-7582!",
        }).status_code == 201
        start = date.fromisoformat(client.get("/api/health/workspace").json()["today"])
        schedule = {
            "name": "Synthetic medicine", "dose": "As recorded", "frequency": "Two reminders",
            "start": str(start), "end": str(start + timedelta(days=1)),
            "times": ["08:00", "22:00"], "quantity": 8,
        }
        for invalid in ("22", 60, "24:00"):
            invalid_schedule = {**schedule, "times": ["08:00", invalid]}
            response = client.post("/api/health/medicines", json=invalid_schedule)
            assert response.status_code == 422
            issue = response.json()["fields"][0]
            assert issue["field"] == "Reminder time 2"
            assert "22:00" in issue["message"]
        created = client.post("/api/health/medicines", json=schedule)
        assert created.status_code == 201, created.text
        path = "/api/health/medicines/" + created.json()["id"]
        assert client.patch(path, json={"times": ["08:00", "08:00"]}).status_code == 422
        assert client.patch(path, json={"end": None, "times": None}).status_code == 422
        rows = client.get("/api/health/workspace").json()["rows"]
        medicine = next(row for row in rows if row["kind"] == "medicine")
        assert medicine["times"] == ["08:00:00", "22:00:00"]
