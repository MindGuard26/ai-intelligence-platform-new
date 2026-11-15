from typing import Any

from pydantic import BaseModel, Field


class RetrievalRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)
    top_k: int = Field(default=10, ge=1, le=100)
    score_threshold: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
    )


class RetrievedRecord(BaseModel):
    record_id: str | None = None
    text: str
    similarity_score: float

    verdict: str | None = None
    topic: str | None = None
    source: str | None = None
    evidence: str | None = None
    labels: dict[str, float] = Field(default_factory=dict)

    dataset_id: str | None = None
    content_hash: str | None = None
    assessment: dict[str, Any] | None = None
    assessment_version: str | None = None

    is_verified: bool = False
    verified_at: str | None = None
    verified_by: str | None = None
    is_synthetic: bool | None = None
    assessment_expires_at: str | None = None

    document_id: str | None = None
    file_name: str | None = None
    file_type: str | None = None


class RetrievalResponse(BaseModel):
    query: str
    total: int
    results: list[RetrievedRecord]