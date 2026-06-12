import pytest
from pydantic import ValidationError

from travel_mate.seed.catalog import load_city_seed, load_seed_catalog, load_travel_time_seed
from travel_mate.seed.schema import PlaceSeed


REQUIRED_CATEGORIES = {"food", "shopping", "culture", "landmark", "nature"}


def test_loads_initial_city_place_seeds() -> None:
    catalog = load_seed_catalog()

    assert set(catalog.cities) == {"tokyo", "osaka", "kyoto"}

    for city_code in catalog.cities:
        city_seed = load_city_seed(city_code)

        assert city_seed.city == city_code
        assert len(city_seed.places) >= len(REQUIRED_CATEGORIES)
        assert {place.category for place in city_seed.places} >= REQUIRED_CATEGORIES


def test_loads_travel_time_seed() -> None:
    travel_times = load_travel_time_seed()

    assert {"tokyo", "osaka", "kyoto"} <= set(travel_times.city_area_minutes)
    assert travel_times.city_area_minutes["tokyo"]["shibuya"]["harajuku"] > 0
    assert travel_times.inter_city_minutes["tokyo"]["kyoto"] > 0


def test_rejects_missing_required_place_field() -> None:
    payload = _valid_place_payload()
    del payload["id"]

    with pytest.raises(ValidationError):
        PlaceSeed.model_validate(payload)


def test_rejects_latitude_and_longitude_out_of_range() -> None:
    payload = _valid_place_payload(latitude=91.0, longitude=181.0)

    with pytest.raises(ValidationError):
        PlaceSeed.model_validate(payload)


def test_rejects_non_positive_recommended_stay_minutes() -> None:
    payload = _valid_place_payload(recommendedStayMinutes=0)

    with pytest.raises(ValidationError):
        PlaceSeed.model_validate(payload)


def test_rejects_invalid_opening_hours_shape() -> None:
    payload = _valid_place_payload(openingHours={"monday": {"open": "09:00"}})

    with pytest.raises(ValidationError):
        PlaceSeed.model_validate(payload)


def test_rejects_invalid_closed_days_shape() -> None:
    payload = _valid_place_payload(closedDays=["not-a-weekday"])

    with pytest.raises(ValidationError):
        PlaceSeed.model_validate(payload)


def _valid_place_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": "tokyo_test_place",
        "city": "tokyo",
        "name": "Tokyo Test Place",
        "category": "culture",
        "interests": ["culture"],
        "latitude": 35.658,
        "longitude": 139.7016,
        "areaTag": "shibuya",
        "recommendedStayMinutes": 60,
        "openingHours": {
            "monday": {"open": "09:00", "close": "18:00"},
            "tuesday": {"open": "09:00", "close": "18:00"},
            "wednesday": {"open": "09:00", "close": "18:00"},
            "thursday": {"open": "09:00", "close": "18:00"},
            "friday": {"open": "09:00", "close": "18:00"},
            "saturday": {"open": "09:00", "close": "18:00"},
            "sunday": {"open": "09:00", "close": "18:00"},
        },
        "closedDays": [],
    }
    payload.update(overrides)
    return payload
