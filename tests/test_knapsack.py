
import pytest

from Backend.src.knapsack import value_at_risk, effort_units, plan_protection


def make_item(name, value, effort, level=3):
    return {
        "field": {"name": name},
        "level": level,
        "value_at_risk": value,
        "effort": effort,
    }


def test_value_at_risk():
    config = {
        "wheat": {
            "value_per_acre": 10000,
            "stages": {
                "seedling": {"sensitivity": 0.5}
            },
        }
    }

    field = {
        "crop": "wheat",
        "stage": "seedling",
        "area_acres": 2,
    }

    assert value_at_risk(field, 3, config) == 5000
    assert value_at_risk(field, 2, config) == 2000
    assert value_at_risk(field, 1, config) == 0


def test_effort_units():
    assert effort_units({"area_acres": 0.5}) == 1
    assert effort_units({"area_acres": 1}) == 1
    assert effort_units({"area_acres": 2.3}) == 3
    assert effort_units({"area_acres": 4}) == 4


def test_knapsack_standard_example():
    fields = [
        make_item("Field 1", 60, 1),
        make_item("Field 2", 100, 2),
        make_item("Field 3", 120, 3),
    ]

    result = plan_protection(fields, 5)

    assert [x["field"]["name"] for x in result["protect"]] == [
        "Field 3",
        "Field 2",
    ]

    assert sum(x["value_at_risk"] for x in result["protect"]) == 220


def test_zero_capacity():
    fields = [
        make_item("Wheat", 100, 1),
        make_item("Potato", 200, 2),
    ]

    result = plan_protection(fields, 0)

    assert result["protect"] == []
    assert len(result["skipped"]) == 2


def test_everything_fits():
    fields = [
        make_item("Wheat", 60, 1),
        make_item("Mustard", 100, 2),
        make_item("Potato", 120, 3),
    ]

    result = plan_protection(fields, 10)

    assert len(result["protect"]) == 3
    assert result["skipped"] == []


def test_ties_prefer_earlier_field():
    fields = [
        make_item("Wheat", 100, 1),
        make_item("Mustard", 100, 1),
    ]

    result = plan_protection(fields, 1)

    assert [x["field"]["name"] for x in result["protect"]] == [
        "Wheat"
    ]

    assert len(result["skipped"]) == 1


def test_field_larger_than_capacity():
    fields = [
        make_item("Large field", 500, 6),
        make_item("Small field", 100, 2),
    ]

    result = plan_protection(fields, 3)

    assert [x["field"]["name"] for x in result["protect"]] == [
        "Small field"
    ]

    assert len(result["skipped"]) == 1


def test_watch_fields_are_not_selected():
    fields = [
        make_item("Wheat", 100, 1, level=3),
        make_item("Mustard", 500, 2, level=1),
    ]

    result = plan_protection(fields, 3)

    assert len(result["protect"]) == 1
    assert result["protect"][0]["field"]["name"] == "Wheat"
    assert result["skipped"] == []


def test_negative_area_rejected():
    with pytest.raises(ValueError):
        effort_units({"area_acres": -1})


def test_negative_capacity_rejected():
    with pytest.raises(ValueError):
        plan_protection([], -1)
