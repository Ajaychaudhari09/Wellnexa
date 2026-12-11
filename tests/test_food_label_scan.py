from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
import shutil

import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont

from backend import food_label
from test_food_barcode import patient


LABEL = "Nutrition facts per 100 g\nEnergy 220 kcal\nProtein 8 g\nCarbohydrate 20 g\nTotal fat 12 g"


def test_label_parser_uses_only_clear_single_printed_column():
    result = food_label.parse_label(LABEL)
    assert result == {"basis": "g", "nutrients": {"kcal": 220, "protein": 8, "carbs": 20, "fat": 12}}
    assert food_label.parse_label(LABEL.replace("100 g", "100 mL").replace("8 g", "8,5 g"))["nutrients"]["protein"] == 8.5
    assert food_label.parse_label(LABEL.replace("Carbohydrate 20 g", "Carbohydrate (g) 20")) == result
    for invalid in (
        LABEL.replace("per 100 g", "per serving"),
        LABEL.replace("per 100 g", "per serving and per 100 g"),
        LABEL.replace("Protein 8 g", "Protein 8 g 4 g"),
        LABEL.replace("Protein 8 g", "Protein (g) 8 | 4"),
        LABEL + "\nProtein 8 g",
        "A plate of rice and dal",
        "Nutrition facts per 100 g\nProtein 80 mg",
    ):
        with pytest.raises(HTTPException, match="422"):
            food_label.parse_label(invalid)


def test_partial_single_column_keeps_printed_zero_but_not_wrong_units_or_assumed_name():
    partial = ("Product name: Synthetic juice\nNutrition facts per 100 mL\n"
               "Energy 220 kJ\nProtein 8 mg\nCarbohydrate 20 g\n"
               "Total fat 0 g\nSodium 180 mg")
    draft = food_label.parse_label(partial)
    assert draft == {"basis": "ml", "food": "Synthetic juice",
                     "nutrients": {"carbs": 20, "fat": 0, "sodium": .18}}
    assert "food" not in food_label.parse_label(partial + "\nFood name: Different product")
    assert "food" not in food_label.parse_label(partial.replace("Product name: ", ""))


def test_real_partial_label_autofill_does_not_assume_amount_or_fill_missing_totals(patient):
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not shutil.which("tesseract") or not Path(font_path).exists():
        pytest.skip("Real Tesseract and a predictable synthetic label font are required")
    label = ("Product name: Synthetic juice\n"
             "Nutrition facts per 100 mL\nEnergy 35 kcal\nCarbohydrate 8 g\nSodium 12 mg")
    image = Image.new("RGB", (1050, 450), "white")
    ImageDraw.Draw(image).multiline_text((40, 30), label, font=ImageFont.truetype(font_path, 46),
                                        fill="black", spacing=18)
    encoded = BytesIO()
    image.save(encoded, "PNG")
    response = patient.post("/api/health/foods/label", files={"file": ("label.png", encoded.getvalue(), "image/png")})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["food"] == "Synthetic juice" and draft["basis"] == "ml"
    assert draft["nutrients"] == {"kcal": 35, "carbs": 8, "sodium": .012}
    assert "amount" not in draft
    before = patient.get("/api/health/workspace").json()
    assert not any(row["kind"] == "food" for row in before["rows"])
    form = {"food": draft["food"], "preview_token": draft["preview_token"], "unit": draft["basis"],
            "meal": "Snack", "day": before["today"], "nutrients": draft["nutrients"]}
    endpoint = "/api/health/foods/label/log"
    assert patient.post(endpoint, json=form).status_code == 422
    assert patient.post(endpoint, json={**form, "amount": 125, "nutrients": {}}).status_code == 422
    saved = patient.post(endpoint, json={**form, "amount": 125})
    assert saved.status_code == 201, saved.text
    workspace = patient.get("/api/health/workspace").json()
    row = next(row for row in workspace["rows"] if row["id"] == saved.json()["id"])
    assert row["amount"] == 125 and row["unit"] == row["reference_basis"] == "ml"
    assert row["nutrients"]["sodium"] == .015 and row["nutrients"]["protein"] is None
    assert workspace["nutrition"] == {"kcal": 43.8, "carbs": 10, "fat": None, "protein": None}


def test_real_label_ocr_saves_reviewed_portion_and_dashboard_total_once(patient):
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not shutil.which("tesseract") or not Path(font_path).exists():
        pytest.skip("Real Tesseract and a predictable synthetic label font are required")
    image = Image.new("RGB", (1050, 450), "white")
    draw = ImageDraw.Draw(image)
    draw.multiline_text((40, 30), LABEL, font=ImageFont.truetype(font_path, 46), fill="black", spacing=18)
    encoded = BytesIO()
    image.save(encoded, "PNG")
    response = patient.post("/api/health/foods/label", files={"file": ("label.png", encoded.getvalue(), "image/png")})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["basis"] == "g" and draft["nutrients"]["kcal"] == 220
    before = patient.get("/api/health/workspace").json()
    assert not any(row["kind"] in ("document", "food") for row in before["rows"])
    form = {"food": "Synthetic label snack", "preview_token": draft["preview_token"], "unit": "g", "amount": 50,
            "meal": "Lunch", "day": before["today"], "nutrients": {**draft["nutrients"], "kcal": 230}}
    path = "/api/health/foods/label/log"
    assert patient.post(path, json={**form, "unit": "ml"}).status_code == 422
    first = patient.post(path, json=form)
    assert first.status_code == 201, first.text
    assert patient.post(path, json=form).json() == first.json()
    assert patient.post(path, json={**form, "amount": 75}).status_code == 409
    data = patient.get("/api/health/workspace").json()
    rows = [row for row in data["rows"] if row["kind"] == "food"]
    assert len(rows) == 1 and rows[0]["id"] == first.json()["id"]
    assert rows[0]["source"] == food_label.SOURCE
    assert rows[0]["nutrients"]["kcal"] == 115 and rows[0]["nutrients"]["fiber"] is None
    assert data["nutrition"] == {"kcal": 115, "protein": 4, "carbs": 10, "fat": 6}


def test_label_photo_rejects_invalid_type_and_poor_scan(patient, monkeypatch):
    from backend import files
    assert patient.post("/api/health/foods/label", files={"file": ("bad.pdf", b"%PDF-", "application/pdf")}).status_code == 415
    monkeypatch.setattr(files, "worker", lambda *args: {"pages": [{"text": LABEL, "confidence": 45}]})
    response = patient.post("/api/health/foods/label", files={"file": ("blurry.png", b"\x89PNG\r\n\x1a\n", "image/png")})
    assert response.status_code == 422 and "clear enough" in response.json()["detail"]


def test_decimal_meal_totals_are_order_independent_and_shared_by_log_overview_and_nexa(patient):
    from backend import health

    snapshot = patient.get("/api/health/workspace").json()
    today = snapshot["today"]
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    def nutrients(kcal):
        return {"kcal": kcal, "protein": 0, "carbs": 0, "fat": 0}
    food = [{"day": today, "food": name, "nutrients": nutrients(kcal)} for name, kcal in
            (("Fixture A", 10.03), ("Fixture B", 20.02))]
    assert health.food_totals(food)["kcal"] == health.food_totals(food[::-1])["kcal"] == 30.1
    # Stored rows reproduce the rounding boundary; this is not a stubbed API response.
    user = patient.get("/api/auth/me").json()
    with health.connect() as db:
        for item in [*food, {"day": yesterday, "food": "Yesterday only", "nutrients": nutrients(2.05)}]:
            health.save(db, user, "food", item)
    actual = patient.get("/api/health/workspace").json()
    assert actual["nutrition"] == actual["nutrition_by_day"][today]
    assert actual["energy_balance"]["food_calories_consumed"] == actual["nutrition"]["kcal"] == 30.1
    assert actual["nutrition_by_day"][yesterday]["kcal"] == 2.1
    assert patient.put("/api/health/consent", json={"allow_ai_analysis": True, "allow_doctor_sharing": False}).status_code == 200
    answer = patient.post("/api/education/chat",json={"question":"How many calories did I log today?","use_records": True})
    assert answer.status_code == 200
    assert "30.1 kcal" in answer.text


def test_label_confirmed_liquid_keeps_basis_and_normalizes_printed_sodium(patient, monkeypatch):
    from backend import files

    label = LABEL.replace("100 g", "100 mL") + "\nSodium 120 mg\nDietary fibre 2 g\nTotal sugars 0 g"
    preview = food_label.parse_label(label)
    assert preview["basis"] == "ml" and preview["nutrients"]["sodium"] == 0.12
    assert preview["nutrients"]["fiber"] == 2 and preview["nutrients"]["sugars"] == 0
    assert "sodium" not in food_label.parse_label(label + "\nSodium 0.12 g")["nutrients"]

    monkeypatch.setattr(files, "worker", lambda *args: {"pages": [{"text": label, "confidence": 90}]})
    result = patient.post("/api/health/foods/label", files={"file": ("label.png", b"\x89PNG\r\n\x1a\n", "image/png")})
    assert result.status_code == 200, result.text
    draft = result.json()
    today = patient.get("/api/health/workspace").json()["today"]
    payload = {"food": "Synthetic liquid label", "preview_token": draft["preview_token"], "unit": "ml", "amount": 250,
               "meal": "Snack", "day": today, "nutrients": draft["nutrients"]}
    saved = patient.post("/api/health/foods/label/log", json=payload)
    assert saved.status_code == 201, saved.text
    row = next(r for r in patient.get("/api/health/workspace").json()["rows"] if r["id"] == saved.json()["id"])
    assert row["amount"] == 250 and row["unit"] == row["reference_basis"] == "ml" and "grams" not in row
    assert row["nutrients"]["sodium"] == 0.3 and row["nutrients"]["fiber"] == 5 and row["nutrients"]["sugars"] == 0
    assert row["nutrients"]["salt"] is None
