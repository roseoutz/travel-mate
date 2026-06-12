from fastapi.testclient import TestClient

from travel_mate.api.dependencies import get_current_principal
from travel_mate.auth.models import Principal
from travel_mate.main import create_app


def valid_payload() -> dict[str, object]:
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


def authenticated_client() -> TestClient:
    app = create_app()

    def principal_override() -> Principal:
        return Principal(
            subject="user-123",
            issuer="https://auth.example.com/realms/travel-mate",
            scopes=frozenset({"itinerary:generate"}),
            claims={"sub": "user-123"},
        )

    app.dependency_overrides[get_current_principal] = principal_override
    return TestClient(app)


def test_generate_itinerary_returns_executable_plan() -> None:
    response = authenticated_client().post(
        "/api/v1/itineraries/generate",
        json=valid_payload(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["summary"]["totalDays"] == 3
    assert body["data"]["days"][0]["city"] == "tokyo"
    assert body["data"]["days"][0]["feasibility"] == {
        "openingHoursChecked": True,
        "closedDaysChecked": True,
        "travelTimesIncluded": True,
        "returnsToBase": True,
    }
    assert body["data"]["days"][0]["activities"][-1]["type"] == "return"


def test_generate_itinerary_requires_authentication() -> None:
    response = TestClient(create_app()).post(
        "/api/v1/itineraries/generate",
        json=valid_payload(),
    )

    assert response.status_code == 401
    assert response.json() == {
        "success": False,
        "error": {
            "code": "AUTH_MISSING_TOKEN",
            "message": "Authorization bearer token is required.",
        },
    }


def test_generate_itinerary_maps_invalid_city() -> None:
    payload = valid_payload()
    payload["cities"] = [
        {
            "code": "sapporo",
            "stayDays": 3,
            "base": {"name": "Sapporo base", "areaTag": "susukino"},
        }
    ]

    response = authenticated_client().post(
        "/api/v1/itineraries/generate",
        json=payload,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_CITY"

