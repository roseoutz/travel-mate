"""FastAPI dependencies for request authentication."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Protocol

from fastapi import Header, HTTPException

from travel_mate.auth.errors import AuthError, AuthErrorCode
from travel_mate.auth.keycloak import KeycloakTokenValidator, PyJwksKeyProvider
from travel_mate.auth.models import Principal
from travel_mate.auth.settings import KeycloakAuthSettings


class TokenValidator(Protocol):
    """Protocol for auth validators used by FastAPI dependency injection."""

    def validate(self, token: str) -> Principal:
        """Validate a bearer token and return the authenticated principal."""


@lru_cache(maxsize=1)
def get_token_validator() -> KeycloakTokenValidator:
    """Build the default Keycloak token validator from environment settings."""
    settings = KeycloakAuthSettings()
    return KeycloakTokenValidator(
        config=settings.to_config(),
        key_provider=PyJwksKeyProvider(settings.jwks_url),
    )


def get_current_principal(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> Principal:
    """Return the authenticated principal for an incoming API request."""
    try:
        token = _extract_bearer_token(authorization)
        return get_token_validator().validate(token)
    except AuthError as exc:
        raise _to_http_exception(exc) from exc


def authenticate_authorization_header(
    *,
    authorization: str | None,
    validator: TokenValidator,
) -> Principal:
    """Authenticate an Authorization header with an injected validator."""
    try:
        token = _extract_bearer_token(authorization)
        return validator.validate(token)
    except AuthError as exc:
        raise _to_http_exception(exc) from exc


def _extract_bearer_token(authorization: str | None) -> str:
    if authorization is None or not authorization.strip():
        raise AuthError(
            code=AuthErrorCode.AUTH_MISSING_TOKEN,
            message="Authorization bearer token is required.",
        )

    scheme, separator, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not token.strip():
        raise AuthError(
            code=AuthErrorCode.AUTH_INVALID_TOKEN,
            message="Authorization header must use the Bearer scheme.",
        )

    return token.strip()


def _to_http_exception(error: AuthError) -> HTTPException:
    headers = {"WWW-Authenticate": "Bearer"} if error.status_code == 401 else None
    return HTTPException(
        status_code=error.status_code,
        detail={"code": error.code.value, "message": error.message},
        headers=headers,
    )
