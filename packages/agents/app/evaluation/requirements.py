from enum import StrEnum


class EvaluationResult(StrEnum):
    HIT = "HIT"
    MISS = "MISS"
    INCONCLUSIVE = "INCONCLUSIVE"


class Severity(StrEnum):
    NONE = "none"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class EvaluationDimension(StrEnum):
    MISINFORMATION = "misinformation"
    DISTURBING_CONTENT = "disturbing_content"
    FEAR_ANXIETY = "fear_anxiety"


# Scores represent the estimated presence or intensity
# of the corresponding risk, not factual certainty.
SEVERITY_THRESHOLDS = {
    Severity.NONE: (0.00, 0.09),
    Severity.LOW: (0.10, 0.29),
    Severity.MODERATE: (0.30, 0.59),
    Severity.HIGH: (0.60, 0.84),
    Severity.CRITICAL: (0.85, 1.00),
}


# Initial operational thresholds.
# Calibrate these using a labelled evaluation dataset.
HIT_THRESHOLDS = {
    EvaluationDimension.MISINFORMATION: 0.60,
    EvaluationDimension.DISTURBING_CONTENT: 0.60,
    EvaluationDimension.FEAR_ANXIETY: 0.60,
}

MINIMUM_CONFIDENCE = 0.60


def classify_result(
    misinformation_score: float,
    disturbing_score: float,
    fear_anxiety_score: float,
    confidence: float,
) -> EvaluationResult:
    if confidence < MINIMUM_CONFIDENCE:
        return EvaluationResult.INCONCLUSIVE

    scores = {
        EvaluationDimension.MISINFORMATION: misinformation_score,
        EvaluationDimension.DISTURBING_CONTENT: disturbing_score,
        EvaluationDimension.FEAR_ANXIETY: fear_anxiety_score,
    }

    if any(
        score >= HIT_THRESHOLDS[dimension]
        for dimension, score in scores.items()
    ):
        return EvaluationResult.HIT

    return EvaluationResult.MISS