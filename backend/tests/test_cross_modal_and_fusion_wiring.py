"""Unit tests for cross-modal consistency and conflict-aware verification key findings."""

from app.services.analysis_orchestrator import _merge_verification_findings
from app.services.cross_modal import compute_cross_modal_consistency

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


def _make_ocr(text: str, status: ModuleStatus = ModuleStatus.SUCCESS) -> OCRResult:
    return OCRResult(
        status=status,
        confidence=0.90 if status == ModuleStatus.SUCCESS else None,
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
        geo_res=_make_geo(conflict=False),
        sentence_embedder=_StubEmbedder([[1.0, 0.0], [0.95, 0.05]]),
    )
    assert res is not None
    assert res.mismatch_suspected is True
    assert res.similarity_score is not None and res.similarity_score <= 0.35
    assert "conflicting event dates" in (res.summary or "")


def test_cross_modal_detects_exif_conflict_and_abstains_on_short_watermark() -> None:
    geo_res = compute_cross_modal_consistency(
        primary_text="Flooding blocked main highway in Karachi today.",
        ocr_res=_make_ocr("Dawn News", status=ModuleStatus.MISSING_RESULTS),
        geo_res=_make_geo(conflict=True),
        sentence_embedder=None,
    )
    assert geo_res is not None
    assert geo_res.mismatch_suspected is True
    assert geo_res.similarity_score == 0.18

    no_conflict = compute_cross_modal_consistency(
        primary_text="Flooding blocked main highway in Karachi today.",
        ocr_res=_make_ocr("Dawn News"),
        geo_res=_make_geo(conflict=False),
        sentence_embedder=None,
    )
    assert no_conflict is None


def test_cross_modal_text_path_abstains_without_ocr_and_flags_geo_conflict() -> None:
    no_signal = compute_cross_modal_consistency(
        primary_text=(
            "Municipal officials confirmed the water treatment plant resumed "
            "normal operations after the weekend power outage."
        ),
        ocr_res=None,
        geo_res=_make_geo(conflict=False),
        sentence_embedder=None,
    )
    assert no_signal is None

    geo_only = compute_cross_modal_consistency(
        primary_text=(
            "Municipal officials confirmed the water treatment plant resumed "
            "normal operations after the weekend power outage."
        ),
        ocr_res=None,
        geo_res=_make_geo(conflict=True),
        sentence_embedder=None,
    )
    assert geo_only is not None
    assert geo_only.mismatch_suspected is True
    assert geo_only.similarity_score == 0.18


def test_cross_modal_rewards_aligned_content_and_preserves_merge_contract() -> None:
    aligned = compute_cross_modal_consistency(
        primary_text="Severe storm floods roads across Karachi port district on Friday.",
        ocr_res=_make_ocr("Karachi port district roads flooded after severe storm on Friday."),
        geo_res=_make_geo(conflict=False),
        sentence_embedder=_StubEmbedder([[0.9, 0.1], [0.88, 0.12]]),
    )
    assert aligned is not None
    assert aligned.mismatch_suspected is False
    assert aligned.similarity_score is not None and aligned.similarity_score >= 0.70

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
