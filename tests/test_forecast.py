
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from Backend.src import forecast


FIXTURE_PATH = (
    Path(__file__).parent
    / "fixtures"
    / "open_meteo_sample.json"
)

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def sample_data():
    with FIXTURE_PATH.open(encoding="utf-8") as file:
        return json.load(file)


@pytest.fixture(autouse=True)
def clear_cache():
    forecast._CACHE.clear()
    yield
    forecast._CACHE.clear()


def test_get_night_forecast(sample_data, monkeypatch):
    monkeypatch.setattr(
        forecast,
        "_fetch_json",
        lambda url: sample_data,
    )

    now = datetime(2026, 12, 18, 16, 0, tzinfo=IST)

    result = forecast.get_night_forecast(
        27.6,
        75.1,
        now,
    )

    assert result["min_temp"] == -3
    assert result["min_hour"] == "02:00"
    assert result["mean_cloud"] == 28.67
    assert result["mean_wind"] == 5.73
    assert result["source"] == "open-meteo"


def test_api_url_parameters():
    from urllib.parse import parse_qs, urlparse

    url = forecast._build_url(27.6, 75.1)
    params = parse_qs(urlparse(url).query)

    assert params["latitude"] == ["27.6"]
    assert params["longitude"] == ["75.1"]

    assert params["hourly"] == [
        "temperature_2m,cloud_cover,wind_speed_10m"
    ]

    assert params["timezone"] == ["Asia/Kolkata"]
    assert params["forecast_days"] == ["2"]


def test_cache_reuses_forecast(sample_data, monkeypatch):
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return sample_data

    monkeypatch.setattr(forecast, "_fetch_json", fake_fetch)

    now = datetime(2026, 12, 18, 16, 0, tzinfo=IST)

    first = forecast.get_night_forecast(27.61, 75.11, now)
    second = forecast.get_night_forecast(27.62, 75.12, now)

    assert first == second
    assert len(calls) == 1


def test_apply_override():
    original = {
        "min_temp": 3,
        "min_hour": "05:00",
        "mean_cloud": 20,
        "mean_wind": 4,
        "source": "open-meteo",
    }

    override = {
        "min_temp": -2,
        "cloud": 15,
        "wind": 3,
    }

    result = forecast.apply_override(original, override)

    assert result["min_temp"] == -2
    assert result["mean_cloud"] == 15
    assert result["mean_wind"] == 3
    assert result["min_hour"] == "05:00"
    assert result["source"] == "simulated"

    # Original forecast must remain unchanged.
    assert original["min_temp"] == 3


def test_override_rejects_missing_values():
    original = {
        "min_temp": 3,
        "min_hour": "05:00",
        "mean_cloud": 20,
        "mean_wind": 4,
        "source": "open-meteo",
    }

    with pytest.raises(ValueError):
        forecast.apply_override(
            original,
            {"min_temp": -2, "cloud": 20},
        )


def test_empty_forecast_window(sample_data):
    sample_data["hourly"]["time"] = [
        "2026-12-18T10:00"
    ]
    sample_data["hourly"]["temperature_2m"] = [5]
    sample_data["hourly"]["cloud_cover"] = [20]
    sample_data["hourly"]["wind_speed_10m"] = [4]

    now = datetime(2026, 12, 18, 16, 0, tzinfo=IST)

    with pytest.raises(forecast.ForecastUnavailable):
        forecast._calculate_night_forecast(sample_data, now)


def test_invalid_coordinates():
    now = datetime(2026, 12, 18, 16, 0, tzinfo=IST)

    with pytest.raises(forecast.ForecastUnavailable):
        forecast.get_night_forecast(100, 75, now)


def test_naive_datetime_assumed_ist(sample_data, monkeypatch):
    monkeypatch.setattr(
        forecast,
        "_fetch_json",
        lambda url: sample_data,
    )

    now = datetime(2026, 12, 18, 16, 0)

    result = forecast.get_night_forecast(27.6, 75.1, now)

    assert result["min_hour"] == "02:00"
def test_retries_on_network_failure(monkeypatch):
    import urllib.error
    import Backend.src.forecast as forecast

    attempts = {"count": 0}

    def failing_urlopen(*args, **kwargs):
        attempts["count"] += 1
        raise urllib.error.URLError("Network unavailable")

    monkeypatch.setattr(forecast, "urlopen", failing_urlopen)
    monkeypatch.setattr(forecast.time, "sleep", lambda _: None)

    with pytest.raises(forecast.ForecastUnavailable):
        forecast._fetch_json("https://example.com")

    assert attempts["count"] == 3