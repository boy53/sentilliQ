"""Tests for calibration, configurable weights, confidence weighting, and offline tuning."""

import pytest

from ai.fusion.calibration.calibrators import (
    apply_confidence_shrinkage,
    apply_temperature_scaling,
)
from ai.fusion.calibration.tune_weights import CalibrationSample, tune_fusion_parameters
from ai.fusion.config import FusionConfig
from ai.fusion.inference.service import FusionService
from ai.fusion.tests.conftest import (
    make_cross_modal,
    make_nlp_result,
    make_ocr_result,
    make_vision_result,
)
from shared.contracts.enums import ModalityName


def test_temperature_scaling_and_confidence_shrinkage_properties() -> None:
    """T > 1 softens extreme logits toward 0.50; shrinkage pulls low-confidence toward 0.50."""
    assert apply_temperature_scaling(0.90, temperature=1.0) == pytest.approx(0.90)
    softened = apply_temperature_scaling(0.90, temperature=2.0)
    sharpened = apply_temperature_scaling(0.90, temperature=0.5)
    assert 0.50 < softened < 0.90
    assert sharpened > 0.90

    shrunk = apply_confidence_shrinkage(0.90, confidence=0.50, gamma=1.0)
    assert shrunk == pytest.approx(0.70, abs=1e-4)


def test_configurable_weights_and_confidence_weighting_renormalize_cleanly() -> None:
    """Custom weights and confidence weighting preserve sum(normalized_weight)==1.0."""
    custom = FusionService(
        FusionConfig(
            nlp_temperature=1.5,
            vision_temperature=1.2,
            confidence_shrinkage_gamma=1.0,
            confidence_weighting_power=1.0,
        )
    ).with_weights(nlp_weight=0.60, vision_weight=0.25, ocr_weight=0.15)

    res = custom.fuse(
        nlp=make_nlp_result(risk_score=0.88, confidence=0.90),
        vision=make_vision_result(visual_risk_score=0.20, confidence=0.60),
        ocr=make_ocr_result(),
        cross_modal=make_cross_modal(similarity_score=0.30, confidence=0.80),
    )

    active = [c for c in res.contributions if c.included_in_score]
    assert sum(c.normalized_weight for c in active) == pytest.approx(1.0, abs=1e-4)
    assert res.model_meta is not None and res.model_meta.calibrated is True
    by_mod = {c.modality: c for c in res.contributions}
    assert by_mod[ModalityName.NLP].base_weight == 0.60
    assert by_mod[ModalityName.VISION].base_weight == 0.25


def test_offline_weight_and_temperature_tuning_improves_brier_with_missing_modalities() -> None:
    """Simplex tuner + temperature grid reduces or matches baseline Brier on mixed data."""
    samples = [
        CalibrationSample(label=1, nlp_score=0.92, vision_score=0.80, ocr_score=0.75),
        CalibrationSample(label=1, nlp_score=0.88, vision_score=None, ocr_score=0.82),
        CalibrationSample(label=1, nlp_score=0.85, vision_score=0.90, ocr_score=None),
        CalibrationSample(label=1, nlp_score=0.78, vision_score=0.72, ocr_score=0.70),
        CalibrationSample(label=0, nlp_score=0.10, vision_score=0.15, ocr_score=0.20),
        CalibrationSample(label=0, nlp_score=0.12, vision_score=None, ocr_score=0.18),
        CalibrationSample(label=0, nlp_score=0.08, vision_score=0.22, ocr_score=None),
        CalibrationSample(label=0, nlp_score=0.20, vision_score=0.18, ocr_score=0.15),
    ]
    tuned = tune_fusion_parameters(samples, step=0.10)
    assert tuned.nlp_weight + tuned.vision_weight + tuned.ocr_weight == pytest.approx(1.0, abs=1e-4)
    assert tuned.brier_after <= tuned.brier_before + 1e-6
