from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app


def test_registration_name_requires_a_letter_and_accepts_real_unicode_names():
    with TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("192.0.2.239", 50000)) as client:
        data = {"email": f"qa-name-{uuid4().hex}@example.invalid",
                "password": "Example-Stone-River-28", "role": "patient"}
        bad = client.post("/api/auth/register", json={**data, "name": "12345"})
        assert bad.status_code == 422
        assert bad.json()["detail"] == "Full name: enter a name with at least one letter."
        good = client.post("/api/auth/register", json={**data, "name": "આશા પટેલ"})
        assert good.status_code == 201
        assert good.json()["name"] == "આશા પટેલ"
