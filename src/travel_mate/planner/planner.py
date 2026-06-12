"""Deterministic itinerary planner for the Travel Mate MVP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from travel_mate.planner.feasibility import (
    add_minutes,
    build_return_block,
    next_feasible_start_time,
)
from travel_mate.planner.models import BasePoint, DayPlan, PlaceActivity, TravelActivity
from travel_mate.planner.travel_time import (
    estimate_area_travel_minutes,
    estimate_inter_city_minutes,
)
from travel_mate.seed.schema import CityCode, PlaceCategory, PlaceSeed, SeedCatalog, TravelTimeSeed

TravelIntensity = Literal["relaxed", "normal", "packed"]

_WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
_TARGET_PLACES_BY_INTENSITY: dict[TravelIntensity, int] = {
    "relaxed": 1,
    "normal": 2,
    "packed": 3,
}
_DAY_START_TIME = "09:00"


class PlannerError(ValueError):
    """Base class for deterministic planner failures."""


class InsufficientPlacesError(PlannerError):
    """Raised when seed data has too few places for requested interests."""


class NoFeasibleItineraryError(PlannerError):
    """Raised when opening hours or closed days prevent scheduling."""


@dataclass(frozen=True)
class CityStayInput:
    """Planner input for one city stay."""

    city: CityCode
    stay_days: int
    base: BasePoint


@dataclass(frozen=True)
class PlannerRequest:
    """Pure planner request independent from API schemas."""

    cities: list[CityStayInput]
    interests: list[PlaceCategory]
    travel_intensity: TravelIntensity


@dataclass(frozen=True)
class ItineraryPlan:
    """Generated itinerary plan."""

    days: list[DayPlan]

    @property
    def total_days(self) -> int:
        return len(self.days)


def generate_itinerary(
    request: PlannerRequest,
    *,
    seed_catalog: SeedCatalog,
    travel_times: TravelTimeSeed,
) -> ItineraryPlan:
    """Generate a deterministic itinerary from curated seed data."""

    if not request.cities:
        raise InsufficientPlacesError("At least one city is required.")

    target_places = _TARGET_PLACES_BY_INTENSITY[request.travel_intensity]
    days: list[DayPlan] = []
    global_day = 1
    previous_city: CityCode | None = None

    for city_stay in request.cities:
        if city_stay.stay_days < 1:
            raise InsufficientPlacesError("stay_days must be greater than zero.")

        city_seed = seed_catalog.cities.get(city_stay.city)
        if city_seed is None:
            raise InsufficientPlacesError(f"Unsupported city: {city_stay.city}.")

        candidates = _candidate_places(city_seed.places, request.interests)
        if not candidates:
            raise InsufficientPlacesError(
                f"No places match requested interests in {city_stay.city}."
            )

        used_place_ids: set[str] = set()
        for city_day in range(1, city_stay.stay_days + 1):
            weekday = _WEEKDAYS[(global_day - 1) % len(_WEEKDAYS)]
            include_inter_city = city_day == 1 and previous_city is not None
            day_plan = _build_day_plan(
                day=global_day,
                city_stay=city_stay,
                weekday=weekday,
                candidates=candidates,
                used_place_ids=used_place_ids,
                target_places=target_places,
                travel_times=travel_times,
                previous_city=previous_city if include_inter_city else None,
            )
            days.append(day_plan)
            global_day += 1

        previous_city = city_stay.city

    return ItineraryPlan(days=days)


def _candidate_places(
    places: list[PlaceSeed],
    interests: list[PlaceCategory],
) -> list[PlaceSeed]:
    requested = set(interests)
    return sorted(
        [
            place
            for place in places
            if place.category in requested or requested.intersection(place.interests)
        ],
        key=lambda place: (place.priority, place.name),
    )


def _build_day_plan(
    *,
    day: int,
    city_stay: CityStayInput,
    weekday: str,
    candidates: list[PlaceSeed],
    used_place_ids: set[str],
    target_places: int,
    travel_times: TravelTimeSeed,
    previous_city: CityCode | None,
) -> DayPlan:
    activities: list[PlaceActivity | TravelActivity] = []
    current_time = _DAY_START_TIME
    current_area = city_stay.base.area_tag
    current_name = city_stay.base.name
    scheduled_count = 0

    if previous_city is not None:
        inter_city_minutes = estimate_inter_city_minutes(
            travel_times,
            from_city=previous_city,
            to_city=city_stay.city,
        )
        if inter_city_minutes > 0:
            activities.append(
                TravelActivity(
                    from_name=previous_city,
                    to=city_stay.base.name,
                    estimated_minutes=inter_city_minutes,
                )
            )
            current_time = add_minutes(current_time, inter_city_minutes)

    for place in candidates:
        if scheduled_count >= target_places:
            break
        if place.id in used_place_ids:
            continue

        travel_minutes = estimate_area_travel_minutes(
            travel_times,
            city=city_stay.city,
            from_area=current_area,
            to_area=place.area_tag,
        )
        arrival_time = add_minutes(current_time, travel_minutes)
        start_time = next_feasible_start_time(
            place,
            weekday=weekday,  # type: ignore[arg-type]
            earliest_start_time=arrival_time,
        )
        if start_time is None:
            continue

        if travel_minutes > 0:
            activities.append(
                TravelActivity(
                    from_name=current_name,
                    to=place.name,
                    estimated_minutes=travel_minutes,
                )
            )

        end_time = add_minutes(start_time, place.recommended_stay_minutes)
        activities.append(
            PlaceActivity(
                place_id=place.id,
                name=place.name,
                category=place.category,
                area_tag=place.area_tag,
                start_time=start_time,
                end_time=end_time,
                stay_minutes=place.recommended_stay_minutes,
            )
        )
        used_place_ids.add(place.id)
        scheduled_count += 1
        current_time = end_time
        current_area = place.area_tag
        current_name = place.name

    if scheduled_count == 0:
        raise NoFeasibleItineraryError(f"No feasible places for day {day}.")

    return_minutes = estimate_area_travel_minutes(
        travel_times,
        city=city_stay.city,
        from_area=current_area,
        to_area=city_stay.base.area_tag,
    )
    return_block = build_return_block(
        from_name=current_name,
        base_name=city_stay.base.name,
        departure_time=current_time,
        estimated_minutes=return_minutes,
    )

    return DayPlan(
        day=day,
        city=city_stay.city,
        base=city_stay.base,
        activities=[*activities, return_block],
    )

