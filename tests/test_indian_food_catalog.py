from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app


def test_survey_recipe_catalog_provenance_and_explicit_portions():
    with TestClient(app, headers={"X-WellNexa-Request": "1"}) as patient:
        response = patient.post("/api/auth/register", json={
            "name": "Synthetic Nutrition Tester", "email": f"catalog-{uuid4().hex}@example.invalid",
            "password": "Synthetic-food-catalog-2049!", "role": "patient",
        })
        assert response.status_code == 201, response.text
        foods = {food["name"]: food for food in patient.get("/api/health/foods").json()}
        dal = foods["Dal (with ghee)"]
        assert dal["source_kind"] == "survey_recipe"
        assert dal["source_url"] == "https://fdc.nal.usda.gov/food-details/2707427/nutrients"
        assert dal["diet"] == "vegetarian" and "milk" in dal["allergens"].split("|")
        assert dal["portions"] == {"cup": 240}
        assert dal["fiber"] == 7.5 and dal["sodium"] == .309  # g per 100 g
        assert foods["Cooked dal (lentils)"]["kcal"] == 116
        assert "fiber" not in foods["Cooked dal (lentils)"] and "sodium" not in foods["Cooked dal (lentils)"]
        assert foods["Naan (whole wheat)"]["portions"] == {}
        assert len({item["source_url"] for item in foods.values() if item.get("source_kind") == "survey_recipe"}) == 12
        day = patient.get("/api/health/workspace").json()["today"]
        entry = {"food": "Idli (plain)", "meal": "Breakfast", "day": day}
        unsupported = patient.post("/api/health/foods", json={**entry, "portion": {"amount": 1, "unit": "cup"}})
        assert unsupported.status_code == 422
        response = patient.post("/api/health/foods", json={**entry, "portion": {"amount": 2, "unit": "piece"}})
        assert response.status_code == 201, response.text
        ws = patient.get("/api/health/workspace").json()
        row = next(row for row in ws["rows"] if row["id"] == response.json()["id"])
        assert (row["grams"], row["entered_amount"], row["entered_unit"]) == (76, 2, "piece")
        assert row["nutrients"] == {"kcal": 97.28, "protein": 4.83, "carbs": 18.98, "fat": .27,
                                    "fiber": 4.41, "sodium": .19152}  # 191.52 mg, stored as g
        assert row["source_url"] == foods["Idli (plain)"]["source_url"]
        parsed = patient.post("/api/health/foods/parse", json={
            "text": "100 g palak paneer and 150 g dal with ghee and 50 g paneer and one palak paneer"
        }).json()
        assert [(item["food"], item["grams"]) for item in parsed["items"]] == [
            ("Palak paneer", 100), ("Dal (with ghee)", 150), ("Paneer", 50),
        ]
        assert parsed["unresolved"] == ["one palak paneer"] and parsed["requires_confirmation"]
        assert patient.put("/api/health/profile", json={"calories": 2000}).status_code == 200
        plan = patient.get("/api/health/meal-plan")
        assert plan.status_code == 200, plan.text
        assert all(not foods[item["food"]].get("source_kind") for item in plan.json()["items"])


def test_khaman_dhokla_typeahead_keeps_cooked_reference_and_units():
    with TestClient(app, headers={"X-WellNexa-Request": "1"}, client=("127.0.0.28", 50000)) as patient:
        assert patient.post("/api/auth/register", json={
            "name": "Synthetic Gujarati Catalog Tester",
            "email": f"khaman-{uuid4().hex}@example.invalid",
            "password": "Synthetic-khaman-catalog-2062!", "role": "patient",
        }).status_code == 201
        for prefix in ("kham", "dhok", "dhokla"):
            out = patient.get("/api/health/foods/search", params={"q": prefix, "category": "indian"}).json()
            item = out["items"][0]
            assert item["name"] == "Khaman dhokla" and item["reference_basis"] == "g"
            assert item["source_kind"] == "recipe_estimate" and item["portions"] == {}
        day = patient.get("/api/health/workspace").json()["today"]
        saved = patient.post("/api/health/foods", json={
            "food": item["catalog_key"], "meal": "Snack", "day": day, "grams": 100,
        })
        assert saved.status_code == 201, saved.text
        row = next(r for r in patient.get("/api/health/workspace").json()["rows"] if r["id"] == saved.json()["id"])
        assert row["nutrients"]["kcal"] == 54.73 and row["nutrients"]["sodium"] == 0.1241
        assert row["source_url"] == item["source_url"]
