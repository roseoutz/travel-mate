"""Authentication models."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class KeycloakConfig:
    """Configuration needed to validate Keycloak access tokens."""

    issuer: str
    audience: str | None = None
    client_id: str | None = None
    required_scopes: frozenset[str] = field(
        default_factory=lambda: frozenset({"itinerary:generate"})
    )
    algorithms: tuple[str, ...] = ("RS256",)
    leeway_seconds: int = 0

    def __post_init__(self) -> None:
        if not self.issuer:
            raise ValueError("issuer is required")
        if self.audience is None and self.client_id is None:
            raise ValueError("audience or client_id is required")
        if not self.algorithms:
            raise ValueError("at least one JWT algorithm is required")


@dataclass(frozen=True)
class Principal:
    """Authenticated API caller derived from a validated access token."""

    subject: str
    issuer: str
    scopes: frozenset[str]
    claims: Mapping[str, Any]
    audience: tuple[str, ...] = ()
    client_id: str | None = None
    username: str | None = None

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes
