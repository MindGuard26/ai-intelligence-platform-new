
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

        # Independent disturbing/fear indicators can trigger HIT.
        disturbing_hit = (
            disturbing >= settings.DISTURBING_THRESHOLD
        )

        fear_hit = (
            fear_anxiety >= settings.FEAR_ANXIETY_THRESHOLD
        )

        # Factual misinformation requires a supported factual verdict.
        misinformation_hit = (
            misinformation_verdict in {
                ClaimVerdict.REFUTED,
                ClaimVerdict.MIXED,
            }
            and misinformation >= settings.MISINFORMATION_THRESHOLD
        )

        # A high-confidence harmful-content signal can independently
        # trigger HIT. Low-confidence signals cannot.
        if confidence >= settings.MINIMUM_CONFIDENCE:
            if misinformation_hit or disturbing_hit or fear_hit:
                return EvaluationResult.HIT

        if confidence < settings.MINIMUM_CONFIDENCE:
            return EvaluationResult.INCONCLUSIVE

        if misinformation_verdict == ClaimVerdict.UNVERIFIED:
            return EvaluationResult.INCONCLUSIVE

        return EvaluationResult.MISS