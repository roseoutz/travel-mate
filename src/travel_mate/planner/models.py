"""Planner domain models kept independent from FastAPI schemas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from travel_mate.seed.schema import CityCode, PlaceCategory

ActivityType = Literal["place", "travel", "return"]


@dataclass(frozen=True)
class BasePoint:
    """Accommodation or daily departure point used for routing."""

    name: str
    area_tag: str
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True)
class PlaceActivity:
    """Scheduled visit to a curated place."""

    place_id: str
    name: str
    category: PlaceCategory
    area_tag: str
    start_time: str
    end_time: str
    stay_minutes: int

    type: Literal["place"] = "place"


@dataclass(frozen=True)
class TravelActivity:
    """Travel between two itinerary points."""

    from_name: str
    to: str
    estimated_minutes: int

    type: Literal["travel"] = "travel"


@dataclass(frozen=True)
class ReturnActivity:
    """Return travel back to the day's base point."""

    from_name: str
    to: str
    estimated_minutes: int
    arrival_time: str

    type: Literal["return"] = "return"


@dataclass(frozen=True)
class DayPlan:
    """Generated itinerary for one travel day."""

    day: int
    city: CityCode
    base: BasePoint
    activities: list[PlaceActivity | TravelActivity | ReturnActivity]

