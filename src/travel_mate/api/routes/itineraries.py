"""Itinerary generation API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from travel_mate.api.dependencies import get_current_principal
from travel_mate.api.error_handlers import APIError, ErrorCode
from travel_mate.auth.models import Principal
from travel_mate.planner.models import BasePoint, PlaceActivity, ReturnActivity, TravelActivity
from travel_mate.planner.planner import (
    CityStayInput,
    InsufficientPlacesError,
    NoFeasibleItineraryError,
    PlannerRequest,
    generate_itinerary,
)
from travel_mate.schemas import (
    BasePointResponse,
    DayItinerary,
    FeasibilityResponse,
    GenerateItineraryData,
    GenerateItineraryRequest,
    GenerateItineraryResponse,
    ItinerarySummary,
)
from travel_mate.seed.catalog import load_seed_catalog, load_travel_time_seed

router = APIRouter(prefix="/api/v1/itineraries", tags=["itineraries"])


@router.post("/generate", response_model=GenerateItineraryResponse)
def generate_itinerary_endpoint(
    request: GenerateItineraryRequest,
    _principal: Principal = Depends(get_current_principal),
) -> GenerateItineraryResponse:
    """Generate an executable Japan travel itinerary."""

    try:
        planner_request = _to_planner_request(request)
        plan = generate_itinerary(
            planner_request,
            seed_catalog=load_seed_catalog(),
            travel_times=load_travel_time_seed(),
        )
    except InsufficientPlacesError as exc:
        raise APIError(ErrorCode.INSUFFICIENT_PLACES, str(exc)) from exc
    except NoFeasibleItineraryError as exc:
        raise APIError(ErrorCode.NO_FEASIBLE_ITINERARY, str(exc)) from exc

    return _to_response(request, plan.days)


def _to_planner_request(request: GenerateItineraryRequest) -> PlannerRequest:
    return PlannerRequest(
        cities=[
            CityStayInput(
                city=city.code,
                stay_days=city.stay_days,
                base=BasePoint(
                    name=city.base.name,
                    area_tag=city.base.area_tag,
                    latitude=city.base.latitude,
                    longitude=city.base.longitude,
                ),
            )
            for city in request.cities
        ],
        interests=list(request.interests),
        travel_intensity=request.travel_intensity,
    )


def _to_response(
    request: GenerateItineraryRequest,
    day_plans: list,
) -> GenerateItineraryResponse:
    return GenerateItineraryResponse(
        data=GenerateItineraryData(
            itineraryId="generated_mvp",
            summary=ItinerarySummary(
                totalDays=len(day_plans),
                cities=[city.code for city in request.cities],
                interests=list(request.interests),
                travelIntensity=request.travel_intensity,
            ),
            days=[
                DayItinerary(
                    day=day.day,
                    city=day.city,
                    base=BasePointResponse(
                        name=day.base.name,
                        areaTag=day.base.area_tag,
                    ),
                    activities=[_activity_to_schema(activity) for activity in day.activities],
                    feasibility=FeasibilityResponse(
                        openingHoursChecked=True,
                        closedDaysChecked=True,
                        travelTimesIncluded=True,
                        returnsToBase=True,
                    ),
                )
                for day in day_plans
            ],
        )
    )


def _activity_to_schema(
    activity: PlaceActivity | TravelActivity | ReturnActivity,
) -> dict[str, object]:
    if isinstance(activity, PlaceActivity):
        return {
            "type": "place",
            "placeId": activity.place_id,
            "name": activity.name,
            "category": activity.category,
            "areaTag": activity.area_tag,
            "startTime": activity.start_time,
            "endTime": activity.end_time,
            "stayMinutes": activity.stay_minutes,
        }

    if isinstance(activity, TravelActivity):
        return {
            "type": "travel",
            "from": activity.from_name,
            "to": activity.to,
            "estimatedMinutes": activity.estimated_minutes,
        }

    return {
        "type": "return",
        "from": activity.from_name,
        "to": activity.to,
        "estimatedMinutes": activity.estimated_minutes,
        "arrivalTime": activity.arrival_time,
    }

