from datetime import date, timedelta
from fastapi.testclient import TestClient

from backend import ml, nlp
from backend.main import app


def test_nlp_medical_aliases_and_hinglish_food():
    assert nlp.normalize_medical_term("hb") == "Hemoglobin"
    assert nlp.normalize_medical_term("FBS") == "Fasting glucose"
    assert nlp.normalize_medical_term("bp") == "Blood pressure"

    today = date(2026, 12, 1)
    past = nlp.parse_relative_date_time("Book doctor yesterday at 6 pm", today)
    assert past["is_past"] is True
    assert past["date"] == "2026-11-30"
    assert past["time"] == "18:00"

    from backend.health import FOODS
    parsed = nlp.parse_food_text("ek roti, do anda aur 100g paneer", FOODS)
    names = {item["food"] for item in parsed["items"]}
    assert "Roti (whole wheat)" in names
    assert "Whole egg" in names
    assert "Paneer" in names


def test_ml_intent_allergy_filter_and_trends():
    metrics = ml.INTENT_CLASSIFIER.metrics
    assert metrics["held_out_accuracy"] >= 0.75
    assert metrics["held_out_macro_f1"] >= 0.7

    pred = ml.INTENT_CLASSIFIER.predict("book an appointment with doctor tomorrow")
    assert pred["intent"] == "book_appointment"

    unknown = ml.INTENT_CLASSIFIER.predict("xyzzy qwerty asdfgh")
    assert unknown["intent"] == "unknown" and unknown["fallback"] is True

    from backend.health import FOODS
    ranked = ml.rank_foods_for_user(list(FOODS.values()), diet="vegetarian", allergies=["Peanut", "Dairy"], target_kcal=1800)
    for item in ranked:
        assert "peanut" not in item.get("allergens", "").lower()
        assert "dairy" not in item.get("allergens", "").lower()
        assert "paneer" not in item["name"].lower()

    rows = [
        {"kind": "vital", "metric": "systolic", "day": f"2026-11-0{i}", "value": v, "created": i}
        for i, v in enumerate([118, 120, 119, 121, 120, 122, 168], 1)
    ]
    trends = ml.analyze_trends(rows)
    sys_trend = trends["metrics"]["systolic"]
    assert sys_trend["count"] == 7
    assert sys_trend["direction"] == "upward"
    assert len(sys_trend["anomalies"]) == 1
    assert sys_trend["anomalies"][0]["value"] == 168.0


def test_android_device_sync_deduplication_and_revocation():
    with TestClient(app) as client:
        headers = {"X-WellNexa-Request": "1"}
        r = client.post("/api/auth/register", json={
            "name": "Sync Test Patient",
            "email": "synctest@example.com",
            "password": "StrongPassword!234",
            "role": "patient",
        }, headers=headers)
        assert r.status_code == 201

        # Workspace includes profile completeness and energy balance
        ws = client.get("/api/health/workspace")
        assert ws.status_code == 200
        ws_json = ws.json()
        assert "completeness_percent" in ws_json["indicators"]
        assert "energy_balance" in ws_json
        assert "estimated_bmr" in ws_json["energy_balance"]

        # ML status & analytics endpoints
        ml_res = client.get("/api/education/ml-status")
        assert ml_res.status_code == 200
        assert ml_res.json()["model_version"] == ml.MODEL_VERSION

        tr_res = client.get("/api/health/analytics/trends")
        assert tr_res.status_code == 200
        assert "metrics" in tr_res.json()

        well_res = client.get("/api/health/wellness/summary")
        assert well_res.status_code == 200
        assert "days_logged" in well_res.json()

        # Register Android device
        dev_payload = {
            "device_id": "android-test-001",
            "device_name": "Pixel 8 Demo",
            "platform": "android",
            "os_version": "Android 15",
            "app_version": "1.0.0",
        }
        reg = client.post("/api/health/devices", json=dev_payload, headers=headers)
        assert reg.status_code == 201

        today_str = ws_json["today"]
        # Sync 5000 steps, then updated 7500 steps for same day/source -> must update, not sum to 12500
        s1 = client.post("/api/health/sync/fitness", json={
            "records": [{
                "idempotency_key": "k-steps-1",
                "device_id": "android-test-001",
                "source": "health_connect",
                "metric": "steps",
                "value": 5000,
                "unit": "count",
                "day": today_str,
            }]
        }, headers=headers)
        assert s1.status_code == 200
        assert s1.json()["accepted"] == 1

        # Replay same idempotency key -> deduplicated
        s1_dup = client.post("/api/health/sync/fitness", json={
            "records": [{
                "idempotency_key": "k-steps-1",
                "device_id": "android-test-001",
                "source": "health_connect",
                "metric": "steps",
                "value": 5000,
                "unit": "count",
                "day": today_str,
            }]
        }, headers=headers)
        assert s1_dup.status_code == 200
        assert s1_dup.json()["deduplicated"] == 1

        # Sync updated aggregate 7500 -> updates existing health_connect entry for today
        s2 = client.post("/api/health/sync/fitness", json={
            "records": [{
                "idempotency_key": "k-steps-2",
                "device_id": "android-test-001",
                "source": "health_connect",
                "metric": "steps",
                "value": 7500,
                "unit": "count",
                "day": today_str,
            }]
        }, headers=headers)
        assert s2.status_code == 200
        assert s2.json()["accepted"] == 1

        ws_after = client.get("/api/health/workspace").json()
        hc_steps = [r for r in ws_after["rows"] if r["kind"] == "fitness" and r.get("source") == "health_connect" and r.get("metric") == "steps" and r.get("day") == today_str]
        assert len(hc_steps) == 1
        assert hc_steps[0]["value"] == 7500

        # Revoke device and verify subsequent sync is rejected with 403
        rev = client.delete("/api/health/devices/android-test-001", headers=headers)
        assert rev.status_code == 200
        s3 = client.post("/api/health/sync/fitness", json={
            "records": [{
                "idempotency_key": "k-steps-3",
                "device_id": "android-test-001",
                "source": "health_connect",
                "metric": "steps",
                "value": 8000,
                "unit": "count",
                "day": today_str,
            }]
        }, headers=headers)
        assert s3.status_code == 403
