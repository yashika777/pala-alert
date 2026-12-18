
"""Orchestrate forecast, frost risk, labour planning and alert messages."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable

from Backend.src.forecast import apply_override, get_night_forecast
from Backend.src.knapsack import effort_units, plan_protection, value_at_risk
from Backend.src.message import build_alert
from Backend.src.risk import CROP_CONFIG, effective_min, risk_level

logger = logging.getLogger(__name__)

ForecastFunction = Callable[[float, float, datetime], dict[str, Any]]


def should_send(level_today: int, max_level_sent: int) -> bool:
    """Send only WARNING or DANGER when the risk exceeds the previous alert."""
    return level_today >= 2 and level_today > max_level_sent


def evaluate_farmer(
    farmer: dict[str, Any],
    fields: list[dict[str, Any]],
    now_ist: datetime,
    override: dict[str, float] | None = None,
    forecast_fn: ForecastFunction = get_night_forecast,
) -> dict[str, Any]:
    """
    Evaluate all farmer fields and build a prioritised frost alert.

    The forecast function is injectable so tests can run without network access.
    """
    if not fields:
        raise ValueError("A farmer must have at least one field.")

    language = str(farmer.get("language", "hi")).lower()
    if language not in ("hi", "en"):
        language = "hi"

    config = CROP_CONFIG
    evaluated_fields: list[dict[str, Any]] = []
    planning_items: list[dict[str, Any]] = []
    field_forecasts: list[dict[str, Any]] = []

    for original_field in fields:
        field = dict(original_field)

        try:
            latitude = float(field["lat"])
            longitude = float(field["lon"])
            crop = str(field["crop"]).lower()
            stage = str(field["stage"]).lower()
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Field is missing valid coordinates, crop or stage: {field}"
            ) from exc

        # Get a forecast for this field's own location.
        forecast = forecast_fn(latitude, longitude, now_ist)

        if override is not None:
            forecast = apply_override(forecast, override)

        forecast_min = float(forecast["min_temp"])
        cloud = float(forecast["mean_cloud"])
        wind = float(forecast["mean_wind"])

        adjusted_min = effective_min(
            forecast_min=forecast_min,
            cloud=cloud,
            wind=wind,
            low_lying=bool(field.get("low_lying", False)),
        )

        level, level_name, margin = risk_level(
            effective_min=adjusted_min,
            crop=crop,
            stage=stage,
            config=config,
        )

        crop_config = config[crop]
        stage_config = crop_config["stages"][stage]

        # A field-specific value overrides the crop's default value.
        field_for_value = dict(field)
        field_for_value.setdefault(
            "value_per_acre",
            crop_config["value_per_acre"],
        )

        risk_item = {
            "field": field,
            "level": level,
            "level_name": level_name,
            "effective_min": round(adjusted_min, 2),
            "forecast_min": forecast_min,
            "min_hour": forecast["min_hour"],
            "mean_cloud": cloud,
            "mean_wind": wind,
            "margin": round(margin, 2),
            "action": stage_config["actions"][language],
        }

        # Only WARNING and DANGER fields enter the labour planner.
        if level >= 2:
            risk_item["value_at_risk"] = value_at_risk(
                field_for_value,
                level,
                config,
            )
            risk_item["effort"] = effort_units(field)

            planning_items.append({
                **risk_item,
                "field": field,
            })

        evaluated_fields.append(risk_item)
        field_forecasts.append(forecast)

    capacity = int(farmer.get("labour_units", 3))

    plan = plan_protection(
        planning_items,
        capacity,
    )

    # The planner returns selected and skipped planning items.
    # Keep the action attached to each item for message generation.
    protected = plan.get("protect", [])
    skipped = plan.get("skipped", [])

    # Choose the lowest forecast temperature for the farmer-level message.
    coldest_forecast = min(
        field_forecasts,
        key=lambda item: float(item["min_temp"]),
    )

    message_input = {
        "min_temp": coldest_forecast["min_temp"],
        "min_hour": coldest_forecast["min_hour"],
        "protect": protected,
        "skipped": skipped,
    }

    message = build_alert(
        farmer=farmer,
        result=message_input,
        lang=language,
    )

    highest_level = max(
        item["level"] for item in evaluated_fields
    )

    logger.info(
        "Evaluated farmer %s: %d fields, highest risk level %d",
        farmer.get("farmer_id", "unknown"),
        len(evaluated_fields),
        highest_level,
    )

    return {
        "fields": evaluated_fields,
        "plan": {
            "protect": protected,
            "skipped": skipped,
        },
        "highest_level": highest_level,
        "highest_level_name": next(
            item["level_name"]
            for item in evaluated_fields
            if item["level"] == highest_level
        ),
        "forecast": coldest_forecast,
        "message": message,
        "message_preview": message["text"],
        "speech_text": message["speech_text"],
        "simulated": override is not None,
    }
