
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from intelligence import Agent2, ExposureEvent


agent2 = Agent2()


def parse_datetime(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("occurred_at must be a datetime or ISO datetime string")

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def extract_score(evaluation: dict, dimension: str) -> float | None:
    value = evaluation.get(dimension)

    if not isinstance(value, dict):
        return None

    score = value.get("score")

    if score is None:
        return None

    return float(score)


def evaluate_user_exposure(
    user_id: str,
    events: list[dict[str, Any]],
    window_days: int = 30,
    previous_state: dict | None = None,
) -> dict:
    normalized_events: list[ExposureEvent] = []

    for event in events:
        evaluation = event.get("evaluation") or {}

        if not isinstance(evaluation, dict):
            evaluation = {}

        result = str(
            evaluation.get("result", "INCONCLUSIVE")
        ).upper()

        # Only HIT and MISS are treated as completed evaluations.
        # Other result values are treated as inconclusive.
        if result not in {"HIT", "MISS"}:
            result = "INCONCLUSIVE"

        normalized_events.append(
            ExposureEvent(
                event_id=str(event["event_id"]),
                event_type=str(event.get("event_type", "impression")),
                occurred_at=parse_datetime(event["occurred_at"]),
                misinformation_score=(
                    extract_score(evaluation, "misinformation")
                    if result != "INCONCLUSIVE"
                    else None
                ),
                disturbing_score=(
                    extract_score(evaluation, "disturbing_content")
                    if result != "INCONCLUSIVE"
                    else None
                ),
                fear_anxiety_score=(
                    extract_score(evaluation, "fear_anxiety")
                    if result != "INCONCLUSIVE"
                    else None
                ),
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
