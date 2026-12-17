
"""Labour-constrained frost protection planner."""

from math import ceil
from typing import Any


LOSS_FRACTION = {
    3: 0.5,  # DANGER
    2: 0.2,  # WARNING
}

LEVEL_NAMES = {
    "DANGER": 3,
    "WARNING": 2,
    "WATCH": 1,
    "SAFE": 0,
}


def _normalise_level(level: int | str) -> int:
    """Convert a risk level into its numeric representation."""
    if isinstance(level, str):
        try:
            return LEVEL_NAMES[level.upper()]
        except KeyError as exc:
            raise ValueError(f"Unknown risk level: {level}") from exc

    if isinstance(level, int) and level in (0, 1, 2, 3):
        return level

    raise ValueError(f"Invalid risk level: {level}")


def value_at_risk(
    field: dict[str, Any],
    level: int | str,
    config: dict[str, Any],
) -> int:
    """Estimate the monetary value at risk for a field."""
    numeric_level = _normalise_level(level)

    if numeric_level not in LOSS_FRACTION:
        return 0

    crop = field["crop"]
    stage = field["stage"]
    area = float(field["area_acres"])

    crop_config = config[crop]

    # Support both nested and direct stage configuration.
    stage_config = crop_config.get("stages", crop_config)[stage]

    sensitivity = float(stage_config["sensitivity"])
    value_per_acre = float(
        field.get(
            "value_per_acre",
            crop_config["value_per_acre"],
        )
    )

    loss = LOSS_FRACTION[numeric_level] * sensitivity

    return int(round(area * value_per_acre * loss))


def effort_units(field: dict[str, Any]) -> int:
    """Calculate the labour units needed to protect a field."""
    area = float(field["area_acres"])

    if area < 0:
        raise ValueError("Field area cannot be negative.")

    return max(1, ceil(area))


def plan_protection(
    fields_with_risk: list[dict[str, Any]],
    capacity: int,
) -> dict[str, list[dict[str, Any]]]:
    """
    Select fields using 0/1 knapsack DP.

    Each field can either be protected completely or skipped.
    The total effort cannot exceed available labour capacity.
    """
    if capacity < 0:
        raise ValueError("Capacity cannot be negative.")

    if not isinstance(capacity, int):
        raise ValueError("Capacity must be an integer.")

    # Only WARNING and DANGER fields compete for labour.
    candidates = []

    for item in fields_with_risk:
        level = _normalise_level(item["level"])

        if level not in LOSS_FRACTION:
            continue

        value = int(item["value_at_risk"])
        effort = int(item["effort"])

        if value < 0 or effort <= 0:
            raise ValueError("Value must be non-negative and effort positive.")

        candidates.append(item)

    n = len(candidates)

    # dp[i][w] = maximum protected value using first i fields
    # with a labour capacity of w.
    dp = [[0] * (capacity + 1) for _ in range(n + 1)]

    # Build the DP table.
    for i in range(1, n + 1):
        item = candidates[i - 1]
        value = int(item["value_at_risk"])
        effort = int(item["effort"])

        for w in range(capacity + 1):
            # Option 1: Skip the current field.
            dp[i][w] = dp[i - 1][w]

            # Option 2: Protect the current field.
            if effort <= w:
                include_value = (
                    value + dp[i - 1][w - effort]
                )

                # Strictly greater preserves the earlier solution on ties.
                if include_value > dp[i][w]:
                    dp[i][w] = include_value

    # Reconstruct the selected fields.
    protect = []
    skipped = []
    remaining_capacity = capacity

    for i in range(n, 0, -1):
        item = candidates[i - 1]

        if dp[i][remaining_capacity] != dp[i - 1][remaining_capacity]:
            protect.append(item)
            remaining_capacity -= int(item["effort"])
        else:
            skipped.append({
                **item,
                "reason": "not enough labour tonight",
            })

    # Highest monetary value gets priority in the output.
    protect.sort(
        key=lambda item: item["value_at_risk"],
        reverse=True,
    )

    return {
        "protect": protect,
        "skipped": skipped,
    }
