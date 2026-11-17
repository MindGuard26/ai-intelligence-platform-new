
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from intelligence.policy import (
    event_weight,
    time_decay,
)


class ExposureEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

    misinformation_score: float | None = Field(
        default=None, ge=0, le=1
    )
    disturbing_score: float | None = Field(
        default=None, ge=0, le=1
    )
    fear_anxiety_score: float | None = Field(
        default=None, ge=0, le=1
    )

    evaluation_result: Literal[
        "HIT", "MISS", "INCONCLUSIVE"
    ] = "INCONCLUSIVE"


class DimensionState(BaseModel):
    weighted_score: float = 0.0
    weighted_exposure: float = 0.0
    exposure_count: int = 0
    high_exposure_count: int = 0


class IntelligenceState(BaseModel):
    user_id: str
    generated_at: datetime
    state_version: int = 0
    methodology_version: str = "2.0.0"

    total_exposures: int = 0
    evaluated_exposures: int = 0
    inconclusive_exposures: int = 0

    misinformation: DimensionState = Field(
        default_factory=DimensionState
    )
    disturbing_content: DimensionState = Field(
        default_factory=DimensionState
    )
    fear_anxiety: DimensionState = Field(
        default_factory=DimensionState
    )

    overall_exposure_index: float = 0.0

    trend: Literal[
        "INSUFFICIENT_DATA",
        "LOW",
        "MODERATE",
        "ELEVATED",
    ] = "INSUFFICIENT_DATA"

    interpretation: str = (
        "Insufficient evaluated exposure history."
    )


class Agent2:
    THRESHOLD = 0.60
    HALF_LIFE_DAYS = 14.0
    MINIMUM_EVALUATED_EVENTS = 5

    def update(
        self,
        user_id: str,
        previous_state: dict | None,
        new_events: list[ExposureEvent],
        window_days: int = 30,
    ) -> IntelligenceState:

        if not 1 <= window_days <= 365:
            raise ValueError("Invalid observation window.")

        now = datetime.now(timezone.utc)

        previous = (
            IntelligenceState.model_validate(previous_state)
            if previous_state
            else IntelligenceState(
                user_id=user_id,
                generated_at=now,
            )
        )

        if previous.user_id != user_id:
            raise ValueError("State belongs to another user.")

        state = previous.model_copy(deep=True)

        dimensions = {
            "misinformation": state.misinformation,
            "disturbing_content": state.disturbing_content,
            "fear_anxiety": state.fear_anxiety,
        }

        for event in new_events:
            state.total_exposures += 1

            if event.evaluation_result == "INCONCLUSIVE":
                state.inconclusive_exposures += 1
                continue

            scores = {
                "misinformation": event.misinformation_score,
                "disturbing_content": event.disturbing_score,
                "fear_anxiety": event.fear_anxiety_score,
            }

            if any(value is None for value in scores.values()):
                state.inconclusive_exposures += 1
                continue

            weight = event_weight(event.event_type)
            decay = time_decay(
                event.occurred_at,
                now,
                self.HALF_LIFE_DAYS,
            )

            effective_weight = weight * decay

            state.evaluated_exposures += 1

            for name, score in scores.items():
                metric = dimensions[name]

                metric.weighted_score += (
                    float(score) * effective_weight
                )

                metric.weighted_exposure += effective_weight
                metric.exposure_count += 1

                if score >= self.THRESHOLD:
                    metric.high_exposure_count += 1

        means = []

        for metric in dimensions.values():
            if metric.weighted_exposure > 0:
                means.append(
                    metric.weighted_score /
                    metric.weighted_exposure
                )

        state.overall_exposure_index = (
            round(sum(means) / len(means), 4)
            if means else 0.0
        )

        if state.evaluated_exposures < self.MINIMUM_EVALUATED_EVENTS:
            state.trend = "INSUFFICIENT_DATA"
        elif state.overall_exposure_index >= 0.60:
            state.trend = "ELEVATED"
        elif state.overall_exposure_index >= 0.30:
            state.trend = "MODERATE"
        else:
            state.trend = "LOW"

        interpretations = {
            "INSUFFICIENT_DATA":
                "Insufficient evaluated exposure history.",
            "LOW":
                "Low measured exposure indicator.",
            "MODERATE":
                "Moderate measured exposure indicator.",
            "ELEVATED":
                "Elevated measured exposure indicator.",
        }

        state.user_id = user_id
        state.generated_at = now
        state.state_version += 1
        state.interpretation = interpretations[state.trend]

        return state
