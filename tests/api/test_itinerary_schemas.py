from __future__ import annotations

import pytest
from pydantic import ValidationError

from travel_mate.api.error_handlers import (
    ErrorCode,
    api_error_from_validation_errors,
    error_response_model,
)
from travel_mate.schemas import (
    GenerateItineraryRequest,
    SUPPORTED_CITIES,
    SUPPORTED_TRAVEL_INTENSITIES,
)


def valid_request_payload() -> dict[str, object]:
    return {
        "cities": [
            {
                "code": "tokyo",
                "stayDays": 3,
                "base": {
                    "name": "Shibuya accommodation",
                    "areaTag": "shibuya",
                    "latitude": 35.658,
                    "longitude": 139.7016,
                },
            }
        ],
        "interests": ["food", "shopping", "culture"],
        "travelIntensity": "normal",
    }


def validation_error_for(payload: dict[str, object]) -> ValidationError:
    with pytest.raises(ValidationError) as exc_info:
        GenerateItineraryRequest.model_validate(payload)

    return exc_info.value


def test_valid_request_parses_supported_fields() -> None:
    request = GenerateItineraryRequest.model_validate(valid_request_payload())

    assert request.cities[0].code == "tokyo"
    assert request.cities[0].stay_days == 3
    assert request.cities[0].base.area_tag == "shibuya"
    assert request.interests == ["food", "shopping", "culture"]
    assert request.travel_intensity == "normal"


def test_invalid_city_maps_to_invalid_city_error() -> None:
    payload = valid_request_payload()
    payload["cities"] = [
        {
            "code": "sapporo",
            "stayDays": 3,
            "base": {
                "name": "Sapporo accommodation",
                "areaTag": "susukino",
            },
        }
    ]

    error = api_error_from_validation_errors(validation_error_for(payload).errors())

    assert error.code == ErrorCode.INVALID_CITY
    assert error.status_code == 400
    assert error.details == {"supportedCities": list(SUPPORTED_CITIES)}


def test_invalid_stay_days_maps_to_invalid_stay_days_error() -> None:
    payload = valid_request_payload()
    payload["cities"] = [
        {
            "code": "tokyo",
            "stayDays": 0,
            "base": {
                "name": "Shibuya accommodation",
                "areaTag": "shibuya",
            },
        }
    ]

    error = api_error_from_validation_errors(validation_error_for(payload).errors())

    assert error.code == ErrorCode.INVALID_STAY_DAYS
    assert error.status_code == 400
    assert error.details == {"minimumStayDays": 1}


def test_invalid_travel_intensity_maps_to_invalid_intensity_error() -> None:
    payload = valid_request_payload()
    payload["travelIntensity"] = "extreme"

    error = api_error_from_validation_errors(validation_error_for(payload).errors())

    assert error.code == ErrorCode.INVALID_TRAVEL_INTENSITY
    assert error.status_code == 400
    assert error.details == {
        "supportedTravelIntensities": list(SUPPORTED_TRAVEL_INTENSITIES)
    }


def test_invalid_interest_maps_to_invalid_interests_error() -> None:
    payload = valid_request_payload()
    payload["interests"] = ["anime"]

    error = api_error_from_validation_errors(validation_error_for(payload).errors())

    assert error.code == ErrorCode.INVALID_INTERESTS
    assert error.status_code == 400
    assert error.details == {
        "supportedInterests": ["food", "shopping", "culture", "landmark", "nature"]
    }


def test_error_response_uses_common_contract() -> None:
    payload = valid_request_payload()
    payload["travelIntensity"] = "extreme"
    error = api_error_from_validation_errors(validation_error_for(payload).errors())

    response = error_response_model(error)

    assert response.model_dump(mode="json", by_alias=True) == {
        "success": False,
        "error": {
            "code": "INVALID_TRAVEL_INTENSITY",
            "message": "Unsupported travel intensity: extreme",
            "details": {
                "supportedTravelIntensities": ["relaxed", "normal", "packed"]
            },
        },
    }
