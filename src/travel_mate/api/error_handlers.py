"""Error codes and response helpers for Travel Mate APIs."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from travel_mate.schemas import (
    SUPPORTED_CITIES,
    SUPPORTED_INTERESTS,
    SUPPORTED_TRAVEL_INTENSITIES,
    ErrorBody,
    ErrorResponse,
)


class ErrorCode(StrEnum):
    """Stable API error codes from `docs/api-specification.md`."""

    INVALID_REQUEST = "INVALID_REQUEST"
    INVALID_CITY = "INVALID_CITY"
    INVALID_STAY_DAYS = "INVALID_STAY_DAYS"
    INVALID_BASE = "INVALID_BASE"
    INVALID_INTERESTS = "INVALID_INTERESTS"
    INVALID_TRAVEL_INTENSITY = "INVALID_TRAVEL_INTENSITY"
    AUTH_MISSING_TOKEN = "AUTH_MISSING_TOKEN"
    AUTH_INVALID_TOKEN = "AUTH_INVALID_TOKEN"
    AUTH_EXPIRED_TOKEN = "AUTH_EXPIRED_TOKEN"
    FORBIDDEN_SCOPE = "FORBIDDEN_SCOPE"
    INSUFFICIENT_PLACES = "INSUFFICIENT_PLACES"
    NO_FEASIBLE_ITINERARY = "NO_FEASIBLE_ITINERARY"
    INTERNAL_ERROR = "INTERNAL_ERROR"


ERROR_STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.INVALID_REQUEST: status.HTTP_400_BAD_REQUEST,
    ErrorCode.INVALID_CITY: status.HTTP_400_BAD_REQUEST,
    ErrorCode.INVALID_STAY_DAYS: status.HTTP_400_BAD_REQUEST,
    ErrorCode.INVALID_BASE: status.HTTP_400_BAD_REQUEST,
    ErrorCode.INVALID_INTERESTS: status.HTTP_400_BAD_REQUEST,
    ErrorCode.INVALID_TRAVEL_INTENSITY: status.HTTP_400_BAD_REQUEST,
    ErrorCode.AUTH_MISSING_TOKEN: status.HTTP_401_UNAUTHORIZED,
    ErrorCode.AUTH_INVALID_TOKEN: status.HTTP_401_UNAUTHORIZED,
    ErrorCode.AUTH_EXPIRED_TOKEN: status.HTTP_401_UNAUTHORIZED,
    ErrorCode.FORBIDDEN_SCOPE: status.HTTP_403_FORBIDDEN,
    ErrorCode.INSUFFICIENT_PLACES: 422,
    ErrorCode.NO_FEASIBLE_ITINERARY: 422,
    ErrorCode.INTERNAL_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


class APIError(Exception):
    """Exception carrying an API error code and serializable details."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details
        self.status_code = status_code or ERROR_STATUS_BY_CODE[code]
        super().__init__(message)


def error_response_model(error: APIError) -> ErrorResponse:
    """Build the common error response model."""

    return ErrorResponse(
        error=ErrorBody(
            code=error.code.value,
            message=error.message,
            details=error.details,
        )
    )


def json_error_response(error: APIError) -> JSONResponse:
    """Build a FastAPI JSON response using the common error wrapper."""

    payload = error_response_model(error).model_dump(
        mode="json",
        by_alias=True,
        exclude_none=True,
    )
    return JSONResponse(status_code=error.status_code, content=payload)


async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    """FastAPI exception handler for domain/API errors."""

    return json_error_response(exc)


async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """FastAPI exception handler mapping request validation to API codes."""

    return json_error_response(api_error_from_validation_errors(exc.errors()))


async def pydantic_validation_exception_handler(
    _request: Request,
    exc: ValidationError,
) -> JSONResponse:
    """FastAPI exception handler for validation errors raised outside routing."""

    return json_error_response(api_error_from_validation_errors(exc.errors()))


async def internal_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    """FastAPI exception handler for unexpected server failures."""

    return json_error_response(
        APIError(ErrorCode.INTERNAL_ERROR, "Internal server error")
    )


async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """FastAPI exception handler for HTTPException raised by dependencies."""

    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": detail["code"],
                    "message": detail["message"],
                },
            },
            headers=exc.headers,
        )

    return json_error_response(
        APIError(
            ErrorCode.INVALID_REQUEST,
            str(detail) if detail else "Request is invalid",
            status_code=exc.status_code,
        )
    )


def api_error_from_validation_errors(errors: list[dict[str, Any]]) -> APIError:
    """Map Pydantic/FastAPI validation errors to the documented API error codes."""

    first_error = errors[0] if errors else {}
    loc = tuple(str(part) for part in first_error.get("loc", ()))
    invalid_value = first_error.get("input")

    if "code" in loc and "cities" in loc:
        return APIError(
            ErrorCode.INVALID_CITY,
            f"Unsupported city: {invalid_value}",
            details={"supportedCities": list(SUPPORTED_CITIES)},
        )

    if "stayDays" in loc or "stay_days" in loc:
        return APIError(
            ErrorCode.INVALID_STAY_DAYS,
            "stayDays must be greater than or equal to 1",
            details={"minimumStayDays": 1},
        )

    if "base" in loc:
        return APIError(
            ErrorCode.INVALID_BASE,
            "Base point is invalid",
        )

    if "interests" in loc:
        return APIError(
            ErrorCode.INVALID_INTERESTS,
            f"Unsupported interest: {invalid_value}",
            details={"supportedInterests": list(SUPPORTED_INTERESTS)},
        )

    if "travelIntensity" in loc or "travel_intensity" in loc:
        return APIError(
            ErrorCode.INVALID_TRAVEL_INTENSITY,
            f"Unsupported travel intensity: {invalid_value}",
            details={"supportedTravelIntensities": list(SUPPORTED_TRAVEL_INTENSITIES)},
        )

    return APIError(
        ErrorCode.INVALID_REQUEST,
        first_error.get("msg", "Request body is invalid"),
    )
