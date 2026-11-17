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
    def dimension_eligibility(
        misinformation_verdict: ClaimVerdict,
        misinformation_confidence: float,
        disturbing_confidence: float,
        fear_anxiety_confidence: float,
    ) -> dict[str, bool]:
        confidences = (
            misinformation_confidence,
            disturbing_confidence,
            fear_anxiety_confidence,
        )

        if any(
            isinstance(value, bool)
            or not 0.0 <= value <= 1.0
            for value in confidences
        ):
            raise ValueError(
                "Dimension confidence values must be between 0 and 1."
            )

        minimum = settings.MINIMUM_CONFIDENCE

        return {
            "misinformation": (
                misinformation_verdict
                not in {
                    ClaimVerdict.UNVERIFIED,
                    ClaimVerdict.NOT_APPLICABLE,
                }
                and misinformation_confidence >= minimum
            ),
            "disturbing_content": (
                disturbing_confidence >= minimum
            ),
            "fear_anxiety": (
                fear_anxiety_confidence >= minimum
            ),
        }

    @staticmethod
    def classify(
        misinformation: float,
        misinformation_verdict: ClaimVerdict,
        disturbing: float,
        fear_anxiety: float,
        confidence: float,
        misinformation_confidence: float | None = None,
        disturbing_confidence: float | None = None,
        fear_anxiety_confidence: float | None = None,
    ) -> EvaluationResult:
        scores = (
            misinformation,
            disturbing,
            fear_anxiety,
            confidence,
        )

        if any(
            isinstance(value, bool)
            or not 0.0 <= value <= 1.0
            for value in scores
        ):
            raise ValueError(
                "All scores must be between 0 and 1."
            )

        # Backward-compatible fallback for any existing callers.
        misinformation_confidence = (
            confidence
            if misinformation_confidence is None
            else misinformation_confidence
        )
        disturbing_confidence = (
            confidence
            if disturbing_confidence is None
            else disturbing_confidence
        )
        fear_anxiety_confidence = (
            confidence
            if fear_anxiety_confidence is None
            else fear_anxiety_confidence
        )

        eligibility = ScoringPolicy.dimension_eligibility(
            misinformation_verdict=misinformation_verdict,
            misinformation_confidence=misinformation_confidence,
            disturbing_confidence=disturbing_confidence,
            fear_anxiety_confidence=fear_anxiety_confidence,
        )

        misinformation_hit = (
            eligibility["misinformation"]
            and misinformation_verdict in {
                ClaimVerdict.REFUTED,
                ClaimVerdict.MIXED,
            }
            and misinformation
            >= settings.MISINFORMATION_THRESHOLD
        )

        disturbing_hit = (
            eligibility["disturbing_content"]
            and disturbing >= settings.DISTURBING_THRESHOLD
        )

        fear_hit = (
            eligibility["fear_anxiety"]
            and fear_anxiety
            >= settings.FEAR_ANXIETY_THRESHOLD
        )

        # Any independently reliable harmful signal can trigger HIT.
        if misinformation_hit or disturbing_hit or fear_hit:
            return EvaluationResult.HIT

        misinformation_uncertain = (
            misinformation_verdict == ClaimVerdict.UNVERIFIED
            or (
                misinformation_verdict
                != ClaimVerdict.NOT_APPLICABLE
                and misinformation_confidence
                < settings.MINIMUM_CONFIDENCE
            )
        )

        other_dimension_uncertain = (
            disturbing_confidence < settings.MINIMUM_CONFIDENCE
            or fear_anxiety_confidence < settings.MINIMUM_CONFIDENCE
        )

        if misinformation_uncertain or other_dimension_uncertain:
            return EvaluationResult.INCONCLUSIVE

        return EvaluationResult.MISS