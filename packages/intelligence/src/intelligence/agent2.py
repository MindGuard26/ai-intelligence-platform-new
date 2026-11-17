
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ExposureEvent(BaseModel):
    occurred_at: datetime

    misinformation_score: float = Field(
        default=0, ge=0, le=1
    )
    disturbing_score: float = Field(
        default=0, ge=0, le=1
    )
    fear_anxiety_score: float = Field(
        default=0, ge=0, le=1
    )

    evaluation_result: Literal[
        "HIT", "MISS", "INCONCLUSIVE"
    ] = "INCONCLUSIVE"

    @field_validator("occurred_at")
    @classmethod
    def normalize_datetime(cls, value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)


class DimensionMetrics(BaseModel):
    exposure_count: int
    mean_score: float
    high_exposure_count: int


class IntelligenceResult(BaseModel):
    user_id: str
    generated_at: datetime
    window_days: int

    total_exposures: int
    evaluated_exposures: int
    hit_count: int
    inconclusive_count: int

    misinformation: DimensionMetrics
    disturbing_content: DimensionMetrics
    fear_anxiety: DimensionMetrics

    overall_exposure_index: float

    trend: Literal[
        "INSUFFICIENT_DATA",
        "LOW",
        "MODERATE",
        "ELEVATED",
    ]

    interpretation: str
    methodology_version: str = "1.1.0"


class Agent2:
    """
    Deterministic exposure aggregation.

    This is an informational exposure indicator,
    not a clinical or diagnostic model.
    """

    THRESHOLD = 0.60

    @staticmethod
    def _dimension(
        values: list[float],
    ) -> DimensionMetrics:

        return DimensionMetrics(
            exposure_count=len(values),
            mean_score=(
                round(sum(values) / len(values), 4)
                if values else 0.0
            ),
            high_exposure_count=sum(
                value >= Agent2.THRESHOLD
                for value in values
            ),
        )

    def evaluate(
        self,
        user_id: str,
        events: list[ExposureEvent],
        window_days: int = 30,
    ) -> IntelligenceResult:

        if not 1 <= window_days <= 365:
            raise ValueError(
                "window_days must be between 1 and 365."
            )

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=window_days)

        selected = [
            event for event in events
            if cutoff <= event.occurred_at <= now
        ]

        evaluated = [
            event for event in selected
            if event.evaluation_result != "INCONCLUSIVE"
        ]

        mis = [
            event.misinformation_score
            for event in evaluated
        ]

        disturbing = [
            event.disturbing_score
            for event in evaluated
        ]

        fear = [
            event.fear_anxiety_score
            for event in evaluated
        ]

        hit_count = sum(
            event.evaluation_result == "HIT"
            for event in selected
        )

        inconclusive_count = sum(
            event.evaluation_result == "INCONCLUSIVE"
            for event in selected
        )

        means = [
            sum(values) / len(values)
            for values in (mis, disturbing, fear)
            if values
        ]

        index = (
            round(sum(means) / len(means), 4)
            if evaluated else 0.0
        )

        if len(evaluated) < 5:
            trend = "INSUFFICIENT_DATA"
        elif index >= 0.60:
            trend = "ELEVATED"
        elif index >= 0.30:
            trend = "MODERATE"
        else:
            trend = "LOW"

        interpretations = {
            "INSUFFICIENT_DATA":
                "Insufficient evaluated exposure history for a stable summary.",
            "ELEVATED":
                "Elevated measured exposure indicator. Review recent exposure patterns.",
            "MODERATE":
                "Moderate measured exposure indicator. Continue monitoring patterns.",
            "LOW":
                "Low measured exposure indicator in this observation window.",
        }

        return IntelligenceResult(
            user_id=user_id,
            generated_at=now,
            window_days=window_days,
            total_exposures=len(selected),
            evaluated_exposures=len(evaluated),
            hit_count=hit_count,
            inconclusive_count=inconclusive_count,
            misinformation=self._dimension(mis),
            disturbing_content=self._dimension(disturbing),
            fear_anxiety=self._dimension(fear),
            overall_exposure_index=index,
            trend=trend,
            interpretation=interpretations[trend],
        )
