
import hmac
from typing import Any

from fastapi import Header, HTTPException, status

from apps.api.app.core.config import settings


def _bearer_token(authorization: str | None) -> str:
    """Extract a Bearer token from the Authorization header."""

    if not authorization:
        return ""

    parts = authorization.strip().split()

    if len(parts) != 2:
        return ""

    scheme, token = parts

    if scheme.lower() != "bearer":
        return ""

    return token


def _unauthorized(detail: str = "Invalid authentication credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _configuration_error(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=detail,
    )


async def require_social_key(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> str:
    """Authenticate a social-platform integration."""

    configured_keys: dict[str, str] = settings.api_keys

    if not configured_keys:
        raise _configuration_error(
            "Social integration authentication is not configured."
        )

    token = _bearer_token(authorization)

    if not token:
        raise _unauthorized()

    for configured_key, label in configured_keys.items():
        if hmac.compare_digest(token, configured_key):
            return label

    raise _unauthorized()


async def require_internal_token(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> bool:
    """Authenticate an internal service request."""

    expected: Any = settings.internal_service_token.get_secret_value()

    if not expected:
        raise _configuration_error(
            "Internal service authentication is not configured."
        )

    token = _bearer_token(authorization)

    if not token:
        raise _unauthorized()

    if not hmac.compare_digest(token, expected):
        raise _unauthorized()

    return True
