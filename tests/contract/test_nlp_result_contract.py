"""Contract validation tests for extended NLPResult, NamedEntity, and NLPVerdict fields."""

import pytest
from pydantic import ValidationError

from shared.contracts import (
    CredibilityPrediction,
    LocationEntityType,
    ModuleStatus,
    NamedEntity,
    NLPResult,
    RiskTier,
)


def _base_credibility(
    *,
    risk_score: float = 0.85,
    risk_tier: RiskTier = RiskTier.HIGH,
    confidence: float = 0.70,
) -> CredibilityPrediction:
    return CredibilityPrediction(
        risk_score=risk_score,
        risk_tier=risk_tier,
        confidence=confidence,
    )


def test_nlp_result_accepts_valid_predictive_uncertain_insufficient_and_unavailable() -> None:
    """Valid NLPResult payloads across predictive, uncertain, insufficient, and unavailable."""
    entity = NamedEntity(
        text="Geneva",
        label="GPE",
        start_char=13,
        end_char=19,
        source="user_text",
        is_geographic=True,
        location_entity_type=LocationEntityType.GPE,
        confidence=None,
    )

    predictive = NLPResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.80,
        alphabetic_token_count=20,
        verdict="potentially_fake",
        predicted_label="fake",
        label_probabilities={"fake": 0.90, "reliable": 0.10},
        credibility=_base_credibility(risk_score=0.90, risk_tier=RiskTier.HIGH, confidence=0.80),
        entities=[entity],
    )
    assert predictive.verdict == "potentially_fake"

    uncertain = NLPResult(
        status=ModuleStatus.LOW_CONFIDENCE,
        confidence=0.20,
        alphabetic_token_count=20,
        verdict="uncertain",
        predicted_label="fake",
        label_probabilities={"fake": 0.60, "reliable": 0.40},
        credibility=_base_credibility(
            risk_score=0.60, risk_tier=RiskTier.MODERATE, confidence=0.20
        ),
    )
    assert uncertain.verdict == "uncertain"

    insufficient = NLPResult(
        status=ModuleStatus.INSUFFICIENT_INPUT,
        alphabetic_token_count=5,
        verdict="insufficient_information",
        entities=[entity],
    )
    assert insufficient.entities == [entity]

    unavailable = NLPResult(
        status=ModuleStatus.UNAVAILABLE_MODEL,
        alphabetic_token_count=20,
        verdict=None,
        entities=[entity],
    )
    assert unavailable.verdict is None
    assert len(unavailable.entities) == 1


def test_nlp_result_rejects_invalid_verdicts_probabilities_and_entities() -> None:
    """Contract blocks low_confidence + potentially_fake, invalid probs, and bad NamedEntity."""
    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.LOW_CONFIDENCE,
            confidence=0.20,
            alphabetic_token_count=20,
            verdict="potentially_fake",
            credibility=_base_credibility(
                risk_score=0.60, risk_tier=RiskTier.MODERATE, confidence=0.20
            ),
        )

    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.80,
            alphabetic_token_count=20,
            verdict="insufficient_information",
            credibility=_base_credibility(
                risk_score=0.90, risk_tier=RiskTier.HIGH, confidence=0.80
            ),
        )

    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.UNAVAILABLE_MODEL,
            alphabetic_token_count=20,
            label_probabilities={"fake": 0.5, "reliable": 0.5},
        )

    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.80,
            alphabetic_token_count=20,
            verdict="potentially_fake",
            label_probabilities={"fake": 0.3, "reliable": 0.3},
            credibility=_base_credibility(
                risk_score=0.90, risk_tier=RiskTier.HIGH, confidence=0.80
            ),
        )

    with pytest.raises(ValidationError):
        NamedEntity(
            text="Geneva",
            label="GPE",
            start_char=10,
            end_char=5,
            is_geographic=True,
            location_entity_type=LocationEntityType.GPE,
        )

    with pytest.raises(ValidationError):
        NamedEntity(
            text="Geneva",
            label="GPE",
            start_char=0,
            end_char=6,
            is_geographic=True,
            location_entity_type=None,
        )

    with pytest.raises(ValidationError):
        NamedEntity(
            text="GPS",
            label="EXIF_GPS",
            start_char=0,
            end_char=3,
            is_geographic=True,
            location_entity_type=LocationEntityType.EXIF_GPS,
        )
