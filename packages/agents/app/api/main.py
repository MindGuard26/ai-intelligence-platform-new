import logging
import hmac
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field, ConfigDict, SecretStr

from app.orchestration.content_graph import ContentEvaluationGraph
from app.schemas.content import ContentEvaluationInput

logger = logging.getLogger(__name__)

class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)
    payload: ContentEvaluationInput


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.graph = ContentEvaluationGraph()
    yield
    app.state.graph = None


app = FastAPI(
    title="Agent 1 Content Evaluation API",
    version="1.0.0",
    lifespan=lifespan,
)


def verify_internal_token(
    authorization: str | None,
) -> None:
    expected = os.getenv("INTERNAL_SERVICE_TOKEN")

    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal service authentication is not configured.",
        )

    scheme, _, token = (authorization or "").partition(" ")

    if (
        scheme.lower() != "bearer"
        or not token
        or not hmac.compare_digest(token, expected)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal service token.",
        )


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "agent1",
    }


@app.post("/internal/v1/evaluations")
async def evaluate_content(
    request: EvaluationRequest,
    authorization: str | None = Header(default=None),
):
    verify_internal_token(authorization)

    try:
        result = await app.state.graph.ainvoke(
            payload=request.payload.model_dump(mode="json"),
            user_id=request.user_id,
        )

        evaluation = result.get("evaluation")

        if not evaluation:
            raise RuntimeError(
                "Agent 1 graph returned no evaluation."
            )

        return {
            "evaluation": evaluation,
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            "Agent 1 evaluation failed for content_id=%s",
            request.payload.content_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Agent 1 evaluation failed.",
        )
