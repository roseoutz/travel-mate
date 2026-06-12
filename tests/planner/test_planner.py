import pytest

from travel_mate.planner.models import BasePoint
from travel_mate.planner.planner import (
    CityStayInput,
    InsufficientPlacesError,
    NoFeasibleItineraryError,
    PlannerRequest,
    generate_itinerary,
)
from travel_mate.seed.catalog import load_seed_catalog, load_travel_time_seed
from travel_mate.seed.schema import CityPlaceSeed, SeedCatalog


def test_generates_single_city_tokyo_itinerary() -> None:
    plan = generate_itinerary(
        PlannerRequest(
            cities=[
                CityStayInput(
                    city="tokyo",
                    stay_days=3,
                    base=BasePoint(
                        name="Shibuya accommodation",
                        area_tag="shibuya",
                        latitude=35.658,
                        longitude=139.7016,
                    ),
                )
            ],
            interests=["food", "shopping", "culture"],
            travel_intensity="normal",
        ),
        seed_catalog=load_seed_catalog(),
        travel_times=load_travel_time_seed(),
    )

    assert plan.total_days == 3
    assert [day.city for day in plan.days] == ["tokyo", "tokyo", "tokyo"]
    assert all(day.base.area_tag == "shibuya" for day in plan.days)
    assert all(day.activities[-1].type == "return" for day in plan.days)
    assert any(activity.type == "travel" for day in plan.days for activity in day.activities)


def test_generates_multi_city_itinerary_with_inter_city_travel() -> None:
    plan = generate_itinerary(
        PlannerRequest(
            cities=[
                CityStayInput(
                    city="tokyo",
                    stay_days=2,
                    base=BasePoint(name="Shibuya accommodation", area_tag="shibuya"),
                ),
                CityStayInput(
                    city="kyoto",
                    stay_days=2,
                    base=BasePoint(name="Kyoto base", area_tag="kawaramachi"),
                ),
            ],
            interests=["culture", "food"],
            travel_intensity="normal",
        ),
        seed_catalog=load_seed_catalog(),
        travel_times=load_travel_time_seed(),
    )

    assert plan.total_days == 4
    assert [day.city for day in plan.days] == ["tokyo", "tokyo", "kyoto", "kyoto"]
    kyoto_first_day = plan.days[2]
    assert kyoto_first_day.activities[0].type == "travel"
    assert kyoto_first_day.activities[0].estimated_minutes == 160


def test_raises_when_no_places_match_interests() -> None:
    food_only_place = next(
        place
        for place in load_seed_catalog().cities["tokyo"].places
        if place.category == "food"
    )

    with pytest.raises(InsufficientPlacesError):
        generate_itinerary(
            PlannerRequest(
                cities=[
                    CityStayInput(
                        city="tokyo",
                        stay_days=1,
                        base=BasePoint(name="Shibuya accommodation", area_tag="shibuya"),
                    )
                ],
                interests=["nature"],
                travel_intensity="packed",
            ),
            seed_catalog=SeedCatalog(
                cities={
                    "tokyo": CityPlaceSeed(city="tokyo", places=[food_only_place])
                }
            ),
            travel_times=load_travel_time_seed(),
        )


def test_raises_when_closed_days_prevent_feasible_schedule() -> None:
    osaka = load_seed_catalog().cities["osaka"]
    closed_on_monday = [
        place.model_copy(update={"closed_days": ["monday"]}) for place in osaka.places
    ]

    with pytest.raises(NoFeasibleItineraryError):
        generate_itinerary(
            PlannerRequest(
                cities=[
                    CityStayInput(
                        city="osaka",
                        stay_days=1,
                        base=BasePoint(name="Namba base", area_tag="namba"),
                    )
                ],
                interests=["food", "shopping", "culture"],
                travel_intensity="normal",
            ),
            seed_catalog=SeedCatalog(
                cities={
                    "osaka": CityPlaceSeed(city="osaka", places=closed_on_monday)
                }
            ),
            travel_times=load_travel_time_seed(),
        )
