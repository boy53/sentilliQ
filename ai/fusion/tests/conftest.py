"""Shared Pydantic fixture builders across predictive and non-predictive module states."""

from shared.contracts.common import ModelMetadata
from shared.contracts.enums import (
    BiasSlant,
    ErrorCode,
    LocationEntityType,
    LocationProvenance,
    ModelRuntime,
    ModuleStatus,
    RiskTier,
)
from shared.contracts.errors import ErrorDetail
from shared.contracts.fusion import CrossModalConsistency
from shared.contracts.geolocation import GeolocationResult, ResolvedLocation
from shared.contracts.nlp import (
    BiasProbabilities,
    CredibilityPrediction,
    MediaBiasPrediction,
    NLPResult,
)
from shared.contracts.ocr import BoundingBox, OCRResult, OCRTextRegion
from shared.contracts.vision import (
    DeepfakePrediction,
    ELAArtifact,
    EXIFForensics,
    ManipulationPrediction,
    VisionResult,
)


def make_nlp_result(
    *,
    status: ModuleStatus = ModuleStatus.SUCCESS,
    risk_score: float = 0.25,
    confidence: float = 0.85,
    bias_slant: BiasSlant | None = None,
) -> NLPResult:
    """Construct a valid NLPResult for predictive or non-predictive test cases."""
    if status == ModuleStatus.FAILURE:
        return NLPResult(
            status=status,
            status_reason="NLP inference failed.",
            error=ErrorDetail(code=ErrorCode.INFERENCE_FAILURE, message="crash", retryable=True),
            alphabetic_token_count=0,
            verdict=None,
        )
    if status != ModuleStatus.SUCCESS and status != ModuleStatus.LOW_CONFIDENCE:
        verdict = "insufficient_information" if status == ModuleStatus.INSUFFICIENT_INPUT else None
        return NLPResult(
            status=status,
            status_reason=f"NLP state {status.value}",
            alphabetic_token_count=4 if status == ModuleStatus.INSUFFICIENT_INPUT else 0,
            verdict=verdict,
        )

    tier = (
        RiskTier.HIGH
        if risk_score >= 0.70
        else (RiskTier.MODERATE if risk_score >= 0.40 else RiskTier.LOW)
    )
    bias = None
    if bias_slant is not None:
        probs = (
            BiasProbabilities(left=0.75, center=0.15, right=0.10)
            if bias_slant == BiasSlant.LEFT
            else (
                BiasProbabilities(left=0.10, center=0.15, right=0.75)
                if bias_slant == BiasSlant.RIGHT
                else BiasProbabilities(left=0.15, center=0.70, right=0.15)
            )
        )
        bias = MediaBiasPrediction(
            slant=bias_slant,
            probabilities=probs,
            loaded_language_score=0.35,
            confidence=0.78,
        )

    return NLPResult(
        status=status,
        confidence=confidence,
        model_meta=ModelMetadata(
            model_id="deberta-v3-small-credibility",
            model_version="1.0.0",
            runtime=ModelRuntime.PYTORCH,
            calibrated=True,
            latency_ms=45,
        ),
        alphabetic_token_count=32,
        verdict="uncertain" if status == ModuleStatus.LOW_CONFIDENCE else "potentially_reliable",
        credibility=CredibilityPrediction(
            risk_score=risk_score,
            risk_tier=tier,
            confidence=confidence,
        ),
        bias=bias,
    )


def make_vision_result(
    *,
    status: ModuleStatus = ModuleStatus.SUCCESS,
    visual_risk_score: float = 0.22,
    confidence: float = 0.82,
    no_faces: bool = True,
) -> VisionResult:
    """Construct a valid VisionResult across predictive and non-predictive states."""
    if status == ModuleStatus.FAILURE:
        return VisionResult(
            status=status,
            status_reason="Vision inference crashed.",
            error=ErrorDetail(code=ErrorCode.INFERENCE_FAILURE, message="oom", retryable=True),
            sampled_frame_count=0,
        )
    if status not in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
        return VisionResult(
            status=status,
            status_reason=f"Vision state {status.value}",
            sampled_frame_count=1,
        )

    tier = (
        RiskTier.HIGH
        if visual_risk_score >= 0.70
        else (RiskTier.MODERATE if visual_risk_score >= 0.40 else RiskTier.LOW)
    )
    deepfake = (
        DeepfakePrediction(
            status=ModuleStatus.MISSING_RESULTS,
            faces_detected=0,
            frames_evaluated=1,
        )
        if no_faces
        else DeepfakePrediction(
            status=status,
            faces_detected=1,
            frames_evaluated=1,
            deepfake_score=visual_risk_score,
            risk_tier=tier,
            confidence=confidence,
            aggregation_method="single_image",
        )
    )
    return VisionResult(
        status=status,
        confidence=confidence,
        model_meta=ModelMetadata(
            model_id="convnext-tamper",
            model_version="1.0.0",
            runtime=ModelRuntime.PYTORCH,
            calibrated=True,
            latency_ms=65,
        ),
        sampled_frame_count=1,
        visual_risk_score=visual_risk_score,
        ela=ELAArtifact(status=ModuleStatus.SUCCESS, anomaly_score=0.20),
        exif=EXIFForensics(status=ModuleStatus.SUCCESS, exif_present=False),
        manipulation=ManipulationPrediction(
            status=status,
            manipulation_score=visual_risk_score,
            risk_tier=tier,
            confidence=confidence,
            is_synthetic_suspected=(visual_risk_score >= 0.50),
        ),
        deepfake=deepfake,
    )


def make_ocr_result(
    *,
    status: ModuleStatus = ModuleStatus.SUCCESS,
    cleaned_text: str = "BREAKING: Emergency transit shutdown reported tonight!",
    confidence: float = 0.90,
) -> OCRResult:
    """Construct a valid OCRResult across predictive and non-predictive states."""
    if status == ModuleStatus.FAILURE:
        return OCRResult(
            status=status,
            error=ErrorDetail(code=ErrorCode.INFERENCE_FAILURE, message="ocr fail", retryable=True),
            frames_sampled=0,
        )
    if status in {ModuleStatus.PROCESSING, ModuleStatus.UNAVAILABLE_MODEL}:
        return OCRResult(status=status, frames_sampled=1)
    if status in {ModuleStatus.MISSING_RESULTS, ModuleStatus.INSUFFICIENT_INPUT}:
        return OCRResult(status=status, raw_text="", cleaned_text="", alphabetic_token_count=0)

    tokens = len(cleaned_text.split())
    return OCRResult(
        status=status,
        confidence=confidence,
        model_meta=ModelMetadata(
            model_id="easyocr-en",
            model_version="1.7.2",
            runtime=ModelRuntime.EASYOCR,
            is_baseline=True,
            latency_ms=40,
        ),
        raw_text=cleaned_text,
        cleaned_text=cleaned_text,
        alphabetic_token_count=tokens,
        regions=[
            OCRTextRegion(
                text=cleaned_text[:100],
                confidence=confidence,
                bbox=BoundingBox(x_min=10.0, y_min=10.0, x_max=280.0, y_max=60.0),
            )
        ],
    )


def make_cross_modal(
    *,
    status: ModuleStatus = ModuleStatus.SUCCESS,
    similarity_score: float = 0.20,
    confidence: float = 0.85,
) -> CrossModalConsistency:
    """Construct a valid CrossModalConsistency record."""
    if status not in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
        return CrossModalConsistency(status=status, summary=f"Cross-modal {status.value}")
    return CrossModalConsistency(
        status=status,
        similarity_score=similarity_score,
        confidence=confidence,
        mismatch_suspected=(similarity_score < 0.35),
        summary="Cross-modal CLIP similarity score.",
        model_meta=ModelMetadata(
            model_id="clip-vit-base-patch32",
            model_version="1.0.0",
            runtime=ModelRuntime.ONNX,
            latency_ms=30,
        ),
    )


def make_geo_result(*, conflict: bool = False) -> GeolocationResult:
    """Construct a valid GeolocationResult with optional EXIF GPS conflict."""
    from shared.contracts.enums import GeocoderProvider

    return GeolocationResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.90,
        locations=[
            ResolvedLocation(
                surface_form="Geneva",
                resolved_name="Geneva, Switzerland",
                entity_type=LocationEntityType.GPE,
                provenance=LocationProvenance.OCR_TEXT,
                latitude=46.2044,
                longitude=6.1432,
                country_code="CH",
                provider=GeocoderProvider.NOMINATIM,
                confidence=0.90,
            )
        ],
        exif_gps_present=conflict,
        coordinate_conflict_detected=conflict,
        conflict_summary=(
            "EXIF GPS diverges 9800 km from OCR text location Geneva." if conflict else None
        ),
    )
