from __future__ import annotations

import pytest
from fastapi import HTTPException

from travel_mate.api.dependencies import authenticate_authorization_header
from travel_mate.auth.errors import AuthError, AuthErrorCode
from travel_mate.auth.models import Principal


class AcceptingValidator:
    def validate(self, token: str) -> Principal:
        return Principal(
            subject="user-123",
            issuer="https://auth.example.com/realms/travel-mate",
            scopes=frozenset({"itinerary:generate"}),
            claims={"sub": "user-123"},
        )


class RejectingValidator:
    def __init__(self, error: AuthError) -> None:
        self.error = error

    def validate(self, token: str) -> Principal:
        raise self.error


def assert_http_error(error: HTTPException, status_code: int, code: str) -> None:
    assert error.status_code == status_code
    assert error.detail["code"] == code


def test_current_principal_requires_authorization_header() -> None:
    with pytest.raises(HTTPException) as exc_info:
        authenticate_authorization_header(
            authorization=None,
            validator=AcceptingValidator(),
        )

    assert_http_error(exc_info.value, 401, "AUTH_MISSING_TOKEN")


def test_current_principal_requires_bearer_token() -> None:
    with pytest.raises(HTTPException) as exc_info:
        authenticate_authorization_header(
            authorization="Basic abc",
            validator=AcceptingValidator(),
        )

    assert_http_error(exc_info.value, 401, "AUTH_INVALID_TOKEN")


def test_current_principal_returns_validated_principal() -> None:
    principal = authenticate_authorization_header(
        authorization="Bearer signed-token",
        validator=AcceptingValidator(),
    )

    assert principal.subject == "user-123"


def test_current_principal_maps_forbidden_scope_to_403() -> None:
    with pytest.raises(HTTPException) as exc_info:
        authenticate_authorization_header(
            authorization="Bearer signed-token",
            validator=RejectingValidator(
                AuthError(
                    code=AuthErrorCode.FORBIDDEN_SCOPE,
                    message="Missing required scope.",
                )
            ),
        )

    assert_http_error(exc_info.value, 403, "FORBIDDEN_SCOPE")
