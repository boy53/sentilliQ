"""Tests for experimental 50/35/15 weights, OCR double-counting prevention, and bias."""

import pytest

from ai.fusion.config import FusionConfig
from ai.fusion.inference.service import FusionService
from ai.fusion.tests.conftest import (
    make_cross_modal,
    make_nlp_result,
    make_ocr_result,
    make_vision_result,
)
from shared.contracts.enums import BiasSlant, ModalityName, ModuleStatus


def test_experimental_default_weights_apply_when_three_orthogonal_signals_active() -> None:
    """With NLP, Vision, and CrossModal active, exact 50% / 35% / 15% weights apply."""
    cfg = FusionConfig()
    assert cfg.nlp_weight == 0.50
    assert cfg.vision_weight == 0.35
    assert cfg.ocr_weight == 0.15

    svc = FusionService(cfg)
    result = svc.fuse(
        nlp=make_nlp_result(risk_score=0.80, confidence=0.90),
        vision=make_vision_result(visual_risk_score=0.40, confidence=0.85),
        ocr=make_ocr_result(),
        cross_modal=make_cross_modal(similarity_score=0.20, confidence=0.88),
    )

    by_mod = {c.modality: c for c in result.contributions}
    assert by_mod[ModalityName.NLP].normalized_weight == pytest.approx(0.50)
    assert by_mod[ModalityName.VISION].normalized_weight == pytest.approx(0.35)
    assert by_mod[ModalityName.CROSS_MODAL].normalized_weight == pytest.approx(0.15)
    assert by_mod[ModalityName.OCR].included_in_score is False
    # Expected: 0.50*0.80 + 0.35*0.40 + 0.15*(1.0 - 0.20) = 0.40 + 0.14 + 0.12 = 0.66
    assert result.overall_risk_score == pytest.approx(0.66, abs=1e-4)
    assert result.assessment_label == "needs_verification"


def test_ocr_double_counting_prevented_when_nlp_already_analyzed_ocr_text() -> None:
    """OCR text scored inside NLP is excluded from a duplicate OCR contribution."""
    svc = FusionService(FusionConfig())
    result = svc.fuse(
        nlp=make_nlp_result(risk_score=0.70, confidence=0.88),
        vision=make_vision_result(visual_risk_score=0.30, confidence=0.84),
        ocr=make_ocr_result(
            cleaned_text="SHOCKING!! SECRET CURFEW DECLARED TONIGHT!!",
            confidence=0.92,
        ),
        cross_modal=None,
    )

    by_mod = {c.modality: c for c in result.contributions}
    assert by_mod[ModalityName.OCR].included_in_score is False
    assert by_mod[ModalityName.OCR].normalized_weight == 0.0
    assert by_mod[ModalityName.OCR].raw_risk_score is None
    assert "ocr_double_counting_prevented" in result.warnings

    # Weights renormalize over active NLP (0.50 / 0.85) and Vision (0.35 / 0.85).
    assert by_mod[ModalityName.NLP].normalized_weight == pytest.approx(0.5882, abs=1e-3)
    assert by_mod[ModalityName.VISION].normalized_weight == pytest.approx(0.4118, abs=1e-3)
    expected = round(0.70 * (0.50 / 0.85) + 0.30 * (0.35 / 0.85), 4)
    assert result.overall_risk_score == pytest.approx(expected, abs=1e-3)


def test_standalone_ocr_evidence_participates_only_when_nlp_unavailable() -> None:
    """When NLP could not score text, standalone OCR overlay evidence joins safely."""
    svc = FusionService(FusionConfig())
    result = svc.fuse(
        nlp=make_nlp_result(status=ModuleStatus.UNAVAILABLE_MODEL),
        vision=make_vision_result(visual_risk_score=0.20, confidence=0.85),
        ocr=make_ocr_result(
            cleaned_text="URGENT SHOCKING LEAKED WARNING CURFEW NOW!!",
            confidence=0.92,
        ),
    )

    by_mod = {c.modality: c for c in result.contributions}
    assert by_mod[ModalityName.NLP].included_in_score is False
    assert by_mod[ModalityName.VISION].included_in_score is True
    assert by_mod[ModalityName.OCR].included_in_score is True
    assert by_mod[ModalityName.VISION].normalized_weight == pytest.approx(0.70, abs=1e-3)
    assert by_mod[ModalityName.OCR].normalized_weight == pytest.approx(0.30, abs=1e-3)


def test_political_media_bias_slant_does_not_inflate_risk_score() -> None:
    """Left/Center/Right ideological slant provides context without altering risk score."""
    svc = FusionService(FusionConfig())
    center = svc.fuse(
        nlp=make_nlp_result(risk_score=0.25, confidence=0.88, bias_slant=BiasSlant.CENTER)
    )
    left = svc.fuse(
        nlp=make_nlp_result(risk_score=0.25, confidence=0.88, bias_slant=BiasSlant.LEFT)
    )
    right = svc.fuse(
        nlp=make_nlp_result(risk_score=0.25, confidence=0.88, bias_slant=BiasSlant.RIGHT)
    )

    assert center.overall_risk_score == left.overall_risk_score == right.overall_risk_score == 0.25
    assert any("ideological context" in line for line in left.key_findings)
