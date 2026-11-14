
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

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


class RAGRecord(BaseModel):
    # Ignore internal fields such as storage_path.
    model_config = ConfigDict(extra="ignore")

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

    content_hash: str | None = None
    assessment_version: str | None = None
    assessment: dict[str, Any] | None = None

    is_verified: bool = False
    verified_at: str | None = None
    
    is_synthetic: bool | None = None

    verified_by: str | None = None

    assessment_expires_at: str | None = None

    @field_validator("labels")
    @classmethod
    def validate_labels(cls, labels: dict[str, float]):
        for name, score in labels.items():
            if not 0.0 <= score <= 1.0:
                raise ValueError(
                    f"Label '{name}' must be between 0 and 1."
                )

        return labels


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


class RAGEvidenceSufficiency(StrictModel):
    sufficient: bool

    reason: str = Field(min_length=1)

    covered_claims: list[str] = Field(default_factory=list)

    unsupported_claims: list[str] = Field(default_factory=list)

    confidence: float = Field(ge=0.0, le=1.0)
