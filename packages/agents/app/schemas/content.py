from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.policy import (
    ClaimVerdict,
    EvaluationResult,
    Severity,
)
from app.schemas.evidence import EvidenceItem

from typing import Any


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    

class DimensionEligibility(StrictModel):
    misinformation: bool
    disturbing_content: bool
    fear_anxiety: bool


class ContentEvaluationInput(StrictModel):
    content_id: str = Field(min_length=1)
    content: str = Field(min_length=1, max_length=30000)

    content_type: str = "text"
    platform: str | None = None

    language: str | None = None

    metadata: dict[str, Any] = Field(default_factory=dict)


class ExtractedClaim(StrictModel):
    claim: str
    is_factual: bool

    importance: float = Field(
        ge=0.0,
        le=1.0,
    )


class ClaimExtraction(StrictModel):
    claims: list[ExtractedClaim] = Field(default_factory=list)


class DimensionAssessment(StrictModel):
    score: float = Field(ge=0.0, le=1.0)

    severity: Severity

    findings: list[str] = Field(default_factory=list)

    explanation: str

    confidence: float = Field(
        ge=0.0,
        le=1.0,
    )


class MisinformationAssessment(StrictModel):
    verdict: ClaimVerdict

    score: float = Field(
        ge=0.0,
        le=1.0,
    )

    severity: Severity

    claims_assessed: list[str] = Field(default_factory=list)

    findings: list[str] = Field(default_factory=list)

    evidence: list[EvidenceItem] = Field(default_factory=list)

    explanation: str

    confidence: float = Field(
        ge=0.0,
        le=1.0,
    )


class ContentEvaluationOutput(StrictModel):
    content_id: str

    result: EvaluationResult

    misinformation: MisinformationAssessment

    disturbing_content: DimensionAssessment

    fear_anxiety: DimensionAssessment

    overall_confidence: float = Field(
        ge=0.0,
        le=1.0,
    )
    
    dimension_eligibility: DimensionEligibility = Field(
        default_factory=lambda: DimensionEligibility(
            misinformation=False,
            disturbing_content=False,
            fear_anxiety=False,
        )
    )

    evidence: list[EvidenceItem] = Field(default_factory=list)

    summary: str

    uncertainties: list[str] = Field(default_factory=list)

    rag_used: bool = False

    web_search_used: bool = False

    reusable_assessment: bool = False

    evaluation_version: str = "1.0.0"

    prompt_version: str = "1.0.0"

    model_name: str | None = None

    handoff_required: bool = False