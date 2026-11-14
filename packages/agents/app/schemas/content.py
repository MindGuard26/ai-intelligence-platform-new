from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.evaluation.requirements import (
    EvaluationDimension,
    EvaluationResult,
    Severity,
)


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContentEvaluationInput(StrictSchema):
    content_id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    content_type: str = "text"
    platform: str | None = None

    # Optional context; never assume missing information.
    metadata: dict[str, str | int | float | bool | None] = Field(
        default_factory=dict
    )


class EvidenceItem(StrictSchema):
    claim: str
    explanation: str
    source: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class DimensionAssessment(StrictSchema):
    dimension: EvaluationDimension
    score: float = Field(ge=0.0, le=1.0)
    severity: Severity

    findings: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)

    reasoning: str
    confidence: float = Field(ge=0.0, le=1.0)


class ContentEvaluationOutput(StrictSchema):
    content_id: str

    result: EvaluationResult

    misinformation: DimensionAssessment
    disturbing_content: DimensionAssessment
    fear_anxiety: DimensionAssessment

    overall_confidence: float = Field(ge=0.0, le=1.0)

    summary: str
    uncertainties: list[str] = Field(default_factory=list)

    evaluation_version: str = "1.0.0"
    prompt_version: str = "1.0.0"
    model_name: str | None = None