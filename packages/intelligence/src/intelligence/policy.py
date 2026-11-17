
from datetime import datetime, timezone
from math import exp


EVENT_WEIGHTS = {
    "impression": 1.0,
    "view": 1.0,
    "repeat_view": 1.2,
    "like": 1.1,
    "comment": 1.3,
    "save": 1.4,
    "bookmark": 1.4,
    "share": 1.3,
}


def event_weight(event_type: str) -> float:
    return EVENT_WEIGHTS.get(event_type.lower(), 1.0)


def time_decay(
    occurred_at: datetime,
    now: datetime,
    half_life_days: float = 14.0,
) -> float:
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(
            tzinfo=timezone.utc
        )

    age_days = max(
        0.0,
        (now - occurred_at).total_seconds() / 86400,
    )

    return exp(
        -0.69314718056 * age_days / half_life_days
    )
