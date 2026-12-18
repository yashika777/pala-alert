
"""Tests for the Pala Alert evaluation pipeline."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from Backend.src.pipeline import evaluate_farmer, should_send


@pytest.fixture
def farmer():
    return {
        "farmer_id": "12345678",
        "name": "Ramesh",
        "language": "en",
        "labour_units": 3,
    }


@pytest.fixture
def fields():
    return [
        {
            "field_id": "f1",
            "name": "Wheat field",
            "lat": 27.6,
            "lon": 75.1,
            "crop": "wheat",
            "stage": "flowering",
            "area_acres": 2,
            "low_lying": True,
        },
        {
            "field_id": "f2",
            "name": "Mustard field",
            "lat": 27.6,
            "lon": 75.1,
            "crop": "mustard",
            "stage": "vegetative",
            "area_acres": 3,
            "low_lying": False,
        },
        {
            "field_id": "f3",
            "name": "Tomato nursery",
            "lat": 27.6,
            "lon": 75.1,
            "crop": "tomato",
            "stage": "seedling",
            "area_acres": 0.5,
            "low_lying": False,
        },
        {
            "field_id": "f4",
            "name": "Potato field",
            "lat": 27.6,
            "lon": 75.1,
            "crop": "potato",
            "stage": "vegetative",
            "area_acres": 1,
            "low_lying": False,
        },
    ]


@pytest.fixture
def fake_forecast():
    """Return the specified demo forecast without making a network call."""

    def forecast_fn(lat, lon, now_ist):
        return {
            "min_temp": 2.0,
            "min_hour": "05:00",
            "mean_cloud": 10.0,
            "mean_wind": 3.0,
            "source": "test",
        }

    return forecast_fn


def test_demo_scenario_risk_levels(farmer, fields, fake_forecast):
    now = datetime(2026, 12, 18, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

    result = evaluate_farmer(
        farmer=farmer,
        fields=fields,
        now_ist=now,
        forecast_fn=fake_forecast,
    )

    actual_levels = {
        item["field"]["crop"]: item["level_name"]
        for item in result["fields"]
    }

    assert actual_levels == {
        "wheat": "DANGER",
        "mustard": "WATCH",
        "tomato": "DANGER",
        "potato": "WARNING",
    }


def test_demo_scenario_effective_temperatures(
    farmer, fields, fake_forecast
):
    now = datetime(2026, 12, 18, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

    result = evaluate_farmer(
        farmer, fields, now, forecast_fn=fake_forecast
    )

    actual_temperatures = {
        item["field"]["crop"]: item["effective_min"]
        for item in result["fields"]
    }

    assert actual_temperatures == {
        "wheat": -1.0,
        "mustard": 0.0,
        "tomato": 0.0,
        "potato": 0.0,
    }


def test_only_warning_and_danger_fields_enter_plan(
    farmer, fields, fake_forecast
):
    now = datetime(2026, 12, 18, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

    result = evaluate_farmer(
        farmer, fields, now, forecast_fn=fake_forecast
    )

    planned_crops = {
        item["field"]["crop"]
        for item in (
            result["plan"]["protect"] + result["plan"]["skipped"]
        )
    }

    assert "mustard" not in planned_crops
    assert planned_crops == {"wheat", "tomato", "potato"}


def test_pipeline_builds_message(farmer, fields, fake_forecast):
    now = datetime(2026, 12, 18, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

    result = evaluate_farmer(
        farmer, fields, now, forecast_fn=fake_forecast
    )

    assert result["message"]["text"]
    assert result["message"]["speech_text"]
    assert result["message_preview"] == result["message"]["text"]
    assert result["simulated"] is False


def test_override_marks_result_as_simulated(farmer, fields, fake_forecast):
    now = datetime(2026, 12, 18, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata"))

    result = evaluate_farmer(
        farmer,
        fields,
        now,
        override={
            "min_temp": 2,
            "cloud": 10,
            "wind": 3,
        },
        forecast_fn=fake_forecast,
    )

    assert result["simulated"] is True


@pytest.mark.parametrize(
    ("today", "previous", "expected"),
    [
        (0, 0, False),  # SAFE
        (1, 0, False),  # WATCH
        (2, 0, True),   # First WARNING
        (3, 0, True),   # First DANGER
        (2, 2, False),  # Same WARNING again
        (3, 2, True),   # WARNING worsened to DANGER
        (2, 3, False),  # Risk improved
        (3, 3, False),  # Same DANGER again
    ],
)
def test_should_send(today, previous, expected):
    assert should_send(today, previous) is expected
