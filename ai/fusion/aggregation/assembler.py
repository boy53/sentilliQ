"""Assemble FusionResult and FusionAssessmentBundle obeying all contract invariants."""

from collections.abc import Sequence

from ai.fusion.aggregation.explainer import (
    build_findings_and_summary,
    determine_tier_and_label,
)
from ai.fusion.aggregation.weights import compute_normalized_contributions
from ai.fusion.config import FusionConfig
from ai.fusion.scoring.normalizer import NormalizedModalitySignal
from shared.contracts.analysis import AnalysisResults
from shared.contracts.base import LOW_CONFIDENCE_THRESHOLD, ContractBaseModel
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModalityName, ModelRuntime, ModuleStatus
from shared.contracts.fusion import DEFAULT_AI_DISCLAIMER, CrossModalConsistency, FusionResult
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import VisionResult


class FusionAssessmentBundle(ContractBaseModel):
    """Combined payload preserving unmodified module predictions alongside FusionResult."""

    results: AnalysisResults
    final_result: FusionResult


def _resolve_non_predictive_status(
    *,
    nlp: NLPResult | None,
    vision: VisionResult | None,
    ocr: OCRResult | None,
    cross_modal: CrossModalConsistency | None,
) -> tuple[ModuleStatus, str]:
    present = [m for m in (nlp, vision, ocr, cross_modal) if m is not None]
    statuses = {m.status for m in present}
    if any(s in {ModuleStatus.UNAVAILABLE_MODEL, ModuleStatus.FAILURE} for s in statuses):
        return (
            ModuleStatus.UNAVAILABLE_MODEL,
            "Zero predictive modules were available to compute a fused indicator score.",
        )
    if ModuleStatus.INSUFFICIENT_INPUT in statuses:
        return (
            ModuleStatus.INSUFFICIENT_INPUT,
            "Submitted inputs did not contain enough signal across modalities to score.",
        )
    if ModuleStatus.PROCESSING in statuses:
        return (
            ModuleStatus.PROCESSING,
            "Upstream modules are still processing.",
        )
    return (
        ModuleStatus.MISSING_RESULTS,
        "No modality outputs qualified for a fused indicator score.",
    )


def assemble_fusion_result(
    signals: Sequence[NormalizedModalitySignal],
    *,
    nlp: NLPResult | None,
    vision: VisionResult | None,
    ocr: OCRResult | None,
    geolocation: GeolocationResult | None,
    cross_modal: CrossModalConsistency | None,
    config: FusionConfig,
    processing_ms: int,
) -> FusionResult:
    """Aggregate normalized signals into a validated FusionResult."""
    contributions, overall_risk, overall_conf = compute_normalized_contributions(
        signals,
        confidence_power=config.confidence_weighting_power,
    )

    warnings: list[str] = []
    for sig in signals:
        for w in sig.warnings:
            if w not in warnings:
                warnings.append(w)

    double_counting_prevented = "ocr_double_counting_prevented" in warnings
    active_scores = [
        float(c.raw_risk_score)
        for c in contributions
        if c.included_in_score and c.raw_risk_score is not None
    ]
    exif_conflict = bool(geolocation is not None and geolocation.coordinate_conflict_detected)
    cross_mismatch = bool(cross_modal is not None and cross_modal.mismatch_suspected)

    risk_tier, assessment_label, disagreement = determine_tier_and_label(
        overall_risk,
        overall_conf,
        active_scores=active_scores,
        exif_conflict=exif_conflict,
        cross_modal_mismatch=cross_mismatch,
        config=config,
    )

    if disagreement and "modality_disagreement_detected" not in warnings:
        warnings.append("modality_disagreement_detected")

    findings, summary = build_findings_and_summary(
        overall_risk=overall_risk,
        overall_conf=overall_conf,
        risk_tier=risk_tier,
        assessment_label=assessment_label,
        contributions=contributions,
        nlp=nlp,
        vision=vision,
        ocr=ocr,
        geolocation=geolocation,
        cross_modal=cross_modal,
        disagreement=disagreement,
        double_counting_prevented=double_counting_prevented,
    )

    evaluated_modalities: list[ModalityName] = []
    unavailable_modalities: list[ModalityName] = []
    for item in contributions:
        if item.module_status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
            evaluated_modalities.append(item.modality)
        else:
            unavailable_modalities.append(item.modality)

    if geolocation is not None:
        if geolocation.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
            if ModalityName.GEOLOCATION not in evaluated_modalities:
                evaluated_modalities.append(ModalityName.GEOLOCATION)
        elif ModalityName.GEOLOCATION not in unavailable_modalities:
            unavailable_modalities.append(ModalityName.GEOLOCATION)

    sub_models: list[ModelMetadata] = []
    for mod in (nlp, vision, ocr, geolocation, cross_modal):
        if mod is not None and getattr(mod, "model_meta", None) is not None:
            sub_models.append(mod.model_meta)  # type: ignore[arg-type]

    is_calibrated = (
        abs(config.nlp_temperature - 1.0) > 1e-6
        or abs(config.vision_temperature - 1.0) > 1e-6
        or abs(config.ocr_temperature - 1.0) > 1e-6
        or config.confidence_shrinkage_gamma > 0.0
    )
    fusion_meta = ModelMetadata(
        model_id="configurable-weighted-fusion",
        model_version="1.0.0",
        runtime=ModelRuntime.DETERMINISTIC,
        calibrated=is_calibrated,
        is_baseline=False,
        latency_ms=processing_ms,
    )

    if overall_risk is None or overall_conf is None:
        non_pred_status, non_pred_reason = _resolve_non_predictive_status(
            nlp=nlp,
            vision=vision,
            ocr=ocr,
            cross_modal=cross_modal,
        )
        return FusionResult(
            status=non_pred_status,
            status_reason=non_pred_reason,
            confidence=None,
            model_meta=fusion_meta,
            sub_models=sub_models,
            warnings=warnings,
            processing_ms=processing_ms,
            overall_risk_score=None,
            risk_tier=risk_tier,
            assessment_label="insufficient_evidence",
            summary=summary,
            disclaimer=DEFAULT_AI_DISCLAIMER,
            cross_modal=cross_modal,
            contributions=contributions,
            evaluated_modalities=evaluated_modalities,
            unavailable_modalities=unavailable_modalities,
            key_findings=findings,
        )

    final_status = (
        ModuleStatus.SUCCESS
        if overall_conf >= LOW_CONFIDENCE_THRESHOLD
        else ModuleStatus.LOW_CONFIDENCE
    )
    status_reason = (
        "Combined fusion confidence fell below 0.50; manual verification advised."
        if final_status == ModuleStatus.LOW_CONFIDENCE
        else None
    )
    return FusionResult(
        status=final_status,
        status_reason=status_reason,
        confidence=overall_conf,
        model_meta=fusion_meta,
        sub_models=sub_models,
        warnings=warnings,
        processing_ms=processing_ms,
        overall_risk_score=overall_risk,
        risk_tier=risk_tier,
        assessment_label=assessment_label,
        summary=summary,
        disclaimer=DEFAULT_AI_DISCLAIMER,
        cross_modal=cross_modal,
        contributions=contributions,
        evaluated_modalities=evaluated_modalities,
        unavailable_modalities=unavailable_modalities,
        key_findings=findings,
    )
