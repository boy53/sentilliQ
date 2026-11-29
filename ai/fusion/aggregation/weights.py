"""Confidence-aware active weight renormalization preventing unavailable-module penalties."""

from collections.abc import Sequence

from ai.fusion.scoring.normalizer import NormalizedModalitySignal
from shared.contracts.fusion import ModalityContribution


def compute_normalized_contributions(
    signals: Sequence[NormalizedModalitySignal],
    *,
    confidence_power: float = 0.0,
) -> tuple[list[ModalityContribution], float | None, float | None]:
    """Renormalize weights across active modalities and compute overall risk & confidence."""
    active_indices: list[int] = []
    raw_weights: dict[int, float] = {}

    for idx, sig in enumerate(signals):
        if (
            sig.available_for_scoring
            and sig.calibrated_risk_score is not None
            and sig.confidence is not None
            and sig.base_weight > 0.0
        ):
            conf_factor = (
                1.0
                if confidence_power <= 0.0
                else (max(0.05, float(sig.confidence)) ** confidence_power)
            )
            eff_weight = float(sig.base_weight) * conf_factor
            if eff_weight > 0.0:
                active_indices.append(idx)
                raw_weights[idx] = eff_weight

    if not active_indices:
        contributions = [
            ModalityContribution(
                modality=sig.modality,
                module_status=sig.module_status,
                included_in_score=False,
                raw_risk_score=None,
                base_weight=round(float(sig.base_weight), 4),
                normalized_weight=0.0,
                rationale=sig.rationale[:300],
            )
            for sig in signals
        ]
        return contributions, None, None

    total_raw = sum(raw_weights.values())
    norm_weights: dict[int, float] = {
        idx: round(raw_weights[idx] / total_raw, 4) for idx in active_indices
    }
    largest_idx = max(active_indices, key=lambda idx: norm_weights[idx])
    residual = round(1.0 - sum(norm_weights.values()), 4)
    norm_weights[largest_idx] = round(max(0.0001, norm_weights[largest_idx] + residual), 4)

    contributions: list[ModalityContribution] = []
    overall_risk = 0.0
    overall_conf = 0.0

    for idx, sig in enumerate(signals):
        if idx in norm_weights:
            nw = norm_weights[idx]
            risk_val = float(sig.calibrated_risk_score)  # type: ignore[arg-type]
            conf_val = float(sig.confidence)  # type: ignore[arg-type]
            overall_risk += risk_val * nw
            overall_conf += conf_val * nw
            contributions.append(
                ModalityContribution(
                    modality=sig.modality,
                    module_status=sig.module_status,
                    included_in_score=True,
                    raw_risk_score=round(risk_val, 4),
                    base_weight=round(float(sig.base_weight), 4),
                    normalized_weight=nw,
                    rationale=sig.rationale[:300],
                )
            )
        else:
            contributions.append(
                ModalityContribution(
                    modality=sig.modality,
                    module_status=sig.module_status,
                    included_in_score=False,
                    raw_risk_score=None,
                    base_weight=round(float(sig.base_weight), 4),
                    normalized_weight=0.0,
                    rationale=sig.rationale[:300],
                )
            )

    bounded_risk = round(max(0.0, min(1.0, overall_risk)), 4)
    bounded_conf = round(max(0.0, min(1.0, overall_conf)), 4)
    return contributions, bounded_risk, bounded_conf
