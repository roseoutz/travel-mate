import pytest

from travel_mate.planner.feasibility import (
    FeasibilityError,
    add_minutes,
    assert_place_visit_feasible,
    build_return_block,
    can_visit_place,
    next_feasible_start_time,
)
from travel_mate.seed.catalog import load_city_seed
from travel_mate.seed.schema import PlaceSeed


def test_allows_visit_inside_opening_hours() -> None:
    place = _tokyo_place("tokyo_meiji_jingu")

    assert can_visit_place(place, weekday="monday", start_time="09:30")


def test_rejects_visit_before_opening_hours() -> None:
    place = _tokyo_place("tokyo_meiji_jingu")

    assert not can_visit_place(place, weekday="monday", start_time="08:30")


def test_rejects_visit_after_closing_when_stay_would_overrun() -> None:
    place = _tokyo_place("tokyo_meiji_jingu")

    with pytest.raises(FeasibilityError, match="after_closing"):
        assert_place_visit_feasible(place, weekday="monday", start_time="16:00")


def test_rejects_closed_day() -> None:
    place = next(
        place
        for place in load_city_seed("osaka").places
        if place.id == "osaka_history_museum"
    )

    assert not can_visit_place(place, weekday="tuesday", start_time="10:00")


def test_returns_next_feasible_start_time_from_opening_window() -> None:
    place = _tokyo_place("tokyo_meiji_jingu")

    assert (
        next_feasible_start_time(
            place,
            weekday="monday",
            earliest_start_time="08:00",
        )
        == "09:00"
    )


def test_add_minutes_moves_next_activity_start() -> None:
    assert add_minutes("11:00", 35) == "11:35"


def test_build_return_block_includes_arrival_time() -> None:
    block = build_return_block(
        from_name="Omotesando",
        base_name="Shibuya accommodation",
        departure_time="19:10",
        estimated_minutes=20,
    )

    assert block.type == "return"
    assert block.to == "Shibuya accommodation"
    assert block.arrival_time == "19:30"


def _tokyo_place(place_id: str) -> PlaceSeed:
    return next(place for place in load_city_seed("tokyo").places if place.id == place_id)

