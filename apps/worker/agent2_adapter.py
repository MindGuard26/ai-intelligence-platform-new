from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from intelligence import Agent2, ExposureEvent


agent2 = Agent2()

DIMENSION_FIELDS = {
    "misinformation": "misinformation_score",
    "disturbing_content": "disturbing_score",
    "fear_anxiety": "fear_anxiety_score",
}


def parse_datetime(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value

    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                "occurred_at must be a valid ISO datetime string"
            ) from exc

    else:
        raise ValueError(
            "occurred_at must be a datetime or ISO datetime string"
        )

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def extract_score(
    evaluation: dict[str, Any],
    dimension: str,
) -> float | None:
    value = evaluation.get(dimension)

    if not isinstance(value, dict):
        return None

    raw_score = value.get("score")

    if raw_score is None or isinstance(raw_score, bool):
        return None

    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        return None

    if not 0.0 <= score <= 1.0:
        return None

    return score


def get_dimension_eligibility(
    evaluation: dict[str, Any],
) -> dict[str, bool]:
    raw = evaluation.get("dimension_eligibility")

    if not isinstance(raw, dict):
        # Old or malformed evaluations must not contribute scores.
        return {
            dimension: False
            for dimension in DIMENSION_FIELDS
        }

    return {
        dimension: raw.get(dimension) is True
        for dimension in DIMENSION_FIELDS
    }


def evaluate_user_exposure(
    user_id: str,
    events: list[dict[str, Any]],
    window_days: int = 30,
    previous_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not user_id:
        raise ValueError("user_id is required")

    normalized_events: list[ExposureEvent] = []

    for event in events:
        event_id = event.get("event_id")

        if not event_id:
            raise ValueError(
                "Every exposure event must have event_id"
            )

        if "occurred_at" not in event:
            raise ValueError(
                f"Exposure event {event_id} is missing occurred_at"
            )

        evaluation = event.get("evaluation") or {}

        if not isinstance(evaluation, dict):
            evaluation = {}

        result = str(
            evaluation.get("result", "INCONCLUSIVE")
        ).upper()

        if result not in {"HIT", "MISS", "INCONCLUSIVE"}:
            result = "INCONCLUSIVE"

        eligibility = get_dimension_eligibility(evaluation)

        dimension_scores: dict[str, float | None] = {}

        for dimension, field_name in DIMENSION_FIELDS.items():
            score = extract_score(evaluation, dimension)

            dimension_scores[field_name] = (
                score if eligibility[dimension] else None
            )

        normalized_events.append(
            ExposureEvent(
                event_id=str(event_id),
                event_type=str(
                    event.get("event_type") or "impression"
                ),
                occurred_at=parse_datetime(event["occurred_at"]),
                misinformation_score=dimension_scores[
                    "misinformation_score"
                ],
                disturbing_score=dimension_scores[
                    "disturbing_score"
                ],
                fear_anxiety_score=dimension_scores[
                    "fear_anxiety_score"
                ],
                evaluation_result=result,
            )
        )

    result = agent2.update(
        user_id=user_id,
        events=normalized_events,
        window_days=window_days,
        previous_state=previous_state,
    )

    return result.model_dump(mode="json")