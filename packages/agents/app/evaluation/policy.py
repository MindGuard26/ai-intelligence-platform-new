from enum import StrEnum


class EvaluationResult(StrEnum):
    HIT = "HIT"
    MISS = "MISS"
    INCONCLUSIVE = "INCONCLUSIVE"


class ClaimVerdict(StrEnum):
    SUPPORTED = "SUPPORTED"
    REFUTED = "REFUTED"
    MIXED = "MIXED"
    UNVERIFIED = "UNVERIFIED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class Severity(StrEnum):
    NONE = "none"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class EvidenceSourceType(StrEnum):
    RAG = "rag"
    WEB = "web"
    MODEL = "model"


# Initial thresholds only. These must eventually be calibrated
# against a labelled and human-reviewed validation dataset.
class ScoringPolicy:
    MISINFORMATION_THRESHOLD = 0.60
    DISTURBING_THRESHOLD = 0.60
    FEAR_ANXIETY_THRESHOLD = 0.60

    MINIMUM_CONFIDENCE = 0.60

    @classmethod
    def severity(cls, score: float) -> Severity:
        if score < 0.10:
            return Severity.NONE
        if score < 0.30:
            return Severity.LOW
        if score < 0.60:
            return Severity.MODERATE
        if score < 0.85:
            return Severity.HIGH
        return Severity.CRITICAL

    @classmethod
    def classify(
        cls,
        misinformation: float,
        disturbing: float,
        fear_anxiety: float,
        confidence: float,
    ) -> EvaluationResult:

        if confidence < cls.MINIMUM_CONFIDENCE:
            return EvaluationResult.INCONCLUSIVE

        harmful = (
            misinformation >= cls.MISINFORMATION_THRESHOLD
            or disturbing >= cls.DISTURBING_THRESHOLD
            or fear_anxiety >= cls.FEAR_ANXIETY_THRESHOLD
        )

        return (
            EvaluationResult.HIT
            if harmful
            else EvaluationResult.MISS
        )   