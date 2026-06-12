"""Authentication error types and API error codes."""

from __future__ import annotations

from enum import StrEnum


class AuthErrorCode(StrEnum):
    """Auth error codes exposed by the public API contract."""

    AUTH_MISSING_TOKEN = "AUTH_MISSING_TOKEN"
    AUTH_INVALID_TOKEN = "AUTH_INVALID_TOKEN"
    AUTH_EXPIRED_TOKEN = "AUTH_EXPIRED_TOKEN"
    FORBIDDEN_SCOPE = "FORBIDDEN_SCOPE"


_STATUS_BY_CODE: dict[AuthErrorCode, int] = {
    AuthErrorCode.AUTH_MISSING_TOKEN: 401,
    AuthErrorCode.AUTH_INVALID_TOKEN: 401,
    AuthErrorCode.AUTH_EXPIRED_TOKEN: 401,
    AuthErrorCode.FORBIDDEN_SCOPE: 403,
}


class AuthError(Exception):
    """Raised when bearer-token authentication fails."""

    def __init__(self, *, code: AuthErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def status_code(self) -> int:
        return _STATUS_BY_CODE[self.code]
