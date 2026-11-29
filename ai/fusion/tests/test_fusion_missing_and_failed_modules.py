"""Tests for missing/failed module safety, zero penalties, and all 4 assessment labels."""

import pytest

from ai.fusion.config import FusionConfig
from ai.fusion.inference.service import FusionService
from ai.fusion.tests.conftest import (
    make_geo_result,
    make_nlp_result,
    make_ocr_result,
    make_vision_result,
)
from shared.contracts.enums import ModuleStatus, RiskTier


def test_failed_module_never_penalizes_or_implies_fake_content() -> None:
    """A crashed/failed Vision or NLP module never pulls score toward fake or zero."""
    svc = FusionService(FusionConfig())
    cred_nlp = make_nlp_result(risk_score=0.18, confidence=0.90)

    baseline_only = svc.fuse(nlp=cred_nlp, vision=None)
    with_failed_vision = svc.fuse(
        nlp=cred_nlp,
        vision=make_vision_result(status=ModuleStatus.FAILURE),
        ocr=make_ocr_result(status=ModuleStatus.UNAVAILABLE_MODEL),
    )

    assert with_failed_vision.overall_risk_score == baseline_only.overall_risk_score == 0.18
    assert with_failed_vision.assessment_label == "higher_credibility_indicators"
    assert with_failed_vision.risk_tier == RiskTier.LOW
    assert "module_failed:vision" in with_failed_vision.warnings


def test_all_four_assessment_labels_and_disagreement_or_geo_conflict_triggers() -> None:
    """Verify higher_credibility_indicators, needs_verification, suspicious, insufficient."""
    svc = FusionService(FusionConfig())

    # 1. higher_credibility_indicators: low risk, strong confidence, no disagreement.
    credible = svc.fuse(
        nlp=make_nlp_result(risk_score=0.15, confidence=0.88),
        vision=make_vision_result(visual_risk_score=0.20, confidence=0.86),
    )
    assert credible.assessment_label == "higher_credibility_indicators"
    assert credible.status == ModuleStatus.SUCCESS

    # 2. suspicious_indicators: high calibrated risk and strong confidence.
    suspicious = svc.fuse(
        nlp=make_nlp_result(risk_score=0.85, confidence=0.90),
        vision=make_vision_result(visual_risk_score=0.78, confidence=0.88),
    )
    assert suspicious.assessment_label == "suspicious_indicators"
    assert suspicious.risk_tier == RiskTier.HIGH

    # 3a. needs_verification via inter-modality disagreement (0.10 vs 0.85 while mean ~0.41 or <0.7)
    disagree = svc.fuse(
        nlp=make_nlp_result(risk_score=0.10, confidence=0.90),
        vision=make_vision_result(visual_risk_score=0.70, confidence=0.85),
    )
    assert disagree.overall_risk_score is not None and disagree.overall_risk_score < 0.40
    assert disagree.assessment_label == "needs_verification"
    assert "modality_disagreement_detected" in disagree.warnings

    # 3b. needs_verification via EXIF GPS location conflict even when risk scores look low.
    geo_conflict = svc.fuse(
        nlp=make_nlp_result(risk_score=0.15, confidence=0.90),
        vision=make_vision_result(visual_risk_score=0.15, confidence=0.90),
        geolocation=make_geo_result(conflict=True),
    )
    assert geo_conflict.risk_tier == RiskTier.LOW
    assert geo_conflict.assessment_label == "needs_verification"

    # 3c. needs_verification when confidence falls below decision_confidence_threshold (<0.55).
    low_conf = svc.fuse(
        nlp=make_nlp_result(status=ModuleStatus.LOW_CONFIDENCE, risk_score=0.82, confidence=0.44),
    )
    assert low_conf.status == ModuleStatus.LOW_CONFIDENCE
    assert low_conf.assessment_label == "needs_verification"

    # 4. insufficient_evidence when all modules are unavailable or failed.
    insufficient = svc.fuse(
        nlp=make_nlp_result(status=ModuleStatus.UNAVAILABLE_MODEL),
        vision=make_vision_result(status=ModuleStatus.FAILURE),
        ocr=make_ocr_result(status=ModuleStatus.MISSING_RESULTS),
    )
    assert insufficient.overall_risk_score is None
    assert insufficient.confidence is None
    assert insufficient.risk_tier == RiskTier.INCONCLUSIVE
    assert insufficient.assessment_label == "insufficient_evidence"
    assert pytest.approx(0.0) == sum(c.normalized_weight for c in insufficient.contributions)
