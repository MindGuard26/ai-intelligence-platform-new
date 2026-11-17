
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
    previous_state: dict | None,
    events: list[dict],
    window_days: int = 30,
) -> dict:

    normalized_events = []

    for event in events:
        evaluation = event.get("evaluation") or {}

        misinformation = evaluation.get("misinformation", {})
        disturbing = evaluation.get("disturbing_content", {})
        fear = evaluation.get("fear_anxiety", {})

        result = evaluation.get("result", "INCONCLUSIVE")

        normalized_events.append(
            ExposureEvent(
                event_id=event["event_id"],
                event_type=event["event_type"],
                occurred_at=parse_datetime(event["occurred_at"]),
                misinformation_score=(
                    misinformation.get("score")
                    if result != "INCONCLUSIVE"
                    else None
                ),
                disturbing_score=(
                    disturbing.get("score")
                    if result != "INCONCLUSIVE"
                    else None
                ),
                fear_anxiety_score=(
                    fear.get("score")
                    if result != "INCONCLUSIVE"
                    else None
                ),
                evaluation_result=result,
            )
        )

    result = agent2.update(
        user_id=user_id,
        previous_state=previous_state,
        new_events=normalized_events,
        window_days=window_days,
    )

    return result.model_dump(mode="json")
