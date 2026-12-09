"""Automated contract tests for shared Pydantic v2 schemas and non-penalization invariants."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app import schemas as backend_schemas
from pydantic import ValidationError

from shared import contracts as shared_contracts
from shared.constants import (
    MAX_IMAGE_SIZE_BYTES,
    MAX_TEXT_CHARS,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_SIZE_BYTES,
)
from shared.contracts import (
    DEFAULT_AI_DISCLAIMER,
    NON_PREDICTIVE_MODULE_STATUSES,
    SCHEMA_VERSION,
    AnalysisHistory,
    AnalysisHistoryItem,
    AnalysisRequest,
    AnalysisResponse,
    AnalysisResults,
    AnalysisStatus,
    BiasProbabilities,
    BiasSlant,
    BoundingBox,
    ConfidenceLevel,
    CredibilityPrediction,
    CrossModalConsistency,
    DeepfakePrediction,
    ELAArtifact,
    ErrorCode,
    ErrorDetail,
    ErrorResponse,
    EvidenceSpan,
    EXIFForensics,
    FusionResult,
    GeocoderProvider,
    GeolocationResult,
    InputType,
    LocationEntityType,
    LocationProvenance,
    ManipulationPrediction,
    MediaBiasPrediction,
    MediaInputMetadata,
    ModalityContribution,
    ModalityName,
    ModelMetadata,
    ModelRuntime,
    ModuleStageStatus,
    ModuleStatus,
    NLPResult,
    OCRResult,
    OCRTextRegion,
    PipelineStage,
    ProcessingStatus,
    ResolvedLocation,
    RiskTier,
    ValidationIssue,
    VisionResult,
)


def _sample_model_meta() -> ModelMetadata:
    return ModelMetadata(
        model_id="deberta-v3-small-credibility",
        model_version="1.0.0",
        runtime=ModelRuntime.ONNX,
        weights_sha256="a" * 64,
        calibrated=True,
        is_baseline=False,
        latency_ms=42,
    )


def _sample_error() -> ErrorDetail:
    return ErrorDetail(
        code=ErrorCode.INFERENCE_FAILURE,
        message="Simulated isolated module runtime error.",
        retryable=True,
    )


def test_backend_schemas_reexport_shared_contract_classes() -> None:
    """Backend app.schemas must expose the exact same classes as shared.contracts."""
    contract_names = [
        "AnalysisRequest",
        "AnalysisResponse",
        "NLPResult",
        "VisionResult",
        "OCRResult",
        "GeolocationResult",
        "FusionResult",
        "AnalysisHistory",
        "ProcessingStatus",
        "ErrorResponse",
        "ModelMetadata",
    ]
    for name in contract_names:
        shared_cls = getattr(shared_contracts, name)
        backend_cls = getattr(backend_schemas, name)
        assert backend_cls is shared_cls
        json_schema = shared_cls.model_json_schema()
        assert "properties" in json_schema


@pytest.mark.parametrize("status", list(ModuleStatus))
def test_all_seven_module_statuses_supported_across_modules(status: ModuleStatus) -> None:
    """Every core module contract must support all 7 ModuleStatus lifecycle states."""
    is_predictive = status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}
    conf = 0.85 if status == ModuleStatus.SUCCESS else (0.35 if is_predictive else None)
    err = _sample_error() if status == ModuleStatus.FAILURE else None

    nlp = NLPResult(
        status=status,
        confidence=conf,
        error=err,
        alphabetic_token_count=20 if is_predictive else 5,
        credibility=(
            CredibilityPrediction(risk_score=0.4, risk_tier=RiskTier.MODERATE, confidence=conf)
            if is_predictive and conf is not None
            else None
        ),
        bias=(
            MediaBiasPrediction(
                slant=BiasSlant.CENTER,
                probabilities=BiasProbabilities(left=0.2, center=0.6, right=0.2),
                loaded_language_score=0.3,
                confidence=conf,
            )
            if is_predictive and conf is not None
            else None
        ),
        sensationalism_score=0.25 if is_predictive else None,
        evidence_spans=(
            [
                EvidenceSpan(
                    text="Sample factual sentence.",
                    start_char=0,
                    end_char=24,
                    impact_score=0.3,
                    signal_type="misinformation_risk",
                )
            ]
            if is_predictive
            else []
        ),
    )

    vision = VisionResult(
        status=status,
        confidence=conf,
        error=err,
        sampled_frame_count=1,
        visual_risk_score=0.22 if is_predictive else None,
        ela=ELAArtifact(status=status, anomaly_score=0.18 if is_predictive else None),
        exif=EXIFForensics(status=status, exif_present=False),
        manipulation=ManipulationPrediction(
            status=status,
            manipulation_score=0.22 if is_predictive else None,
            risk_tier=RiskTier.LOW if is_predictive else None,
            confidence=conf,
            is_synthetic_suspected=False if is_predictive else None,
        ),
        deepfake=DeepfakePrediction(
            status=status,
            faces_detected=1 if is_predictive else 0,
            frames_evaluated=1,
            deepfake_score=0.15 if is_predictive else None,
            risk_tier=RiskTier.LOW if is_predictive else None,
            confidence=conf,
            aggregation_method="single_image" if is_predictive else None,
        ),
    )

    ocr = OCRResult(
        status=status,
        confidence=conf,
        error=err,
        raw_text="Sample banner" if is_predictive else "",
        cleaned_text="Sample banner" if is_predictive else "",
        alphabetic_token_count=2 if is_predictive else 0,
        regions=(
            [
                OCRTextRegion(
                    text="Sample banner",
                    confidence=0.9,
                    bbox=BoundingBox(x_min=0.0, y_min=0.0, x_max=100.0, y_max=30.0),
                )
            ]
            if is_predictive
            else []
        ),
    )

    geo = GeolocationResult(
        status=status,
        confidence=conf,
        error=err,
        locations=(
            [
                ResolvedLocation(
                    surface_form="Geneva",
                    resolved_name="Geneva, Switzerland",
                    entity_type=LocationEntityType.GPE,
                    provenance=LocationProvenance.USER_TEXT,
                    latitude=46.2044,
                    longitude=6.1432,
                    country_code="CH",
                    provider=GeocoderProvider.GEONAMESCACHE,
                    confidence=conf,
                )
            ]
            if is_predictive and conf is not None
            else []
        ),
    )

    fusion = FusionResult(
        status=status,
        confidence=conf,
        error=err,
        overall_risk_score=0.4 if is_predictive else None,
        risk_tier=RiskTier.MODERATE if is_predictive else RiskTier.INCONCLUSIVE,
        summary="Module lifecycle verification summary.",
        disclaimer=DEFAULT_AI_DISCLAIMER,
        contributions=(
            [
                ModalityContribution(
                    modality=ModalityName.NLP,
                    module_status=status,
                    included_in_score=True,
                    raw_risk_score=0.4,
                    base_weight=0.5,
                    normalized_weight=1.0,
                )
            ]
            if is_predictive
            else [
                ModalityContribution(
                    modality=ModalityName.NLP,
                    module_status=status,
                    included_in_score=False,
                    raw_risk_score=None,
                    base_weight=0.5,
                    normalized_weight=0.0,
                )
            ]
        ),
    )

    assert nlp.schema_version == SCHEMA_VERSION
    assert vision.status == status
    assert ocr.status == status
    assert geo.status == status
    assert fusion.status == status


@pytest.mark.parametrize(
    "bad_status",
    sorted(NON_PREDICTIVE_MODULE_STATUSES, key=lambda s: s.value),
)
def test_non_predictive_statuses_cannot_emit_scores_or_penalize_fusion(
    bad_status: ModuleStatus,
) -> None:
    """Unavailable, missing, insufficient, processing, or failed states cannot emit predictions."""
    with pytest.raises(ValidationError):
        ModalityContribution(
            modality=ModalityName.VISION,
            module_status=bad_status,
            included_in_score=True,
            raw_risk_score=0.0,
            base_weight=0.35,
            normalized_weight=0.35,
        )

    with pytest.raises(ValidationError):
        ModalityContribution(
            modality=ModalityName.VISION,
            module_status=bad_status,
            included_in_score=False,
            raw_risk_score=0.5,
            base_weight=0.35,
            normalized_weight=0.0,
        )

    with pytest.raises(ValidationError):
        NLPResult(
            status=bad_status,
            confidence=0.7 if bad_status != ModuleStatus.FAILURE else 0.7,
            error=_sample_error() if bad_status == ModuleStatus.FAILURE else None,
            alphabetic_token_count=20,
        )


def test_fusion_rejects_penalized_overall_score_when_vision_unavailable() -> None:
    """Fusion score must reflect only active modalities and reject unavailable-module penalties."""
    with pytest.raises(ValidationError):
        FusionResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.82,
            overall_risk_score=0.36,  # Attempted penalty instead of 0.80 active NLP score
            risk_tier=RiskTier.MODERATE,
            summary="Penalized score should fail contract validation.",
            contributions=[
                ModalityContribution(
                    modality=ModalityName.NLP,
                    module_status=ModuleStatus.SUCCESS,
                    included_in_score=True,
                    raw_risk_score=0.80,
                    base_weight=0.45,
                    normalized_weight=1.0,
                ),
                ModalityContribution(
                    modality=ModalityName.VISION,
                    module_status=ModuleStatus.UNAVAILABLE_MODEL,
                    included_in_score=False,
                    raw_risk_score=None,
                    base_weight=0.55,
                    normalized_weight=0.0,
                ),
            ],
        )


def test_confidence_bounds_and_level_mapping() -> None:
    """Confidence must stay in [0.0, 1.0] and match discrete level and status."""
    ok = NLPResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.81,
        model_meta=_sample_model_meta(),
        alphabetic_token_count=18,
        credibility=CredibilityPrediction(risk_score=0.2, risk_tier=RiskTier.LOW, confidence=0.81),
    )
    assert ok.confidence_level == ConfidenceLevel.HIGH

    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.35,  # Below 0.50 threshold for 'success'
            alphabetic_token_count=18,
            credibility=CredibilityPrediction(
                risk_score=0.2, risk_tier=RiskTier.LOW, confidence=0.35
            ),
        )

    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.LOW_CONFIDENCE,
            confidence=0.75,  # >= 0.50 invalid for 'low_confidence'
            alphabetic_token_count=18,
            credibility=CredibilityPrediction(
                risk_score=0.2, risk_tier=RiskTier.LOW, confidence=0.75
            ),
        )

    with pytest.raises(ValidationError):
        NLPResult(
            status=ModuleStatus.SUCCESS,
            confidence=1.2,
            alphabetic_token_count=18,
            credibility=CredibilityPrediction(
                risk_score=0.2,
                risk_tier=RiskTier.LOW,
                confidence=0.9,
            ),
        )


def test_analysis_request_and_strict_extra_forbid() -> None:
    """AnalysisRequest enforces modality bounds and rejects unknown fields."""
    valid_text = AnalysisRequest(
        input_type=InputType.TEXT,
        text="A" * 60,
    )
    assert valid_text.schema_version == SCHEMA_VERSION

    with pytest.raises(ValidationError):
        AnalysisRequest(input_type=InputType.TEXT, text="Too short")

    with pytest.raises(ValidationError):
        AnalysisRequest(input_type=InputType.TEXT, text="A" * (MAX_TEXT_CHARS + 1))

    with pytest.raises(ValidationError):
        AnalysisRequest(
            input_type=InputType.IMAGE,
            media=MediaInputMetadata(
                filename="large.jpg",
                mime_type="image/jpeg",
                size_bytes=MAX_IMAGE_SIZE_BYTES + 1,
            ),
        )

    clip = MediaInputMetadata(
        filename="clip.mp4",
        mime_type="video/mp4",
        size_bytes=MAX_VIDEO_SIZE_BYTES,
        duration_seconds=MAX_VIDEO_DURATION_SECONDS,
    )
    assert AnalysisRequest(input_type=InputType.VIDEO, media=clip).media == clip

    with pytest.raises(ValidationError):
        oversized = clip.model_dump()
        oversized["duration_seconds"] = MAX_VIDEO_DURATION_SECONDS + 1
        AnalysisRequest(input_type=InputType.VIDEO, media=MediaInputMetadata(**oversized))

    with pytest.raises(ValidationError):
        AnalysisRequest.model_validate(
            {"input_type": "text", "text": "A" * 60, "unexpected_field": True}
        )


def test_common_analysis_response_status_history_and_error_contracts() -> None:
    """Verify AnalysisResponse, ProcessingStatus, AnalysisHistory, and ErrorResponse invariants."""
    now = datetime(2026, 11, 27, 10, 0, 0, tzinfo=UTC)
    analysis_id = uuid4()

    nlp = NLPResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.88,
        alphabetic_token_count=20,
        credibility=CredibilityPrediction(risk_score=0.25, risk_tier=RiskTier.LOW, confidence=0.88),
    )
    fusion = FusionResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.88,
        overall_risk_score=0.25,
        risk_tier=RiskTier.LOW,
        summary="Low linguistic risk.",
        cross_modal=CrossModalConsistency(status=ModuleStatus.MISSING_RESULTS),
        contributions=[
            ModalityContribution(
                modality=ModalityName.NLP,
                module_status=ModuleStatus.SUCCESS,
                included_in_score=True,
                raw_risk_score=0.25,
                base_weight=0.45,
                normalized_weight=1.0,
            )
        ],
    )

    resp = AnalysisResponse(
        analysis_id=analysis_id,
        input_type=InputType.TEXT,
        status=AnalysisStatus.COMPLETED,
        results=AnalysisResults(nlp=nlp, vision=None, ocr=None, geolocation=None),
        final_result=fusion,
        created_at=now,
        completed_at=now,
    )
    assert resp.results.vision is None

    status_payload = ProcessingStatus(
        analysis_id=analysis_id,
        input_type=InputType.VIDEO,
        status=AnalysisStatus.PROCESSING,
        stage=PipelineStage.PROCESSING_CV_OCR,
        progress_percent=40,
        module_statuses=ModuleStageStatus(ocr=ModuleStatus.PROCESSING),
        created_at=now,
        updated_at=now,
    )
    assert status_payload.progress_percent == 40

    history = AnalysisHistory(
        items=[
            AnalysisHistoryItem(
                analysis_id=analysis_id,
                input_type=InputType.TEXT,
                status=AnalysisStatus.COMPLETED,
                risk_tier=RiskTier.LOW,
                overall_risk_score=0.25,
                confidence=0.88,
                created_at=now,
                completed_at=now,
            )
        ],
        total=1,
        page=1,
        page_size=20,
        total_pages=1,
        has_next=False,
    )
    assert history.total_pages == 1

    with pytest.raises(ValidationError):
        AnalysisHistory(
            items=[],
            total=5,
            page=1,
            page_size=2,
            total_pages=2,  # Should be 3
            has_next=True,
        )

    err_resp = ErrorResponse(
        error=ErrorDetail(code=ErrorCode.VALIDATION_ERROR, message="Invalid payload"),
        issues=[ValidationIssue(field="text", message="Too short", code="TEXT_TOO_SHORT")],
        timestamp=now,
    )
    assert err_resp.schema_version == SCHEMA_VERSION
