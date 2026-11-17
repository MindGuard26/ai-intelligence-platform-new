
from datetime import datetime, timezone

from intelligence import Agent2, ExposureEvent

agent2 = Agent2()


def parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def evaluate_user_exposure(
    user_id: str,
    events: list[dict],
    window_days: int,
) -> dict:

    normalized_events = []

    for event in events:
        evaluation = event.get("evaluation") or {}

        misinformation = evaluation.get(
            "misinformation", {}
        )
        disturbing = evaluation.get(
            "disturbing_content", {}
        )
        fear = evaluation.get(
            "fear_anxiety", {}
        )

        normalized_events.append(
            ExposureEvent(
                occurred_at=parse_datetime(
                    event["occurred_at"]
                ),
                misinformation_score=misinformation.get(
                    "score", 0
                ),
                disturbing_score=disturbing.get(
                    "score", 0
                ),
                fear_anxiety_score=fear.get(
                    "score", 0
                ),
                evaluation_result=evaluation.get(
                    "result", "INCONCLUSIVE"
                ),
            )
        )

    result = agent2.evaluate(
        user_id=user_id,
        events=normalized_events,
        window_days=window_days,
    )

    return result.model_dump(mode="json")
