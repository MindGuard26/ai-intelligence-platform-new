
from datetime import datetime

from intelligence import Agent2, ExposureEvent

agent2 = Agent2()


def evaluate_user_exposure(
    user_id: str,
    events: list[dict],
    window_days: int,
) -> dict:
    normalized_events = []

    for event in events:
        evaluation = event.get("evaluation") or {}

        normalized_events.append(
            ExposureEvent(
                occurred_at=datetime.fromisoformat(
                    event["occurred_at"].replace("Z", "+00:00")
                ),
                misinformation_score=(
                    evaluation.get("misinformation", {}).get("score", 0)
                ),
                disturbing_score=(
                    evaluation.get("disturbing_content", {}).get("score", 0)
                ),
                fear_anxiety_score=(
                    evaluation.get("fear_anxiety", {}).get("score", 0)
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
