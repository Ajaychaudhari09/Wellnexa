from datetime import date, timedelta
from itertools import count
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import food_barcode
from backend.main import app
from backend.store import connect

HEADERS = {"X-WellNexa-Request": "1"}
CODE = "3017620422003"
CLIENT_NUMBER = count(1)
MACROS = {"energy-kcal_100g": 200, "proteins_100g": 5, "carbohydrates_100g": 25, "fat_100g": 8}


def product(values=None, code=CODE):
    return {"status": 1, "product": {"code": code, "product_name": "Synthetic snack",
            "brands": "Synthetic brand", "serving_size": "40 g", "ingredients_text": "Oats, oil",
            "allergens_tags": ["en:gluten"], "nutriments": MACROS if values is None else values}}


def register(client, role="patient"):
    payload = {"name": "Synthetic Account", "email": f"barcode-{uuid4().hex}@example.invalid",
               "password": "Synthetic-barcode-test-2049!", "role": role}
    if role == "doctor":
        payload["registration"] = "Synthetic Council 9100"
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def patient():
    with TestClient(app, headers=HEADERS, client=(f"192.0.2.{next(CLIENT_NUMBER)}", 50000)) as client:
        owner = register(client)
        yield client
        with connect() as db:
            db.execute("DELETE FROM users WHERE id=?", (owner,))


def test_public_catalog_result_does_not_write_until_confirmed(patient, monkeypatch):
    values = {**MACROS, "fiber_100g": 3, "sodium_100g": .001, "salt_100g": .25}
    monkeypatch.setattr(food_barcode, "_read_product", lambda _: product(values))
    day = patient.get("/api/health/workspace").json()["today"]
    response = patient.post("/api/health/foods/barcode", json={"barcode": CODE})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["allergens"] == "gluten"
    assert preview["serving"] == "40 g"
    assert preview["nutrients"]["sugars"] is None
    assert not any(row["kind"] == "food" for row in patient.get("/api/health/workspace").json()["rows"])
    entry = {"preview_token": preview["preview_token"], "day": day, "meal": "Lunch", "amount": 40, "unit": "g"}
    saved = patient.post("/api/health/foods/barcode/log", json=entry)
    assert saved.status_code == 201, saved.text
    replay = patient.post("/api/health/foods/barcode/log", json=entry)
    assert replay.status_code == 201 and replay.json() == saved.json()
    assert patient.post("/api/health/foods/barcode/log", json={**entry, "amount": 20}).status_code == 409
    second_scan = patient.post("/api/health/foods/barcode", json={"barcode": CODE}).json()
    assert preview["preview_token"] != second_scan["preview_token"]
    snapshot = patient.get("/api/health/workspace").json()
    row = next(row for row in snapshot["rows"] if row["id"] == saved.json()["id"])
    assert row["source"] == "Open Food Facts"
    assert row["amount"] == 40 and row["unit"] == "g"
    assert row["nutrients"]["kcal"] == 80 and row["nutrients"]["protein"] == 2
    assert row["nutrients"]["fiber"] == 1.2 and row["nutrients"]["sugars"] is None
    assert row["nutrients"]["sodium"] == .0004  # 0.4 mg, not zero
    assert snapshot["nutrition"]["kcal"] == 80
    assert sum(row["kind"] == "food" for row in snapshot["rows"]) == 1


def test_auth_checksum_missing_and_unavailable_are_distinct(patient, monkeypatch):
    route = "/api/health/foods/barcode"
    with TestClient(app, headers=HEADERS, client=(f"192.0.2.{next(CLIENT_NUMBER)}", 50000)) as anon:
        assert anon.post(route, json={"barcode": CODE}).status_code == 401
    called = []
    monkeypatch.setattr(food_barcode, "_read_product", lambda code: called.append(code) or {})
    assert patient.post(route, json={"barcode": CODE[:-1] + "4"}).status_code == 422
    assert not called
    assert patient.post(route, json={"barcode": CODE}).status_code == 404

    def unavailable(_):
        raise httpx.ReadTimeout("private detail")

    monkeypatch.setattr(food_barcode, "_read_product", unavailable)
    response = patient.post(route, json={"barcode": CODE})
    assert response.status_code == 503 and "private detail" not in response.text
    monkeypatch.setattr(food_barcode, "_read_product", lambda _: product(code="0000000000000"))
    assert patient.post(route, json={"barcode": CODE}).status_code == 404


def test_missing_nutrients_never_become_zero_or_loggable(patient, monkeypatch):
    monkeypatch.setattr(food_barcode, "_read_product", lambda _: product({**MACROS, "fat_100g": "NaN", "sugars_100g": 0}))
    preview = patient.post("/api/health/foods/barcode", json={"barcode": CODE}).json()
    assert preview["nutrients"]["fat"] is None
    assert preview["nutrients"]["sugars"] == 0
    assert preview["preview_token"] is None


def test_another_user_forged_preview_future_date_and_unknown_amount_are_rejected(patient, monkeypatch):
    monkeypatch.setattr(food_barcode, "_read_product", lambda _: product())
    preview = patient.post("/api/health/foods/barcode", json={"barcode": CODE}).json()
    valid = {"preview_token": preview["preview_token"], "day": patient.get("/api/health/workspace").json()["today"],
             "meal": "Lunch", "amount": 40, "unit": "ml"}
    route = "/api/health/foods/barcode/log"
    with TestClient(app, headers=HEADERS, client=(f"192.0.2.{next(CLIENT_NUMBER)}", 50000)) as other:
        owner = register(other)
        assert other.post(route, json=valid).status_code == 422
        with connect() as db:
            db.execute("DELETE FROM users WHERE id=?", (owner,))
    assert patient.post(route, json={**valid, "preview_token": "fake" * 10}).status_code == 422
    tomorrow = (date.fromisoformat(valid["day"]) + timedelta(days=1)).isoformat()
    assert patient.post(route, json={**valid, "day": tomorrow}).status_code == 422
    assert patient.post(route, json={**valid, "amount": "nan"}).status_code == 422
    assert patient.post(route, json=valid).status_code == 201


def test_lookup_is_rate_limited_before_upstream_call(patient, monkeypatch):
    called = []
    monkeypatch.setattr(food_barcode, "_read_product", lambda code: called.append(code) or product())
    for _ in range(15):
        assert patient.post("/api/health/foods/barcode", json={"barcode": CODE}).status_code == 200
    assert patient.post("/api/health/foods/barcode", json={"barcode": CODE}).status_code == 429
    assert len(called) == 15
