"""Feasibility rules for opening hours, closed days, and return blocks."""

from __future__ import annotations

import re

from travel_mate.planner.models import ReturnActivity
from travel_mate.seed.schema import PlaceSeed, Weekday

_TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_DAY_END_MINUTES = 24 * 60


class FeasibilityError(ValueError):
    """Raised when an itinerary activity cannot satisfy MVP feasibility rules."""


def can_visit_place(
    place: PlaceSeed,
    *,
    weekday: Weekday,
    start_time: str,
    stay_minutes: int | None = None,
) -> bool:
    """Return whether a place can be visited at the requested local time."""

    return infeasibility_reason(
        place,
        weekday=weekday,
        start_time=start_time,
        stay_minutes=stay_minutes,
    ) is None


def infeasibility_reason(
    place: PlaceSeed,
    *,
    weekday: Weekday,
    start_time: str,
    stay_minutes: int | None = None,
) -> str | None:
    """Return the first reason a visit is infeasible, or None when feasible."""

    _validate_time(start_time)
    visit_minutes = stay_minutes or place.recommended_stay_minutes
    if visit_minutes <= 0:
        return "stay_minutes_must_be_positive"

    if weekday in place.closed_days:
        return "closed_day"

    window = place.opening_hours.get(weekday)
    if window is None:
        return "missing_opening_hours"

    start_minutes = to_minutes(start_time)
    end_minutes = start_minutes + visit_minutes
    if end_minutes > _DAY_END_MINUTES:
        return "visit_extends_past_day_end"

    if start_minutes < to_minutes(window.open):
        return "before_opening"

    if end_minutes > to_minutes(window.close):
        return "after_closing"

    return None


def assert_place_visit_feasible(
    place: PlaceSeed,
    *,
    weekday: Weekday,
    start_time: str,
    stay_minutes: int | None = None,
) -> None:
    """Raise FeasibilityError when a place visit violates MVP feasibility rules."""

    reason = infeasibility_reason(
        place,
        weekday=weekday,
        start_time=start_time,
        stay_minutes=stay_minutes,
    )
    if reason is not None:
        raise FeasibilityError(reason)


def next_feasible_start_time(
    place: PlaceSeed,
    *,
    weekday: Weekday,
    earliest_start_time: str,
    stay_minutes: int | None = None,
) -> str | None:
    """Return the earliest feasible HH:MM start time on the given weekday."""

    _validate_time(earliest_start_time)
    if weekday in place.closed_days:
        return None

    window = place.opening_hours.get(weekday)
    if window is None:
        return None

    visit_minutes = stay_minutes or place.recommended_stay_minutes
    earliest = max(to_minutes(earliest_start_time), to_minutes(window.open))
    latest = to_minutes(window.close) - visit_minutes
    if visit_minutes <= 0 or earliest > latest:
        return None

    return to_hhmm(earliest)


def add_minutes(time_value: str, minutes: int) -> str:
    """Add minutes to an HH:MM time and return HH:MM within the same day."""

    _validate_time(time_value)
    if minutes < 0:
        raise ValueError("minutes must be non-negative")

    result = to_minutes(time_value) + minutes
    if result > _DAY_END_MINUTES:
        raise ValueError("result extends past day end")
    return to_hhmm(result)


def build_return_block(
    *,
    from_name: str,
    base_name: str,
    departure_time: str,
    estimated_minutes: int,
) -> ReturnActivity:
    """Build a return block and include its arrival time."""

    if estimated_minutes <= 0:
        raise ValueError("estimated_minutes must be positive")

    return ReturnActivity(
        from_name=from_name,
        to=base_name,
        estimated_minutes=estimated_minutes,
        arrival_time=add_minutes(departure_time, estimated_minutes),
    )


def to_minutes(time_value: str) -> int:
    """Convert HH:MM to minutes from local midnight."""

    _validate_time(time_value)
    hour, minute = time_value.split(":", maxsplit=1)
    return int(hour) * 60 + int(minute)


def to_hhmm(minutes: int) -> str:
    """Convert minutes from local midnight to HH:MM."""

    if minutes < 0 or minutes > _DAY_END_MINUTES:
        raise ValueError("minutes must be within one day")
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}"


def _validate_time(time_value: str) -> None:
    if not _TIME_PATTERN.fullmatch(time_value):
        raise ValueError("time must use HH:MM 24-hour format")

