"""Risk-tier, assessment-label, key-findings, and summary explanation builders."""

from collections.abc import Sequence

from ai.fusion.config import FusionConfig
from shared.contracts.base import LOW_CONFIDENCE_THRESHOLD
from shared.contracts.enums import ModuleStatus, RiskTier
from shared.contracts.fusion import (
    CrossModalConsistency,
    FusionAssessmentLabel,
    ModalityContribution,
)
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import VisionResult


def determine_tier_and_label(
    overall_risk: float | None,
    overall_conf: float | None,
    *,
    active_scores: Sequence[float],
    exif_conflict: bool,
    cross_modal_mismatch: bool,
    config: FusionConfig,
) -> tuple[RiskTier, FusionAssessmentLabel, bool]:
    """Map calibrated score/confidence and modality conflicts to RiskTier and label."""
    if overall_risk is None or overall_conf is None:
        return RiskTier.INCONCLUSIVE, "insufficient_evidence", False

    if overall_risk >= config.high_risk_threshold:
        tier = RiskTier.HIGH
    elif overall_risk >= config.moderate_risk_threshold:
        tier = RiskTier.MODERATE
    else:
        tier = RiskTier.LOW

    disagreement = (
        len(active_scores) >= 2
        and (max(active_scores) - min(active_scores)) >= config.modality_disagreement_threshold
    )

    if (
        overall_conf < LOW_CONFIDENCE_THRESHOLD
        or overall_conf < config.decision_confidence_threshold
    ):
        return tier, "needs_verification", disagreement

    if tier == RiskTier.HIGH:
        return tier, "suspicious_indicators", disagreement

    if tier == RiskTier.MODERATE or disagreement or exif_conflict or cross_modal_mismatch:
        return tier, "needs_verification", disagreement

    return tier, "higher_credibility_indicators", disagreement


def build_findings_and_summary(
    *,
    overall_risk: float | None,
    overall_conf: float | None,
    risk_tier: RiskTier,
    assessment_label: FusionAssessmentLabel,
    contributions: Sequence[ModalityContribution],
    nlp: NLPResult | None,
    vision: VisionResult | None,
    ocr: OCRResult | None,
    geolocation: GeolocationResult | None,
    cross_modal: CrossModalConsistency | None,
    disagreement: bool,
    double_counting_prevented: bool,
) -> tuple[list[str], str]:
    """Produce concise explainable findings and an honest probabilistic summary."""
    findings: list[str] = []
    active = [c for c in contributions if c.included_in_score]
    inactive = [c for c in contributions if not c.included_in_score]

    for item in active:
        findings.append(
            f"{item.modality.value.upper()} contributed {item.normalized_weight:.0%} weight "
            f"(calibrated risk {item.raw_risk_score:.2f})."
        )

    if double_counting_prevented:
        findings.append(
            "OCR text already analyzed by NLP was excluded from separate weighting "
            "to prevent double-counting."
        )

    if disagreement and len(active) >= 2:
        findings.append(
            "Substantial disagreement detected across active modalities; manual verification "
            "is recommended."
        )

    if nlp is not None and nlp.bias is not None:
        findings.append(
            f"Media framing context: {nlp.bias.slant.value} slant "
            "(treated as ideological context, not veracity risk)."
        )

    if vision is not None and vision.deepfake is not None:
        if vision.deepfake.status == ModuleStatus.MISSING_RESULTS:
            findings.append("No human faces detected; deepfake sub-check not applicable.")

    if ocr is not None and ocr.status == ModuleStatus.INSUFFICIENT_INPUT:
        findings.append("OCR text fell below extraction floor; excluded cleanly without penalty.")

    if cross_modal is not None and cross_modal.mismatch_suspected:
        findings.append("Cross-modal alignment flagged a potential image-text mismatch.")

    if geolocation is not None and geolocation.coordinate_conflict_detected:
        findings.append(
            geolocation.conflict_summary
            or "EXIF GPS coordinates diverge significantly from extracted text locations."
        )

    failed_mods = [
        item.modality.value
        for item in inactive
        if item.module_status in {ModuleStatus.FAILURE, ModuleStatus.UNAVAILABLE_MODEL}
    ]
    if failed_mods:
        findings.append(
            f"Unavailable/failed modules ({', '.join(failed_mods)}) were excluded without "
            "penalizing the final score."
        )

    bounded_findings = findings[:10]

    if overall_risk is None or overall_conf is None:
        summary = (
            "Insufficient evidence: zero predictive AI modules produced usable scores "
            "(assessment: insufficient_evidence). Unavailable or failed modules were not "
            "treated as indicators of fake content."
        )
        return bounded_findings, summary

    active_names = ", ".join(item.modality.value for item in active)
    summary = (
        f"Combined probabilistic indicator score {overall_risk:.2f} ({risk_tier.value} risk, "
        f"label: {assessment_label}, confidence {overall_conf:.2f}) computed across "
        f"[{active_names}]. Outputs are decision-support indicators, not factual verification."
    )
    return bounded_findings, summary[:2000]
