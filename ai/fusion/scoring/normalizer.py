"""Normalize and calibrate independent NLP, Vision, and OCR-related outputs."""

from dataclasses import dataclass

from ai.fusion.calibration.calibrators import calibrate_modality_score
from ai.fusion.config import FusionConfig
from ai.fusion.scoring.ocr_signals import (
    compute_standalone_ocr_overlay_signal,
    is_ocr_text_already_in_nlp,
)
from shared.contracts.enums import NON_PREDICTIVE_MODULE_STATUSES, ModalityName, ModuleStatus
from shared.contracts.fusion import CrossModalConsistency
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import VisionResult


@dataclass(frozen=True, slots=True)
class NormalizedModalitySignal:
    """Aligned risk/confidence record produced from one analytical module."""

    modality: ModalityName
    module_status: ModuleStatus
    available_for_scoring: bool
    calibrated_risk_score: float | None
    confidence: float | None
    base_weight: float
    rationale: str
    warnings: tuple[str, ...] = ()


def _normalize_nlp_signal(
    nlp: NLPResult | None,
    *,
    config: FusionConfig,
) -> NormalizedModalitySignal:
    if nlp is None:
        return NormalizedModalitySignal(
            modality=ModalityName.NLP,
            module_status=ModuleStatus.MISSING_RESULTS,
            available_for_scoring=False,
            calibrated_risk_score=None,
            confidence=None,
            base_weight=config.nlp_weight,
            rationale="NLP result not provided; excluded without penalty.",
        )

    if nlp.status in NON_PREDICTIVE_MODULE_STATUSES:
        warn = ("module_failed:nlp",) if nlp.status == ModuleStatus.FAILURE else ()
        return NormalizedModalitySignal(
            modality=ModalityName.NLP,
            module_status=nlp.status,
            available_for_scoring=False,
            calibrated_risk_score=None,
            confidence=None,
            base_weight=config.nlp_weight,
            rationale=(f"NLP status is '{nlp.status.value}'; excluded cleanly without penalty."),
            warnings=warn,
        )

    if nlp.credibility is None or nlp.confidence is None:
        return NormalizedModalitySignal(
            modality=ModalityName.NLP,
            module_status=ModuleStatus.MISSING_RESULTS,
            available_for_scoring=False,
            calibrated_risk_score=None,
            confidence=None,
            base_weight=config.nlp_weight,
            rationale="NLP credibility score missing; excluded without penalty.",
        )

    # Note: nlp.bias (left/center/right slant) is framing context only and never
    # modifies the linguistic misinformation risk score.
    calibrated = calibrate_modality_score(
        nlp.credibility.risk_score,
        confidence=nlp.confidence,
        temperature=config.nlp_temperature,
        shrinkage_gamma=config.confidence_shrinkage_gamma,
    )
    return NormalizedModalitySignal(
        modality=ModalityName.NLP,
        module_status=nlp.status,
        available_for_scoring=True,
        calibrated_risk_score=calibrated,
        confidence=round(float(nlp.confidence), 4),
        base_weight=config.nlp_weight,
        rationale=(
            "Calibrated NLP linguistic credibility risk indicator "
            "(media bias framing kept separate)."
        ),
    )


def _normalize_vision_signal(
    vision: VisionResult | None,
    *,
    config: FusionConfig,
) -> NormalizedModalitySignal:
    if vision is None:
        return NormalizedModalitySignal(
            modality=ModalityName.VISION,
            module_status=ModuleStatus.MISSING_RESULTS,
            available_for_scoring=False,
            calibrated_risk_score=None,
            confidence=None,
            base_weight=config.vision_weight,
            rationale="Vision result not provided; excluded without penalty.",
        )

    if vision.status in NON_PREDICTIVE_MODULE_STATUSES:
        warn = ("module_failed:vision",) if vision.status == ModuleStatus.FAILURE else ()
        return NormalizedModalitySignal(
            modality=ModalityName.VISION,
            module_status=vision.status,
            available_for_scoring=False,
            calibrated_risk_score=None,
            confidence=None,
            base_weight=config.vision_weight,
            rationale=(
                f"Vision status is '{vision.status.value}'; excluded cleanly without penalty."
            ),
            warnings=warn,
        )

    if vision.visual_risk_score is None or vision.confidence is None:
        return NormalizedModalitySignal(
            modality=ModalityName.VISION,
            module_status=ModuleStatus.MISSING_RESULTS,
            available_for_scoring=False,
            calibrated_risk_score=None,
            confidence=None,
            base_weight=config.vision_weight,
            rationale="Vision visual_risk_score missing; excluded without penalty.",
        )

    calibrated = calibrate_modality_score(
        vision.visual_risk_score,
        confidence=vision.confidence,
        temperature=config.vision_temperature,
        shrinkage_gamma=config.confidence_shrinkage_gamma,
    )
    return NormalizedModalitySignal(
        modality=ModalityName.VISION,
        module_status=vision.status,
        available_for_scoring=True,
        calibrated_risk_score=calibrated,
        confidence=round(float(vision.confidence), 4),
        base_weight=config.vision_weight,
        rationale="Calibrated Computer Vision manipulation/deepfake risk indicator.",
    )


def _normalize_ocr_related_signals(
    *,
    nlp: NLPResult | None,
    ocr: OCRResult | None,
    geolocation: GeolocationResult | None,
    cross_modal: CrossModalConsistency | None,
    config: FusionConfig,
    ocr_text_analyzed_by_nlp: bool | None,
) -> list[NormalizedModalitySignal]:
    signals: list[NormalizedModalitySignal] = []

    cross_modal_predictive = (
        cross_modal is not None
        and cross_modal.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}
        and cross_modal.similarity_score is not None
        and cross_modal.confidence is not None
    )

    if cross_modal_predictive:
        assert cross_modal is not None
        assert cross_modal.similarity_score is not None
        assert cross_modal.confidence is not None
        can_score_mismatch = (
            cross_modal.mismatch_suspected is True and cross_modal.status == ModuleStatus.SUCCESS
        )
        calibrated = None
        if can_score_mismatch:
            calibrated = calibrate_modality_score(
                1.0 - cross_modal.similarity_score,
                confidence=cross_modal.confidence,
                temperature=config.ocr_temperature,
                shrinkage_gamma=config.confidence_shrinkage_gamma,
            )
        signals.append(
            NormalizedModalitySignal(
                modality=ModalityName.CROSS_MODAL,
                module_status=cross_modal.status,
                available_for_scoring=can_score_mismatch,
                calibrated_risk_score=calibrated,
                confidence=cross_modal.confidence,
                base_weight=config.ocr_weight,
                rationale=(
                    "1 - cross-modal similarity alignment indicator for image/OCR-text mismatch."
                    if can_score_mismatch
                    else "Cross-modal alignment reported as context without contributing to risk."
                ),
            )
        )
        if ocr is not None:
            signals.append(
                NormalizedModalitySignal(
                    modality=ModalityName.OCR,
                    module_status=ocr.status,
                    available_for_scoring=False,
                    calibrated_risk_score=None,
                    confidence=None,
                    base_weight=0.0,
                    rationale="OCR supplied text for the cross-modal check.",
                )
            )
        return signals

    if ocr is None:
        if cross_modal is not None:
            warn = (
                ("module_failed:cross_modal",) if cross_modal.status == ModuleStatus.FAILURE else ()
            )
            signals.append(
                NormalizedModalitySignal(
                    modality=ModalityName.CROSS_MODAL,
                    module_status=cross_modal.status,
                    available_for_scoring=False,
                    calibrated_risk_score=None,
                    confidence=None,
                    base_weight=config.ocr_weight,
                    rationale=(
                        f"Cross-modal status is '{cross_modal.status.value}'; "
                        "excluded without penalty."
                    ),
                    warnings=warn,
                )
            )
        else:
            signals.append(
                NormalizedModalitySignal(
                    modality=ModalityName.OCR,
                    module_status=ModuleStatus.MISSING_RESULTS,
                    available_for_scoring=False,
                    calibrated_risk_score=None,
                    confidence=None,
                    base_weight=config.ocr_weight,
                    rationale="OCR result not provided; excluded without penalty.",
                )
            )
        return signals

    if ocr.status in NON_PREDICTIVE_MODULE_STATUSES:
        warn = ("module_failed:ocr",) if ocr.status == ModuleStatus.FAILURE else ()
        signals.append(
            NormalizedModalitySignal(
                modality=ModalityName.OCR,
                module_status=ocr.status,
                available_for_scoring=False,
                calibrated_risk_score=None,
                confidence=None,
                base_weight=config.ocr_weight,
                rationale=(
                    f"OCR status is '{ocr.status.value}'; excluded cleanly without penalty."
                ),
                warnings=warn,
            )
        )
        return signals

    already_in_nlp = config.prevent_ocr_double_counting and is_ocr_text_already_in_nlp(
        nlp,
        ocr,
        explicit_flag=ocr_text_analyzed_by_nlp,
    )
    if already_in_nlp:
        signals.append(
            NormalizedModalitySignal(
                modality=ModalityName.OCR,
                module_status=ocr.status,
                available_for_scoring=False,
                calibrated_risk_score=None,
                confidence=None,
                base_weight=config.ocr_weight,
                rationale=(
                    "OCR-derived text already evaluated by NLP; excluded from separate "
                    "weighting to avoid double-counting."
                ),
                warnings=("ocr_double_counting_prevented",),
            )
        )
    elif config.enable_standalone_ocr_heuristics:
        raw_ocr, ocr_conf, note = compute_standalone_ocr_overlay_signal(
            ocr,
            geolocation=geolocation,
            exif_conflict_boost=config.exif_conflict_risk_boost,
        )
        if raw_ocr is not None and ocr_conf is not None:
            calibrated = calibrate_modality_score(
                raw_ocr,
                confidence=ocr_conf,
                temperature=config.ocr_temperature,
                shrinkage_gamma=config.confidence_shrinkage_gamma,
            )
            signals.append(
                NormalizedModalitySignal(
                    modality=ModalityName.OCR,
                    module_status=ocr.status,
                    available_for_scoring=True,
                    calibrated_risk_score=calibrated,
                    confidence=ocr_conf,
                    base_weight=config.ocr_weight,
                    rationale=f"Active OCR-only indicator ({note})",
                )
            )
        else:
            signals.append(
                NormalizedModalitySignal(
                    modality=ModalityName.OCR,
                    module_status=ocr.status,
                    available_for_scoring=False,
                    calibrated_risk_score=None,
                    confidence=None,
                    base_weight=config.ocr_weight,
                    rationale=note,
                )
            )
    else:
        signals.append(
            NormalizedModalitySignal(
                modality=ModalityName.OCR,
                module_status=ocr.status,
                available_for_scoring=False,
                calibrated_risk_score=None,
                confidence=None,
                base_weight=config.ocr_weight,
                rationale="Standalone OCR heuristics disabled; excluded without penalty.",
            )
        )

    if cross_modal is not None:
        warn = ("module_failed:cross_modal",) if cross_modal.status == ModuleStatus.FAILURE else ()
        signals.append(
            NormalizedModalitySignal(
                modality=ModalityName.CROSS_MODAL,
                module_status=cross_modal.status,
                available_for_scoring=False,
                calibrated_risk_score=None,
                confidence=None,
                base_weight=0.0,
                rationale=f"Cross-modal status is '{cross_modal.status.value}'.",
                warnings=warn,
            )
        )

    return signals


def extract_and_normalize_signals(
    *,
    nlp: NLPResult | None,
    vision: VisionResult | None,
    ocr: OCRResult | None,
    geolocation: GeolocationResult | None,
    cross_modal: CrossModalConsistency | None,
    config: FusionConfig,
    ocr_text_analyzed_by_nlp: bool | None = None,
) -> list[NormalizedModalitySignal]:
    """Validate, align polarity, and calibrate available NLP, Vision, and OCR outputs."""
    signals = [
        _normalize_nlp_signal(nlp, config=config),
        _normalize_vision_signal(vision, config=config),
    ]
    signals.extend(
        _normalize_ocr_related_signals(
            nlp=nlp,
            ocr=ocr,
            geolocation=geolocation,
            cross_modal=cross_modal,
            config=config,
            ocr_text_analyzed_by_nlp=ocr_text_analyzed_by_nlp,
        )
    )
    return signals
