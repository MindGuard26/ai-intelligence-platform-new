
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

from intelligence.policy import event_weight, time_decay


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class ExposureEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

    misinformation_score: float | None = Field(default=None, ge=0, le=1)
    disturbing_score: float | None = Field(default=None, ge=0, le=1)
    fear_anxiety_score: float | None = Field(default=None, ge=0, le=1)

    evaluation_result: str = "INCONCLUSIVE"


class DimensionState(BaseModel):
    weighted_score: float = 0.0
    weighted_exposure: float = 0.0
    exposure_count: int = 0
    high_exposure_count: int = 0
    average_score: float = 0.0


class IntelligenceState(BaseModel):
    user_id: str
    generated_at: datetime
    state_version: int = 1
    methodology_version: str = "2.1.0"

    window_days: int = 30
    total_exposures: int = 0
    evaluated_exposures: int = 0
    inconclusive_exposures: int = 0

    misinformation: DimensionState = Field(default_factory=DimensionState)
    disturbing_content: DimensionState = Field(default_factory=DimensionState)
    fear_anxiety: DimensionState = Field(default_factory=DimensionState)

    overall_exposure_index: float = 0.0
    trend: Literal[
        "INSUFFICIENT_DATA",
        "LOW",
        "MODERATE",
        "ELEVATED",
    ] = "INSUFFICIENT_DATA"

    interpretation: str = "Insufficient evaluated exposure history."


class Agent2:
    THRESHOLD = 0.60
    HALF_LIFE_DAYS = 14.0
    MINIMUM_EVALUATED_EVENTS = 5

    DIMENSIONS = {
        "misinformation": "misinformation_score",
        "disturbing_content": "disturbing_score",
        "fear_anxiety": "fear_anxiety_score",
    }

    def update(
        self,
        user_id: str,
        events: list[ExposureEvent],
        window_days: int = 30,
        previous_state: dict | None = None,
    ) -> IntelligenceState:
        if not user_id:
            raise ValueError("user_id is required")

        if not 1 <= window_days <= 365:
            raise ValueError("window_days must be between 1 and 365")

        now = utc_now()
        cutoff = now - timedelta(days=window_days)

        # Previous state is used for versioning only.
        # Scores are recalculated from the complete current window.
        previous_version = 0

        if previous_state:
            previous = IntelligenceState.model_validate(previous_state)

            if previous.user_id != user_id:
                raise ValueError("previous_state belongs to another user")

            previous_version = previous.state_version

        state = IntelligenceState(
            user_id=user_id,
            generated_at=now,
            state_version=previous_version + 1,
            window_days=window_days,
        )

        dimensions = {
            name: DimensionState()
            for name in self.DIMENSIONS
        }

        # Prevent accidental duplicate counting if the caller supplies
        # the same database event more than once.
        unique_events: dict[str, ExposureEvent] = {}

        for event in events:
            unique_events.setdefault(event.event_id, event)

        valid_events = []

        for event in unique_events.values():
            occurred_at = as_utc(event.occurred_at)

            if cutoff <= occurred_at <= now:
                valid_events.append(
                    event.model_copy(update={"occurred_at": occurred_at})
                )

        valid_events.sort(key=lambda item: item.occurred_at)

        state.total_exposures = len(valid_events)

        for event in valid_events:
            result = event.evaluation_result.upper()

            if result not in {"HIT", "MISS"}:
                state.inconclusive_exposures += 1
                continue

            weight = event_weight(event.event_type)
            decay = time_decay(
                event.occurred_at,
                now,
                self.HALF_LIFE_DAYS,
            )
            effective_weight = weight * decay

            event_has_valid_score = False

            for dimension_name, score_field in self.DIMENSIONS.items():
                score = getattr(event, score_field)

                # A missing score for one dimension does not invalidate
                # valid scores for the other dimensions.
                if score is None:
                    continue

                event_has_valid_score = True
                metric = dimensions[dimension_name]

                metric.weighted_score += score * effective_weight
                metric.weighted_exposure += effective_weight
                metric.exposure_count += 1

                if score >= self.THRESHOLD:
                    metric.high_exposure_count += 1

            if event_has_valid_score:
                state.evaluated_exposures += 1
            else:
                state.inconclusive_exposures += 1

        dimension_averages = []

        for metric in dimensions.values():
            if metric.weighted_exposure > 0:
                metric.average_score = round(
                    metric.weighted_score / metric.weighted_exposure,
                    4,
                )
                dimension_averages.append(metric.average_score)

        state.misinformation = dimensions["misinformation"]
        state.disturbing_content = dimensions["disturbing_content"]
        state.fear_anxiety = dimensions["fear_anxiety"]

        if dimension_averages:
            state.overall_exposure_index = round(
                sum(dimension_averages) / len(dimension_averages),
                4,
            )

        if state.evaluated_exposures < self.MINIMUM_EVALUATED_EVENTS:
            state.trend = "INSUFFICIENT_DATA"
            state.interpretation = (
                "There is not enough evaluated exposure data "
                "to calculate a reliable indicator."
            )
        elif state.overall_exposure_index >= 0.60:
            state.trend = "ELEVATED"
            state.interpretation = (
                "The evaluated content in this window shows a "
                "relatively high exposure indicator."
            )
        elif state.overall_exposure_index >= 0.30:
            state.trend = "MODERATE"
            state.interpretation = (
                "The evaluated content in this window shows a "
                "moderate exposure indicator."
            )
        else:
            state.trend = "LOW"
            state.interpretation = (
                "The evaluated content in this window shows a "
                "relatively low exposure indicator."
            )

        return state
