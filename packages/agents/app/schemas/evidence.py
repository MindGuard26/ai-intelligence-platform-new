from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.policy import EvidenceSourceType


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceItem(StrictModel):
    source_type: EvidenceSourceType

    text: str = Field(min_length=1)
    source_name: str | None = None
    source_url: str | None = None

    record_id: str | None = None
    document_id: str | None = None

    similarity_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
    )

    published_at: str | None = None
    retrieved_at: str | None = None

    supports_claim: bool | None = None
    reliability_notes: str | None = None


class RAGRecord(StrictModel):
    text: str = Field(min_length=1)

    record_id: str | None = None
    verdict: str | None = None
    topic: str | None = None

    source: str | None = None
    evidence: str | None = None

    labels: dict[str, float] = Field(default_factory=dict)

    document_id: str | None = None
    file_name: str | None = None
    file_type: str | None = None

    similarity_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
    )

    # Reusable assessment metadata.
    content_hash: str | None = None
    assessment_version: str | None = None
    assessment: dict[str, Any] | None = None

    # Do not trust old dataset records by default.
    is_verified: bool = False
    verified_at: str | None = None


class RAGSearchResult(StrictModel):
    query: str
    records: list[RAGRecord] = Field(default_factory=list)

    status: str = "completed"

    @property
    def has_results(self) -> bool:
        return bool(self.records)


class WebSearchResult(StrictModel):
    title: str
    url: str
    content: str
    published_at: str | None = None