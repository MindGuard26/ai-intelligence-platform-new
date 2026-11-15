from fastapi import APIRouter, HTTPException

from app.schemas.retrieval import (
    RetrievalRequest,
    RetrievalResponse,
    RetrievedRecord,
)
from app.services.retrieval.service import RetrievalService

router = APIRouter(
    prefix="/api/v1/retrieval",
    tags=["Retrieval"],
)

retrieval_service = RetrievalService()


@router.post(
    "/search",
    response_model=RetrievalResponse,
)
def search_records(
    request: RetrievalRequest,
) -> RetrievalResponse:

    try:
        results = retrieval_service.search(
            query=request.query,
            top_k=request.top_k,
            score_threshold=request.score_threshold,
        )

        return RetrievalResponse(
            query=request.query,
            total=len(results),
            results=[
                RetrievedRecord(**record)
                for record in results
            ],
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc