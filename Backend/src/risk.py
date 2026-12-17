"""Frost-risk calculations for Pala Alert"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).resolve().parent / "config" / "crops.json"


def load_crop_config(path: Path = _CONFIG_PATH) -> dict[str, Any]:
    """Load and validate the crop configuration JSON."""
    try:
        with path.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except (OSError, json.JSONDecodeError) as exc:
        logger.exception("Unable to load crop configuration from %s", path)
        raise RuntimeError(f"Could not load crop configuration: {path}") from exc

    if not isinstance(config, dict) or not config:
        raise ValueError("Crop configuration must be a non-empty JSON object.")
    return config


CROP_CONFIG = load_crop_config()


def night_adjustments(
    cloud: float, wind: float, low_lying: bool
) -> tuple[float, float]:
    radiative_adj = (
        2.0
        if cloud <= 30 and wind <= 6
        else 1.0
        if (cloud <= 30) != (wind <= 6)
        else 0.0
    )
    lowlying_adj = 1.0 if low_lying else 0.0
    return radiative_adj, lowlying_adj


def effective_min(
    forecast_min: float, cloud: float, wind: float, low_lying: bool
) -> float:
    radiative_adj, lowlying_adj = night_adjustments(cloud, wind, low_lying)
    return forecast_min - radiative_adj - lowlying_adj


def risk_level(
    effective_min: float,
    crop: str,
    stage: str,
    config: dict[str, Any],
) -> tuple[int, str, float]:
    try:
        crop_config = config[crop.lower()]
        stage_config = crop_config["stages"][stage.lower()]
        damage_temp = float(stage_config["damage_temp_c"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            f"Unknown crop/stage configuration: crop={crop!r}, stage={stage!r}"
        ) from exc

    margin = float(effective_min) - damage_temp
    if margin <= 0:
        return 3, "DANGER", margin
    if margin <= 1.5:
        return 2, "WARNING", margin
    if margin <= 3:
        return 1, "WATCH", margin
    return 0, "SAFE", margin
