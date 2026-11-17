import hmac
from fastapi import Header, HTTPException, status
from apps.api.app.core.config import settings


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return ""
    return token.strip()


async def require_social_key(authorization: str | None = Header(default=None)):
    token = _bearer_token(authorization)
    for configured, label in settings.api_keys.items():
        if hmac.compare_digest(token, configured):
            return label
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid integration API key")


async def require_internal_token(authorization: str | None = Header(default=None)):
    token = _bearer_token(authorization)
    expected = settings.internal_service_token.get_secret_value()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid internal service token")
    return True
