"""Application entrypoint for the Travel Mate MVP API."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from travel_mate.api.error_handlers import (
    APIError,
    api_error_handler,
    http_exception_handler,
    internal_error_handler,
    pydantic_validation_exception_handler,
    validation_exception_handler,
)
from travel_mate.api.routes.itineraries import router as itineraries_router


def app_name() -> str:
    """Return the application name used by smoke tests."""
    return "travel-mate"


def create_app() -> FastAPI:
    """Create the FastAPI app for Travel Mate."""

    app = FastAPI(title="Travel Mate", version="0.1.0")
    app.include_router(itineraries_router)
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(ValidationError, pydantic_validation_exception_handler)
    app.add_exception_handler(Exception, internal_error_handler)
    return app


app = create_app()
