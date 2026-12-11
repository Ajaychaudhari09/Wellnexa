from datetime import date

from backend.fitness_trends import trend_summary


def fitness(metric, day, value, **extra):
    return {"kind": "fitness", "metric": metric, "day": day, "value": value, **extra}


def test_steps_prefers_latest_health_connect_total_and_counts_days_not_readings():
    result = trend_summary([
        fitness("steps", "2026-11-01", 99),
        fitness("steps", "2026-11-12", 500, created=1),
        fitness("steps", "2026-11-12", 1_000, source="health_connect", synced_at=2),
        fitness("steps", "2026-11-12", 1_500, source="health_connect", synced_at=3),
        fitness("steps", "2026-11-11", 100, created=1),
        fitness("steps", "2026-11-11", 200, created=2),
    ], date(2026, 11, 12))["metrics"]["steps"]
    assert result["count"] == 3
    assert result["latest"] == 1_500
    assert result["observed_days_7d"] == 2
    assert result["moving_avg_7d"] == 900


def test_historical_fitness_data_does_not_appear_in_current_week_average():
    result = trend_summary([
        fitness("weight", "2026-11-03", 65.0, created=1),
        fitness("weight", "2026-11-03", 65.5, created=2),
    ], date(2026, 11, 12))["metrics"]["weight"]
    assert result["latest"] == 65.5
    assert result["count"] == 1
    assert result["observed_days_7d"] == 0
    assert result["moving_avg_7d"] is None


def test_zero_synced_steps_are_an_observed_daily_activity_value():
    result = trend_summary([
        fitness("steps", "2026-11-12", 250, created=1),
        fitness("steps", "2026-11-12", 0, source="health_connect", synced_at=2),
    ], date(2026, 11, 12))["metrics"]["steps"]
    assert result["observed_days_7d"] == 1
    assert result["moving_avg_7d"] == 0
