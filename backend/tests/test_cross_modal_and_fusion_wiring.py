"""Unit tests for cross-modal consistency and conflict-aware verification key findings."""

import pytest
from app.services.analysis_orchestrator import _merge_verification_findings
from app.services.cross_modal import compute_cross_modal_consistency

from ai.fusion.inference.service import FusionService
from ai.fusion.tests.conftest import make_nlp_result
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import (
    GeocoderProvider,
    LocationEntityType,
    LocationProvenance,
    ModalityName,
    ModelRuntime,
    ModuleStatus,
    RiskTier,
)
from shared.contracts.fusion import FusionResult, ModalityContribution
from shared.contracts.geolocation import GeolocationResult, ResolvedLocation
from shared.contracts.ocr import OCRResult
from shared.contracts.verification import (
    ClaimBusterSourceResult,
    EvidenceVerificationResult,
    FactCheckSourceResult,
    NewsVerificationSourceResult,
)


def _make_ocr(text: str, *, confidence: float = 0.90) -> OCRResult:
    return OCRResult(
        status=ModuleStatus.LOW_CONFIDENCE if confidence < 0.50 else ModuleStatus.SUCCESS,
        confidence=confidence,
        raw_text=text,
        cleaned_text=text,
        alphabetic_token_count=len(text.split()),
        frames_sampled=1,
    )


def _make_geo(*, conflict: bool) -> GeolocationResult:
    return GeolocationResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.90,
        locations=[
            ResolvedLocation(
                surface_form="Geneva",
                resolved_name="Geneva, Switzerland",
                entity_type=LocationEntityType.GPE,
                provenance=LocationProvenance.USER_TEXT,
                latitude=46.2044,
                longitude=6.1432,
                country_code="CH",
                provider=GeocoderProvider.NOMINATIM,
                confidence=0.90,
            )
        ],
        exif_gps_present=conflict,
        coordinate_conflict_detected=conflict,
        conflict_summary="EXIF conflict detected." if conflict else None,
    )


class _StubEmbedder:
    def __init__(self, vecs: list[list[float]]) -> None:
        self._vecs = vecs
        self.model_meta = ModelMetadata(
            model_id="stub-minilm",
            model_version="1.0",
            runtime=ModelRuntime.PYTORCH,
            is_baseline=False,
        )

    def is_available(self) -> bool:
        return True

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        assert len(texts) == len(self._vecs)
        return self._vecs


def test_cross_modal_detects_date_conflict_and_disjoint_topic() -> None:
    res = compute_cross_modal_consistency(
        primary_text="Karachi commuter rail bridge reopened on April 12, 2024.",
        ocr_res=_make_ocr("Karachi commuter rail bridge reopened on April 12, 2020."),
        sentence_embedder=_StubEmbedder([[1.0, 0.0], [0.95, 0.05]]),
    )
    assert res is not None
    assert res.mismatch_suspected is True
    assert res.similarity_score is not None and res.similarity_score <= 0.35
    assert "conflicting event dates" in (res.summary or "")


def test_geo_conflict_remains_a_finding_without_a_synthetic_similarity_score() -> None:
    cross_modal = compute_cross_modal_consistency(
        primary_text="Flooding blocked main highway in Karachi today.",
        ocr_res=_make_ocr("Dawn News"),
    )
    assert cross_modal is None

    result = FusionService().fuse(
        nlp=make_nlp_result(risk_score=0.25),
        geolocation=_make_geo(conflict=True),
        cross_modal=cross_modal,
    )
    assert result.overall_risk_score == 0.25
    assert result.assessment_label == "needs_verification"
    assert "EXIF conflict detected." in result.key_findings


def test_cross_modal_does_not_treat_unrelated_dates_as_an_event_conflict() -> None:
    result = compute_cross_modal_consistency(
        primary_text="The emergency bridge repairs concluded in April 2024.",
        ocr_res=_make_ocr("Public school funding rose significantly in March 2020."),
    )
    assert result is None


def test_cross_modal_confidence_varies_with_ocr_and_weak_mismatches_do_not_score() -> None:
    text = "Karachi commuter rail bridge reopened on April 12, 2024."
    overlay = "Karachi commuter rail bridge reopened on April 12, 2020."
    strong_ocr = _make_ocr(overlay, confidence=0.90)
    weak_ocr = _make_ocr(overlay, confidence=0.35)
    strong = compute_cross_modal_consistency(primary_text=text, ocr_res=strong_ocr)
    weak = compute_cross_modal_consistency(primary_text=text, ocr_res=weak_ocr)
    assert strong is not None and weak is not None
    assert strong.mismatch_suspected is True and weak.mismatch_suspected is True
    assert strong.similarity_score is not None and strong.similarity_score == weak.similarity_score
    mismatch_strength = 1.0 - strong.similarity_score
    assert strong.confidence == pytest.approx(0.90 * mismatch_strength, abs=0.0001)
    assert weak.confidence == pytest.approx(0.35 * mismatch_strength, abs=0.0001)
    assert strong.status == ModuleStatus.SUCCESS
    assert weak.status == ModuleStatus.LOW_CONFIDENCE

    fusion = FusionService()
    nlp = make_nlp_result(risk_score=0.25)
    strong_score = fusion.fuse(nlp=nlp, ocr=strong_ocr, cross_modal=strong).overall_risk_score
    assert strong_score is not None and strong_score > 0.25
    weak_result = fusion.fuse(nlp=nlp, ocr=weak_ocr, cross_modal=weak)
    assert weak_result.overall_risk_score == 0.25
    assert weak_result.assessment_label == "needs_verification"


def test_cross_modal_alignment_is_context_and_verification_preserves_fusion_score() -> None:
    aligned = compute_cross_modal_consistency(
        primary_text="Severe storm floods roads across Karachi port district on Friday.",
        ocr_res=_make_ocr("Karachi port district roads flooded after severe storm on Friday."),
        sentence_embedder=_StubEmbedder([[0.9, 0.1], [0.88, 0.12]]),
    )
    assert aligned is not None
    assert aligned.mismatch_suspected is False
    assert aligned.similarity_score is not None and aligned.similarity_score >= 0.70
    aligned_result = FusionService().fuse(
        nlp=make_nlp_result(risk_score=0.80),
        cross_modal=aligned,
    )
    assert aligned_result.overall_risk_score == 0.80
    assert ModalityName.CROSS_MODAL in aligned_result.evaluated_modalities

    base = FusionResult(
        status=ModuleStatus.SUCCESS,
        overall_risk_score=0.82,
        confidence=0.80,
        risk_tier=RiskTier.HIGH,
        assessment_label="suspicious_indicators",
        summary="Test summary for fusion conflict check.",
        contributions=[
            ModalityContribution(
                modality=ModalityName.NLP,
                module_status=ModuleStatus.SUCCESS,
                included_in_score=True,
                raw_risk_score=0.82,
                base_weight=0.50,
                normalized_weight=1.0,
            )
        ],
        evaluated_modalities=[ModalityName.NLP],
        key_findings=["NLP contributed 100% weight."],
    )
    ver = EvidenceVerificationResult(
        status="completed",
        overall_verdict="supported",
        evidence_confidence=0.85,
        grounded_summary="Primary sources confirm claim.",
        processing_ms=10,
        fact_check=FactCheckSourceResult(status="available"),
        claimbuster=ClaimBusterSourceResult(status="available"),
        news_coverage=NewsVerificationSourceResult(status="available"),
    )
    merged = _merge_verification_findings(base, ver)
    assert merged.model_dump(exclude={"key_findings"}) == base.model_dump(exclude={"key_findings"})
    assert any("external evidence supported the claim" in f for f in merged.key_findings)
