
import hmac

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings


bearer_scheme = HTTPBearer(auto_error=False)


def require_rag_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    expected = settings.RAG_API_KEY

    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RAG authentication is not configured.",
        )

    if (
        credentials is None
        or not hmac.compare_digest(credentials.credentials, expected)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid RAG API key.",
    )

    return True
