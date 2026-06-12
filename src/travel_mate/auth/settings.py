"""Environment-backed Keycloak auth settings."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from travel_mate.auth.models import KeycloakConfig


class KeycloakAuthSettings(BaseSettings):
    """Settings used to create the production Keycloak validator."""

    model_config = SettingsConfigDict(extra="ignore")

    issuer: str = Field(validation_alias="KEYCLOAK_ISSUER")
    jwks_url: str = Field(validation_alias="KEYCLOAK_JWKS_URL")
    audience: str | None = Field(default=None, validation_alias="KEYCLOAK_AUDIENCE")
    client_id: str | None = Field(default=None, validation_alias="KEYCLOAK_CLIENT_ID")
    required_scopes: str = Field(
        default="itinerary:generate",
        validation_alias="KEYCLOAK_REQUIRED_SCOPES",
    )
    leeway_seconds: int = Field(default=0, validation_alias="KEYCLOAK_LEEWAY_SECONDS")

    def to_config(self) -> KeycloakConfig:
        scopes = frozenset(
            scope for scope in self.required_scopes.replace(",", " ").split() if scope
        )
        return KeycloakConfig(
            issuer=self.issuer,
            audience=self.audience,
            client_id=self.client_id,
            required_scopes=scopes,
            leeway_seconds=self.leeway_seconds,
        )
