"""Pydantic schemas for the itinerary generation API contract."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field


class CityCode(StrEnum):
    """Japan city codes supported by the MVP."""

    TOKYO = "tokyo"
    OSAKA = "osaka"
    KYOTO = "kyoto"


class Interest(StrEnum):
    """Travel interests supported by the MVP."""

    FOOD = "food"
    SHOPPING = "shopping"
    CULTURE = "culture"
    LANDMARK = "landmark"
    NATURE = "nature"


class TravelIntensity(StrEnum):
    """Travel intensity values supported by the MVP."""

    RELAXED = "relaxed"
    NORMAL = "normal"
    PACKED = "packed"


SUPPORTED_CITIES: tuple[str, ...] = tuple(city.value for city in CityCode)
SUPPORTED_INTERESTS: tuple[str, ...] = tuple(interest.value for interest in Interest)
SUPPORTED_TRAVEL_INTENSITIES: tuple[str, ...] = tuple(
    intensity.value for intensity in TravelIntensity
)


class APIModel(BaseModel):
    """Base model for API schemas with JSON aliases and strict shape checks."""

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        use_enum_values=True,
    )


class BasePointRequest(APIModel):
    """Accommodation or daily start point for a city stay."""

    name: str = Field(min_length=1)
    area_tag: str = Field(alias="areaTag", min_length=1)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class CityStayRequest(APIModel):
    """Requested stay information for one Japanese city."""

    code: CityCode
    stay_days: int = Field(alias="stayDays", ge=1)
    base: BasePointRequest


class GenerateItineraryRequest(APIModel):
    """Request body for `POST /api/v1/itineraries/generate`."""

    cities: list[CityStayRequest] = Field(min_length=1)
    interests: list[Interest] = Field(min_length=1)
    travel_intensity: TravelIntensity = Field(alias="travelIntensity")


class BasePointResponse(APIModel):
    """Base point echoed on generated day plans."""

    name: str
    area_tag: str = Field(alias="areaTag")


class ItinerarySummary(APIModel):
    """High-level summary of generated itinerary inputs."""

    total_days: int = Field(alias="totalDays", ge=1)
    cities: list[CityCode] = Field(min_length=1)
    interests: list[Interest] = Field(min_length=1)
    travel_intensity: TravelIntensity = Field(alias="travelIntensity")


class PlaceActivity(APIModel):
    """A visit to a curated seed place."""

    type: Literal["place"]
    place_id: str = Field(alias="placeId", min_length=1)
    name: str = Field(min_length=1)
    category: Interest
    area_tag: str = Field(alias="areaTag", min_length=1)
    start_time: str = Field(alias="startTime", pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(alias="endTime", pattern=r"^\d{2}:\d{2}$")
    stay_minutes: int = Field(alias="stayMinutes", ge=1)


class TravelActivity(APIModel):
    """Travel time between two itinerary points."""

    type: Literal["travel"]
    from_: str = Field(alias="from", min_length=1)
    to: str = Field(min_length=1)
    estimated_minutes: int = Field(alias="estimatedMinutes", ge=1)


class ReturnActivity(APIModel):
    """Return travel back to the day's base point."""

    type: Literal["return"]
    from_: str = Field(alias="from", min_length=1)
    to: str = Field(min_length=1)
    estimated_minutes: int = Field(alias="estimatedMinutes", ge=1)
    arrival_time: str = Field(alias="arrivalTime", pattern=r"^\d{2}:\d{2}$")


ItineraryActivity = Annotated[
    PlaceActivity | TravelActivity | ReturnActivity,
    Field(discriminator="type"),
]


class FeasibilityResponse(APIModel):
    """Flags showing which MVP feasibility checks were applied."""

    opening_hours_checked: bool = Field(alias="openingHoursChecked")
    closed_days_checked: bool = Field(alias="closedDaysChecked")
    travel_times_included: bool = Field(alias="travelTimesIncluded")
    returns_to_base: bool = Field(alias="returnsToBase")


class DayItinerary(APIModel):
    """Generated itinerary for one travel day."""

    day: int = Field(ge=1)
    city: CityCode
    base: BasePointResponse
    activities: list[ItineraryActivity] = Field(min_length=1)
    feasibility: FeasibilityResponse


class GenerateItineraryData(APIModel):
    """Data payload for a successful itinerary generation response."""

    itinerary_id: str = Field(alias="itineraryId", min_length=1)
    summary: ItinerarySummary
    days: list[DayItinerary] = Field(min_length=1)


DataT = TypeVar("DataT")


class SuccessResponse(APIModel, Generic[DataT]):
    """Common success response wrapper."""

    success: Literal[True] = True
    data: DataT


class ErrorBody(APIModel):
    """Common error body."""

    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    details: dict[str, Any] | None = None


class ErrorResponse(APIModel):
    """Common error response wrapper."""

    success: Literal[False] = False
    error: ErrorBody


class GenerateItineraryResponse(SuccessResponse[GenerateItineraryData]):
    """Success response for generated itineraries."""


CommonResponse = GenerateItineraryResponse | ErrorResponse
