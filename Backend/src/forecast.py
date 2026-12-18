
"""Fetch and process hourly weather forecasts from Open-Meteo."""

import json
import logging
import math
import time
from datetime import date, datetime, time as datetime_time, timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


logger = logging.getLogger(__name__)

BASE_URL = "https://api.open-meteo.com/v1/forecast"
TIMEZONE = ZoneInfo("Asia/Kolkata")

TIMEOUT_SECONDS = 5
MAX_RETRIES = 2
CACHE_TTL_SECONDS = 1800  # 30 minutes

HOURLY_VARIABLES = (
    "temperature_2m",
    "cloud_cover",
    "wind_speed_10m",
)

_CACHE: dict[
    tuple[float, float, date],
    tuple[float, dict[str, Any]],
] = {}


class ForecastUnavailable(Exception):
    """Raised when a usable weather forecast cannot be obtained."""

def _normalise_datetime(now_ist: datetime) -> datetime:
    """Convert the supplied datetime to Asia/Kolkata."""
    if not isinstance(now_ist, datetime):
        raise TypeError("now_ist must be a datetime object.")

    if now_ist.tzinfo is None:
        return now_ist.replace(tzinfo=TIMEZONE)

    return now_ist.astimezone(TIMEZONE)


def _build_url(lat: float, lon: float) -> str:
    """Build the Open-Meteo forecast URL."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "Asia/Kolkata",
        "forecast_days": 2,
    }

    return f"{BASE_URL}?{urlencode(params)}"


def _fetch_json(url: str) -> dict[str, Any]:
    """Fetch JSON with a five-second timeout and two retries."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            request = Request(
                url,
                headers={"User-Agent": "PalaAlert/1.0"},
            )

            with urlopen(
                request,
                timeout=TIMEOUT_SECONDS,
            ) as response:
                data = json.loads(response.read().decode("utf-8"))

            if not isinstance(data, dict):
                raise ValueError("API response must be a JSON object.")

            return data

        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            ValueError,
        ) as exc:
            logger.warning(
                "Forecast request failed (attempt %d/%d): %s",
                attempt + 1,
                MAX_RETRIES + 1,
                exc,
            )

            if attempt < MAX_RETRIES:
                time.sleep(0.25 * (attempt + 1))

    raise ForecastUnavailable(
        "Open-Meteo forecast unavailable after retries."
    )


def _calculate_night_forecast(
    data: dict[str, Any],
    now_ist: datetime,
) -> dict[str, Any]:
    """Extract minimum temperature and weather averages for the night."""
    try:
        hourly = data["hourly"]

        times = hourly["time"]
        temperatures = hourly["temperature_2m"]
        clouds = hourly["cloud_cover"]
        winds = hourly["wind_speed_10m"]

    except (KeyError, TypeError) as exc:
        raise ForecastUnavailable(
            "Open-Meteo response is missing hourly data."
        ) from exc

    if not (
        len(times) == len(temperatures)
        == len(clouds) == len(winds)
    ):
        raise ForecastUnavailable(
            "Hourly forecast arrays have different lengths."
        )

    night_start = datetime.combine(
        now_ist.date(),
        datetime_time(18, 0),
        tzinfo=TIMEZONE,
    )

    night_end = datetime.combine(
        now_ist.date() + timedelta(days=1),
        datetime_time(8, 0),
        tzinfo=TIMEZONE,
    )

    valid_hours = []

    for timestamp, temp, cloud, wind in zip(
        times, temperatures, clouds, winds
    ):
        try:
            hour = datetime.fromisoformat(timestamp)

            if hour.tzinfo is None:
                hour = hour.replace(tzinfo=TIMEZONE)
            else:
                hour = hour.astimezone(TIMEZONE)

            if not night_start <= hour <= night_end:
                continue

            if temp is None or cloud is None or wind is None:
                continue

            temp = float(temp)
            cloud = float(cloud)
            wind = float(wind)

            if not all(map(math.isfinite, (temp, cloud, wind))):
                continue

            if not 0 <= cloud <= 100 or wind < 0:
                continue

            valid_hours.append((hour, temp, cloud, wind))

        except (ValueError, TypeError, OverflowError):
            continue

    if not valid_hours:
        raise ForecastUnavailable(
            "No valid hourly data found in the night window."
        )

    min_entry = min(valid_hours, key=lambda item: item[1])

    mean_cloud = sum(
        entry[2] for entry in valid_hours
    ) / len(valid_hours)

    mean_wind = sum(
        entry[3] for entry in valid_hours
    ) / len(valid_hours)

    return {
        "min_temp": round(min_entry[1], 2),
        "min_hour": min_entry[0].strftime("%H:%M"),
        "mean_cloud": round(mean_cloud, 2),
        "mean_wind": round(mean_wind, 2),
        "source": "open-meteo",
    }


def get_night_forecast(
    lat: float,
    lon: float,
    now_ist: datetime,
) -> dict[str, Any]:
    """
    Return the upcoming night's minimum temperature and weather averages.

    The night window is 18:00 today to 08:00 tomorrow in IST.
    """
    try:
        lat = float(lat)
        lon = float(lon)

        if not (
            math.isfinite(lat)
            and math.isfinite(lon)
            and -90 <= lat <= 90
            and -180 <= lon <= 180
        ):
            raise ValueError("Invalid latitude or longitude.")

        local_now = _normalise_datetime(now_ist)

        cache_key = (
            round(lat, 1),
            round(lon, 1),
            local_now.date(),
        )

        cached = _CACHE.get(cache_key)

        if cached is not None:
            cached_at, result = cached

            if time.monotonic() - cached_at < CACHE_TTL_SECONDS:
                logger.info("Using cached forecast for %s", cache_key)
                return result.copy()

            del _CACHE[cache_key]

        url = _build_url(lat, lon)
        data = _fetch_json(url)

        result = _calculate_night_forecast(data, local_now)

        _CACHE[cache_key] = (time.monotonic(), result.copy())

        logger.info(
            "Forecast calculated for %.2f, %.2f",
            lat,
            lon,
        )

        return result

    except ForecastUnavailable:
        raise

    except (ValueError, TypeError, KeyError) as exc:
        logger.exception("Invalid forecast input or data.")
        raise ForecastUnavailable(
            "Could not process the weather forecast."
        ) from exc


def apply_override(
    forecast: dict[str, Any],
    override: dict[str, Any],
) -> dict[str, Any]:
    """
    Replace forecast weather values with simulated demo values.

    The forecast's minimum-temperature hour is retained because
    the demo override does not specify a different hour.
    """
    required = ("min_temp", "cloud", "wind")

    if not isinstance(override, dict):
        raise ValueError("Override must be a dictionary.")

    if not isinstance(forecast, dict):
        raise ValueError("Forecast must be a dictionary.")

    if any(key not in override for key in required):
        raise ValueError(
            "Override requires min_temp, cloud and wind."
        )

    try:
        min_temp = float(override["min_temp"])
        cloud = float(override["cloud"])
        wind = float(override["wind"])

        if not all(map(math.isfinite, (min_temp, cloud, wind))):
            raise ValueError("Override values must be finite.")

        if not 0 <= cloud <= 100 or wind < 0:
            raise ValueError("Invalid cloud or wind value.")

        if "min_hour" not in forecast:
            raise ValueError("Forecast is missing min_hour.")

    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid forecast override: {exc}") from exc

    simulated = forecast.copy()

    simulated.update({
        "min_temp": min_temp,
        "mean_cloud": cloud,
        "mean_wind": wind,
        "source": "simulated",
    })

    return simulated
