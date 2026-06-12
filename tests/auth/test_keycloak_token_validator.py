from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from travel_mate.auth.errors import AuthError, AuthErrorCode
from travel_mate.auth.keycloak import KeycloakTokenValidator
from travel_mate.auth.models import KeycloakConfig


class StaticKeyProvider:
    def __init__(self, key: object) -> None:
        self.key = key

    def get_key(self, token: str) -> object:
        return self.key


@pytest.fixture
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def config() -> KeycloakConfig:
    return KeycloakConfig(
        issuer="https://auth.example.com/realms/travel-mate",
        client_id="travel-mate-api",
        required_scopes=frozenset({"itinerary:generate"}),
    )


def encode_token(
    rsa_key: rsa.RSAPrivateKey,
    *,
    issuer: str = "https://auth.example.com/realms/travel-mate",
    subject: str = "user-123",
    client_id: str = "travel-mate-api",
    scopes: str = "openid profile itinerary:generate",
    expires_delta: timedelta = timedelta(minutes=5),
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "iss": issuer,
        "sub": subject,
        "azp": client_id,
        "scope": scopes,
        "exp": now + expires_delta,
        "iat": now,
    }
    if extra_claims:
        claims.update(extra_claims)
    return jwt.encode(claims, rsa_key, algorithm="RS256", headers={"kid": "test-key"})


def make_validator(
    config: KeycloakConfig,
    rsa_key: rsa.RSAPrivateKey,
) -> KeycloakTokenValidator:
    return KeycloakTokenValidator(
        config=config,
        key_provider=StaticKeyProvider(rsa_key.public_key()),
    )


def assert_auth_error(error: AuthError, code: AuthErrorCode) -> None:
    assert error.code == code


def test_valid_keycloak_token_returns_principal(
    config: KeycloakConfig,
    rsa_key: rsa.RSAPrivateKey,
) -> None:
    token = encode_token(
        rsa_key,
        extra_claims={
            "preferred_username": "kim",
            "realm_access": {"roles": ["traveler"]},
            "resource_access": {
                "travel-mate-api": {"roles": ["itinerary:read"]},
            },
        },
    )

    principal = make_validator(config, rsa_key).validate(token)

    assert principal.subject == "user-123"
    assert principal.username == "kim"
    assert principal.has_scope("itinerary:generate")
    assert principal.has_scope("traveler")
    assert principal.has_scope("itinerary:read")


def test_missing_token_is_rejected(config: KeycloakConfig, rsa_key: rsa.RSAPrivateKey) -> None:
    with pytest.raises(AuthError) as exc_info:
        make_validator(config, rsa_key).validate("")

    assert_auth_error(exc_info.value, AuthErrorCode.AUTH_MISSING_TOKEN)


def test_invalid_signature_is_rejected(
    config: KeycloakConfig,
    rsa_key: rsa.RSAPrivateKey,
) -> None:
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = encode_token(other_key)

    with pytest.raises(AuthError) as exc_info:
        make_validator(config, rsa_key).validate(token)

    assert_auth_error(exc_info.value, AuthErrorCode.AUTH_INVALID_TOKEN)


def test_expired_token_is_rejected(
    config: KeycloakConfig,
    rsa_key: rsa.RSAPrivateKey,
) -> None:
    token = encode_token(rsa_key, expires_delta=timedelta(minutes=-1))

    with pytest.raises(AuthError) as exc_info:
        make_validator(config, rsa_key).validate(token)

    assert_auth_error(exc_info.value, AuthErrorCode.AUTH_EXPIRED_TOKEN)


def test_missing_required_scope_is_rejected(
    config: KeycloakConfig,
    rsa_key: rsa.RSAPrivateKey,
) -> None:
    token = encode_token(rsa_key, scopes="openid profile")

    with pytest.raises(AuthError) as exc_info:
        make_validator(config, rsa_key).validate(token)

    assert_auth_error(exc_info.value, AuthErrorCode.FORBIDDEN_SCOPE)


def test_wrong_client_id_is_rejected(
    config: KeycloakConfig,
    rsa_key: rsa.RSAPrivateKey,
) -> None:
    token = encode_token(rsa_key, client_id="other-client")

    with pytest.raises(AuthError) as exc_info:
        make_validator(config, rsa_key).validate(token)

    assert_auth_error(exc_info.value, AuthErrorCode.AUTH_INVALID_TOKEN)
