from fastapi import Header, HTTPException
from app.core.config import settings
async def require_social_key(authorization: str | None = Header(default=None)):
    token = authorization.removeprefix("Bearer ") if authorization else ""
    if token not in settings.api_keys:
        raise HTTPException(status_code=401, detail="Invalid integration API key")
    return settings.api_keys[token]
async def require_internal_token(authorization: str | None = Header(default=None)):
    token = authorization.removeprefix("Bearer ") if authorization else ""
    if token != settings.internal_service_token:
        raise HTTPException(status_code=401, detail="Invalid internal service token")
