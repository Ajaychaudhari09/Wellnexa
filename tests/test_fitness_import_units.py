import pytest
from pydantic import ValidationError

from backend.schemas import FitnessSyncItem

BASE = dict(device_id="device-fixture", idempotency_key="synthetic-unit-01", day="2026-12-04")


@pytest.mark.parametrize(("metric", "value", "unit"), [
    ("steps", 0, "count"), ("distance", 5, "km"), ("active_calories", 90, "kcal"),
    ("active_minutes", 40.5, "min"), ("sleep", 7.5, "hr"), ("weight", 70.5, "kg"),
])
def test_accepted_fitness_units(metric, value, unit):
    assert FitnessSyncItem(**BASE, metric=metric, value=value, unit=unit).value == value


@pytest.mark.parametrize(("metric", "value", "unit"), [
    ("steps", 3.25, "count"), ("sleep", 420, "min"), ("weight", 145, "lb"),
    ("active_minutes", 1441, "min"), ("distance", 0.2, "mi"),
])
def test_mislabeled_fitness_units_and_out_of_range_values_are_rejected(metric, value, unit):
    with pytest.raises(ValidationError):
        FitnessSyncItem(**BASE, metric=metric, value=value, unit=unit)
