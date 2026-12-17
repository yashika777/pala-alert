"""Unit tests for the Pala Alert frost-risk engine."""

import pytest

from Backend.src.risk import CROP_CONFIG, effective_min, night_adjustments, risk_level


def test_clear_calm_night_applies_two_degree_radiative_adjustment():
    assert night_adjustments(cloud=20, wind=4, low_lying=False) == (2.0, 0.0)
    assert effective_min(3, cloud=20, wind=4, low_lying=False) == 1


def test_cloudy_windy_night_has_no_radiative_adjustment():
    assert night_adjustments(cloud=80, wind=12, low_lying=False) == (0.0, 0.0)
    assert effective_min(3, cloud=80, wind=12, low_lying=False) == 3


def test_low_lying_field_gets_one_degree_adjustment():
    assert night_adjustments(cloud=80, wind=12, low_lying=True) == (0.0, 1.0)
    assert effective_min(3, cloud=80, wind=12, low_lying=True) == 2


@pytest.mark.parametrize(
    ("margin", "expected"),
    [
        (0.0, (3, "DANGER")),
        (1.5, (2, "WARNING")),
        (3.0, (1, "WATCH")),
    ],
)
def test_risk_level_boundaries(margin, expected):
    # Wheat vegetative damage threshold is -3 °C, so effective_min = -3 + margin.
    level, name, actual_margin = risk_level(
        effective_min=-3 + margin,
        crop="wheat",
        stage="vegetative",
        config=CROP_CONFIG,
    )
    assert (level, name) == expected
    assert actual_margin == pytest.approx(margin)


def test_margin_above_three_is_safe():
    level, name, margin = risk_level(
        effective_min=0.01,
        crop="wheat",
        stage="vegetative",
        config=CROP_CONFIG,
    )
    assert (level, name) == (0, "SAFE")
    assert margin == pytest.approx(3.01)


def test_unknown_crop_or_stage_raises_clear_error():
    with pytest.raises(ValueError, match="Unknown crop/stage"):
        risk_level(0, "rice", "seedling", CROP_CONFIG)
