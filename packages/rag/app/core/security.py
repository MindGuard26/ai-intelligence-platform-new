import hmac

from fastapi import Header, HTTPException, status

from app.core.config import settings


def require_rag_token(
    authorization: str | None = Header(default=None),
):
    expected = settings.RAG_API_KEY

    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RAG authentication is not configured.",
        )

    scheme, _, token = (authorization or "").partition(" ")

    if (
        scheme.lower() != "bearer"
        or not token
        or not hmac.compare_digest(token, expected)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid RAG API key.",
        )

    return True