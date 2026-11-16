from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import BaseModel, Field

class ExposureEvent(BaseModel):
    occurred_at: datetime
    misinformation_score: float = Field(default=0, ge=0, le=1)
    disturbing_score: float = Field(default=0, ge=0, le=1)
    fear_anxiety_score: float = Field(default=0, ge=0, le=1)
    evaluation_result: Literal["HIT", "MISS", "INCONCLUSIVE"] = "INCONCLUSIVE"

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
    trend: Literal["INSUFFICIENT_DATA", "LOW", "MODERATE", "ELEVATED"]
    interpretation: str
    methodology_version: str = "1.0.0"

class Agent2:
    """Deterministic exposure aggregation; not a clinical or diagnostic model."""
    @staticmethod
    def _dimension(values: list[float], threshold: float) -> DimensionMetrics:
        return DimensionMetrics(
            exposure_count=len(values),
            mean_score=round(sum(values) / len(values), 4) if values else 0.0,
            high_exposure_count=sum(v >= threshold for v in values),
        )

    def evaluate(self, user_id: str, events: list[ExposureEvent], window_days: int = 30) -> IntelligenceResult:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=window_days)
        selected = [e for e in events if e.occurred_at >= cutoff]
        mis = [e.misinformation_score for e in selected]
        dis = [e.disturbing_score for e in selected]
        fear = [e.fear_anxiety_score for e in selected]
        hit_count = sum(e.evaluation_result == "HIT" for e in selected)
        inconclusive = sum(e.evaluation_result == "INCONCLUSIVE" for e in selected)
        # Equal-weighted average of the three mean dimension scores. This is an
        # exposure indicator, not a probability or clinical risk score.
        means = [sum(x)/len(x) if x else 0.0 for x in (mis, dis, fear)]
        index = round(sum(means) / 3, 4) if selected else 0.0
        trend = ("INSUFFICIENT_DATA" if len(selected) < 5 else
                 "ELEVATED" if index >= .60 else
                 "MODERATE" if index >= .30 else "LOW")
        return IntelligenceResult(
            user_id=user_id, generated_at=now, window_days=window_days,
            total_exposures=len(selected),
            evaluated_exposures=sum(e.evaluation_result != "INCONCLUSIVE" for e in selected),
            hit_count=hit_count, inconclusive_count=inconclusive,
            misinformation=self._dimension(mis, .60),
            disturbing_content=self._dimension(dis, .60),
            fear_anxiety=self._dimension(fear, .60),
            overall_exposure_index=index, trend=trend,
            interpretation=("Insufficient exposure history for a stable summary." if trend == "INSUFFICIENT_DATA" else
                "Elevated exposure indicator; review recent exposure patterns." if trend == "ELEVATED" else
                "Moderate exposure indicator; continue monitoring patterns." if trend == "MODERATE" else
                "Low measured exposure indicator in this observation window."),
        )
