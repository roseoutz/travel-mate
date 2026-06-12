"""Pydantic schemas for curated seed data."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CityCode = Literal["tokyo", "osaka", "kyoto"]
PlaceCategory = Literal["food", "shopping", "culture", "landmark", "nature"]
Weekday = Literal[
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]
PositiveMinutes = Annotated[int, Field(gt=0)]

SUPPORTED_CITY_CODES: tuple[CityCode, ...] = ("tokyo", "osaka", "kyoto")
SUPPORTED_CATEGORIES: tuple[PlaceCategory, ...] = (
    "food",
    "shopping",
    "culture",
    "landmark",
    "nature",
)

_TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class OpeningWindow(BaseModel):
    """Single-day opening window in local city time."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    open: str
    close: str

    @field_validator("open", "close")
    @classmethod
    def validate_hhmm(cls, value: str) -> str:
        if not _TIME_PATTERN.fullmatch(value):
            raise ValueError("time must use HH:MM 24-hour format")
        return value

    @model_validator(mode="after")
    def validate_chronological_order(self) -> OpeningWindow:
        if _to_minutes(self.open) >= _to_minutes(self.close):
            raise ValueError("opening time must be before closing time")
        return self


class PlaceSeed(BaseModel):
    """Curated point-of-interest seed used by the planner."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    city: CityCode
    name: str = Field(min_length=1)
    category: PlaceCategory
    interests: list[PlaceCategory] = Field(min_length=1)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    area_tag: str = Field(alias="areaTag", min_length=1)
    recommended_stay_minutes: PositiveMinutes = Field(alias="recommendedStayMinutes")
    opening_hours: dict[Weekday, OpeningWindow] = Field(alias="openingHours", min_length=1)
    closed_days: list[Weekday] = Field(default_factory=list, alias="closedDays")
    priority: int = Field(default=100, ge=0)
    notes: str | None = None

    @field_validator("closed_days")
    @classmethod
    def validate_unique_closed_days(cls, value: list[Weekday]) -> list[Weekday]:
        if len(value) != len(set(value)):
            raise ValueError("closedDays must not contain duplicate weekdays")
        return value


class CityPlaceSeed(BaseModel):
    """Place catalog for a supported city."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    city: CityCode
    places: list[PlaceSeed] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_city_consistency(self) -> CityPlaceSeed:
        ids = [place.id for place in self.places]
        if len(ids) != len(set(ids)):
            raise ValueError("place ids must be unique within a city seed")
        mismatched = [place.id for place in self.places if place.city != self.city]
        if mismatched:
            raise ValueError(f"places must match city {self.city}: {mismatched}")
        return self


class SeedCatalog(BaseModel):
    """Loaded curated seed catalog keyed by city code."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    cities: dict[CityCode, CityPlaceSeed]


class TravelTimeSeed(BaseModel):
    """Seed travel-time matrix in minutes."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid", frozen=True)

    city_area_minutes: dict[CityCode, dict[str, dict[str, PositiveMinutes]]] = Field(
        alias="cityAreaMinutes"
    )
    inter_city_minutes: dict[CityCode, dict[CityCode, PositiveMinutes]] = Field(
        alias="interCityMinutes"
    )


def _to_minutes(value: str) -> int:
    hour, minute = value.split(":", maxsplit=1)
    return int(hour) * 60 + int(minute)
