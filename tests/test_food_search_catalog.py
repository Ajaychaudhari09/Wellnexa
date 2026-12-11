from itertools import count
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import app

HEADERS = {"X-WellNexa-Request": "1"}
IPS = count(20)


@pytest.fixture
def patient():
    with TestClient(app, headers=HEADERS, client=(f"192.0.2.{next(IPS)}", 50000)) as client:
        response = client.post("/api/auth/register", json={
            "name": "Synthetic search test", "email": f"search-{uuid4().hex}@example.invalid",
            "password": "Test-food-search-2049!", "role": "patient",
        })
        assert response.status_code == 201, response.text
        yield client


def test_paged_catalog_has_bounded_categories_and_provenance(patient):
    legacy = patient.get("/api/health/foods").json()
    assert len(legacy) < 100 and not any(row["name"].startswith("Sambar") for row in legacy)
    path = "/api/health/foods/search"
    response = patient.get(path, params={"category": "indian", "limit": 12})
    assert response.status_code == 200, response.text
    first = response.json()
    second = patient.get(path, params={"category": "indian", "limit": 12, "offset": first["next_offset"]}).json()
    assert len(first["items"]) == len(second["items"]) == 12 and second["next_offset"] == 24
    assert not ({item["catalog_key"] for item in first["items"]} & {item["catalog_key"] for item in second["items"]})
    assert first["categories"][0] == {"id": "indian", "label": "Indian dishes"}
    assert len(first["categories"]) == 11
    result = patient.get(path, params={"q": "sushi", "category": "meals"}).json()["items"]
    assert result and all(item["usda_category"] == "Egg rolls, dumplings, sushi" for item in result)
    assert all(item["reference_basis"] == "g" and item["source_url"].startswith("https://fdc.nal.usda.gov/") for item in result)
    assert patient.get(path, params={"limit": 61}).status_code == 422
    assert patient.get(path, params={"q": "a" * 101}).status_code == 422
    assert patient.get(path, params={"category": "not-a-category"}).status_code == 422
    assert patient.get(path, params={"q": "fdc:9999999"}).json()["items"] == []


def test_selected_sambar_uses_exact_source_portion_and_logs_once(patient):
    path = "/api/health/foods/search"
    hit = patient.get(path, params={"q": "sambhar", "category": "indian"}).json()["items"]
    [sambar] = [item for item in hit if item["catalog_key"] == "fdc:2707430"]
    key = sambar["catalog_key"]
    assert sambar["name"] == "Sambar, vegetable stew" and sambar["portions"] == {"cup": 248}
    assert key == "fdc:2707430"
    assert patient.get(path, params={"q": key}).json()["items"] == [sambar]
    ws = patient.get("/api/health/workspace").json()
    assert not [row for row in ws["rows"] if row["kind"] == "food"]
    payload = {"food": key, "day": ws["today"], "meal": "Lunch", "portion": {"amount": 1, "unit": "cup"}}
    assert patient.post("/api/health/foods", json={**payload, "food": "fdc:9999999"}).status_code == 422
    assert patient.post("/api/health/foods", json={**payload, "portion": {"amount": 1, "unit": "piece"}}).status_code == 422
    response = patient.post("/api/health/foods", json=payload)
    assert response.status_code == 201, response.text
    ws = patient.get("/api/health/workspace").json()
    [row] = [row for row in ws["rows"] if row["kind"] == "food"]
    assert row["id"] == response.json()["id"] and row["food"] == sambar["name"] and row["catalog_key"] == key
    assert row["grams"] == 248 and row["nutrients"]["kcal"] == 213.28
    assert row["nutrients"]["fiber"] == 9.92 and row["nutrients"]["sodium"] == .51336
    assert row["source_url"] == sambar["source_url"]
    assert ws["nutrition"]["kcal"] == 213.3


def test_meal_text_uses_unique_named_dish_and_never_guesses_a_variant(patient):
    path = "/api/health/foods/parse"
    result = patient.post(path, json={"text": "100 g sambar and 150 g paneer tikka masala"}).json()
    [item] = result["items"]
    assert item["food"] == "Sambar, vegetable stew" and item["grams"] == 100
    assert item["catalog_key"] == "fdc:2707430" and item["nutrients"]["kcal"] == 86
    assert result["unresolved"] == ["150 g paneer tikka masala"]
    ws = patient.get("/api/health/workspace").json()
    assert not [row for row in ws["rows"] if row["kind"] == "food"]
    saved = patient.post("/api/health/foods/batch", json={"items": [{
        "food": item["catalog_key"], "grams": 125, "meal": "Lunch", "day": ws["today"],
    }]})
    assert saved.status_code == 201
    assert patient.get("/api/health/workspace").json()["nutrition"]["kcal"] == 107.5


def test_katori_variants_are_separate_and_log_only_after_explicit_amount(patient):
    path = "/api/health/foods/search"
    rows = patient.get(path, params={"q": "chole bhature", "category": "indian"}).json()["items"]
    recipes = {item["catalog_key"]: item for item in rows if item["source_kind"] == "recipe_estimate"}
    home = recipes["katori:chole-bhature:home"]
    restaurant = recipes["katori:chole-bhature:restaurant"]
    assert home["name"] != restaurant["name"]
    assert restaurant["kcal"] == 285 and restaurant["portions"] == {"serving": 308}
    assert restaurant["source_url"] == "https://getkatori.com/calories/chole-bhature"
    assert restaurant["sodium"] is None and restaurant["fiber"] is None
    [exact] = patient.get(path, params={"q": restaurant["catalog_key"]}).json()["items"]
    assert exact == restaurant
    before = patient.get("/api/health/workspace").json()
    assert not [row for row in before["rows"] if row["kind"] == "food"]
    saved = patient.post("/api/health/foods", json={"food": restaurant["catalog_key"],
                         "grams": 150, "meal": "Lunch", "day": before["today"]})
    assert saved.status_code == 201, saved.text
    after = patient.get("/api/health/workspace").json()
    [food] = [row for row in after["rows"] if row["kind"] == "food"]
    assert food["nutrients"]["kcal"] == 427.5 and after["nutrition"]["kcal"] == 427.5
    assert food["nutrients"].get("sodium") is None
    assert food["source_kind"] == "recipe_estimate" and food["source_url"] == restaurant["source_url"]
