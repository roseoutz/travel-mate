"""Keycloak access-token validation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

import jwt
from jwt import exceptions as jwt_exceptions

from travel_mate.auth.errors import AuthError, AuthErrorCode
from travel_mate.auth.models import KeycloakConfig, Principal


class KeyProvider(Protocol):
    """Provides the signing key for a JWT."""

    def get_key(self, token: str) -> object:
        """Return the signing key that should validate the given token."""


class PyJwksKeyProvider:
    """Resolve JWT signing keys from a Keycloak JWKS endpoint."""

    def __init__(self, jwks_url: str) -> None:
        self._client = jwt.PyJWKClient(jwks_url)

    def get_key(self, token: str) -> object:
        return self._client.get_signing_key_from_jwt(token).key


class KeycloakTokenValidator:
    """Validates Keycloak OIDC bearer tokens and returns principals."""

    def __init__(self, *, config: KeycloakConfig, key_provider: KeyProvider) -> None:
        self._config = config
        self._key_provider = key_provider

    def validate(self, token: str) -> Principal:
        if not token or not token.strip():
            raise AuthError(
                code=AuthErrorCode.AUTH_MISSING_TOKEN,
                message="Authorization bearer token is required.",
            )

        claims = self._decode(token.strip())
        if self._config.audience is None and self._config.client_id is not None:
            self._validate_client_id(claims)

        scopes = _extract_scopes(claims, self._config.client_id)
        missing_scopes = self._config.required_scopes.difference(scopes)
        if missing_scopes:
            raise AuthError(
                code=AuthErrorCode.FORBIDDEN_SCOPE,
                message=f"Missing required scope: {sorted(missing_scopes)[0]}.",
            )

        return Principal(
            subject=str(claims["sub"]),
            issuer=str(claims["iss"]),
            audience=tuple(_claim_values(claims.get("aud"))),
            client_id=_optional_str(claims.get("azp")),
            username=_optional_str(claims.get("preferred_username")),
            scopes=frozenset(scopes),
            claims=claims,
        )

    def _decode(self, token: str) -> Mapping[str, Any]:
        try:
            key = self._key_provider.get_key(token)
            return jwt.decode(
                token,
                key=key,
                algorithms=list(self._config.algorithms),
                issuer=self._config.issuer,
                audience=self._config.audience,
                leeway=self._config.leeway_seconds,
                options={
                    "require": ["exp", "iss", "sub"],
                    "verify_aud": self._config.audience is not None,
                },
            )
        except jwt_exceptions.ExpiredSignatureError as exc:
            raise AuthError(
                code=AuthErrorCode.AUTH_EXPIRED_TOKEN,
                message="Authorization bearer token has expired.",
            ) from exc
        except (
            jwt_exceptions.InvalidTokenError,
            jwt_exceptions.PyJWKClientError,
            jwt_exceptions.PyJWKError,
        ) as exc:
            raise AuthError(
                code=AuthErrorCode.AUTH_INVALID_TOKEN,
                message="Authorization bearer token is invalid.",
            ) from exc

    def _validate_client_id(self, claims: Mapping[str, Any]) -> None:
        client_id = self._config.client_id
        if client_id is None:
            return

        azp = claims.get("azp")
        audiences = _claim_values(claims.get("aud"))
        if azp == client_id or client_id in audiences:
            return

        raise AuthError(
            code=AuthErrorCode.AUTH_INVALID_TOKEN,
            message="Authorization bearer token was issued for a different client.",
        )


def _extract_scopes(claims: Mapping[str, Any], client_id: str | None) -> set[str]:
    scopes: set[str] = set()

    scope_claim = claims.get("scope")
    if isinstance(scope_claim, str):
        scopes.update(scope_claim.split())

    scp_claim = claims.get("scp")
    if isinstance(scp_claim, str):
        scopes.update(scp_claim.split())
    elif isinstance(scp_claim, Sequence) and not isinstance(scp_claim, str):
        scopes.update(str(scope) for scope in scp_claim)

    realm_access = claims.get("realm_access")
    if isinstance(realm_access, Mapping):
        scopes.update(_roles_from_access_claim(realm_access))

    resource_access = claims.get("resource_access")
    if isinstance(resource_access, Mapping):
        if client_id is not None:
            client_access = resource_access.get(client_id)
            if isinstance(client_access, Mapping):
                scopes.update(_roles_from_access_claim(client_access))
        else:
            for access_claim in resource_access.values():
                if isinstance(access_claim, Mapping):
                    scopes.update(_roles_from_access_claim(access_claim))

    return scopes


def _roles_from_access_claim(access_claim: Mapping[str, Any]) -> set[str]:
    roles = access_claim.get("roles")
    if not isinstance(roles, Sequence) or isinstance(roles, str):
        return set()
    return {str(role) for role in roles}


def _claim_values(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, Sequence):
        return tuple(str(item) for item in value)
    return (str(value),)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)
