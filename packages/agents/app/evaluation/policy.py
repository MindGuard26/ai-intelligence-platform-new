
from enum import Enum

from app.config.settings import settings


class EvaluationResult(str, Enum):
    HIT = "HIT"
    MISS = "MISS"
    INCONCLUSIVE = "INCONCLUSIVE"


class ClaimVerdict(str, Enum):
    SUPPORTED = "SUPPORTED"
    REFUTED = "REFUTED"
    MIXED = "MIXED"
    UNVERIFIED = "UNVERIFIED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class Severity(str, Enum):
    NONE = "NONE"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class EvidenceSourceType(str, Enum):
    RAG = "RAG"
    WEB = "WEB"
    MODEL = "MODEL"


class ScoringPolicy:

    @staticmethod
    def severity(score: float) -> Severity:
        if not 0.0 <= score <= 1.0:
            raise ValueError("Score must be between 0 and 1.")

        if score < 0.10:
            return Severity.NONE

        if score < 0.30:
            return Severity.LOW

        if score < 0.60:
            return Severity.MODERATE

        if score < 0.85:
            return Severity.HIGH

        return Severity.CRITICAL

    @staticmethod
    def classify(
        misinformation: float,
        misinformation_verdict: ClaimVerdict,
        disturbing: float,
        fear_anxiety: float,
        confidence: float,
    ) -> EvaluationResult:

        scores = (
            misinformation,
            disturbing,
            fear_anxiety,
            confidence,
        )

        if any(not 0.0 <= score <= 1.0 for score in scores):
            raise ValueError("All scores must be between 0 and 1.")

        if confidence < settings.MINIMUM_CONFIDENCE:
            return EvaluationResult.INCONCLUSIVE

        misinformation_hit = (
            misinformation_verdict in {
                ClaimVerdict.REFUTED,
                ClaimVerdict.MIXED,
            }
            and misinformation >= settings.MISINFORMATION_THRESHOLD
        )

        disturbing_hit = (
            disturbing >= settings.DISTURBING_THRESHOLD
        )

        fear_hit = (
            fear_anxiety >= settings.FEAR_ANXIETY_THRESHOLD
        )

        if misinformation_hit or disturbing_hit or fear_hit:
            return EvaluationResult.HIT

        # A claim that cannot be verified is not automatically false.
        if misinformation_verdict == ClaimVerdict.UNVERIFIED:
            return EvaluationResult.INCONCLUSIVE

        return EvaluationResult.MISS
