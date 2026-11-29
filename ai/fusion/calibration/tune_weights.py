"""Offline temperature calibration and simplex fusion weight tuning utilities."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from ai.fusion.calibration.calibrators import apply_temperature_scaling, clamp_probability


@dataclass(frozen=True, slots=True)
class CalibrationSample:
    """Labeled multimodal validation item permitting missing/unavailable modalities."""

    label: int
    nlp_score: float | None = None
    vision_score: float | None = None
    ocr_score: float | None = None


@dataclass(frozen=True, slots=True)
class TunedFusionParameters:
    """Fitted per-modality temperatures and simplex weights with Brier diagnostics."""

    nlp_weight: float
    vision_weight: float
    ocr_weight: float
    nlp_temperature: float
    vision_temperature: float
    ocr_temperature: float
    brier_before: float
    brier_after: float


def fit_temperature_grid(
    scores: Sequence[float],
    labels: Sequence[int],
    *,
    candidates: Sequence[float] | None = None,
) -> float:
    """Find temperature T in [0.5, 5.0] minimizing binary log-loss on predictions."""
    if len(scores) != len(labels):
        raise ValueError("scores and labels must have equal length.")
    if not scores:
        return 1.0

    grid = (
        list(candidates) if candidates is not None else [round(0.5 + 0.1 * i, 2) for i in range(46)]
    )
    best_t = 1.0
    best_loss = float("inf")
    for temp in grid:
        if temp <= 0.0:
            continue
        loss = 0.0
        for score, label in zip(scores, labels, strict=True):
            cal = clamp_probability(apply_temperature_scaling(score, temp))
            y = 1 if label > 0 else 0
            loss -= y * math.log(cal) + (1 - y) * math.log(1.0 - cal)
        loss /= float(len(scores))
        if loss < best_loss:
            best_loss = loss
            best_t = float(temp)
    return round(best_t, 4)


def _predict_sample(
    sample: CalibrationSample,
    *,
    weights: tuple[float, float, float],
    temps: tuple[float, float, float],
) -> float | None:
    raw_pairs = [
        (sample.nlp_score, weights[0], temps[0]),
        (sample.vision_score, weights[1], temps[1]),
        (sample.ocr_score, weights[2], temps[2]),
    ]
    active = [
        (apply_temperature_scaling(score, temp), w)
        for score, w, temp in raw_pairs
        if score is not None and w > 0.0
    ]
    if not active:
        return None
    w_sum = sum(w for _, w in active)
    if w_sum <= 0.0:
        return None
    return sum(score * (w / w_sum) for score, w in active)


def _mean_brier(
    samples: Sequence[CalibrationSample],
    *,
    weights: tuple[float, float, float],
    temps: tuple[float, float, float],
) -> float:
    errors: list[float] = []
    for sample in samples:
        pred = _predict_sample(sample, weights=weights, temps=temps)
        if pred is None:
            continue
        y = 1.0 if sample.label > 0 else 0.0
        errors.append((pred - y) ** 2)
    if not errors:
        return 0.0
    return round(sum(errors) / float(len(errors)), 6)


def fit_simplex_weights(
    samples: Sequence[CalibrationSample],
    *,
    temps: tuple[float, float, float] = (1.0, 1.0, 1.0),
    step: float = 0.05,
) -> tuple[float, float, float]:
    """Grid-search positive fusion weights (w_nlp + w_vision + w_ocr == 1.0) minimizing Brier."""
    if not samples:
        return (0.50, 0.35, 0.15)
    if not (0.01 <= step <= 0.5):
        raise ValueError("step must be in [0.01, 0.5].")

    steps = int(round(1.0 / step))
    best_weights = (0.50, 0.35, 0.15)
    best_brier = _mean_brier(samples, weights=best_weights, temps=temps)

    for i in range(1, steps):
        for j in range(1, steps - i):
            k = steps - i - j
            if k <= 0:
                continue
            cand_weights = (
                round(i / float(steps), 4),
                round(j / float(steps), 4),
                round(k / float(steps), 4),
            )
            score = _mean_brier(samples, weights=cand_weights, temps=temps)
            if score < best_brier - 1e-9:
                best_brier = score
                best_weights = cand_weights
    return best_weights


def tune_fusion_parameters(
    samples: Sequence[CalibrationSample],
    *,
    step: float = 0.05,
) -> TunedFusionParameters:
    """Fit per-modality temperature scaling and simplex weights from validation samples."""
    nlp_scores = [s.nlp_score for s in samples if s.nlp_score is not None]
    nlp_labels = [s.label for s in samples if s.nlp_score is not None]
    vis_scores = [s.vision_score for s in samples if s.vision_score is not None]
    vis_labels = [s.label for s in samples if s.vision_score is not None]
    ocr_scores = [s.ocr_score for s in samples if s.ocr_score is not None]
    ocr_labels = [s.label for s in samples if s.ocr_score is not None]

    t_nlp = fit_temperature_grid(nlp_scores, nlp_labels)
    t_vis = fit_temperature_grid(vis_scores, vis_labels)
    t_ocr = fit_temperature_grid(ocr_scores, ocr_labels)
    temps = (t_nlp, t_vis, t_ocr)

    baseline_brier = _mean_brier(samples, weights=(0.50, 0.35, 0.15), temps=(1.0, 1.0, 1.0))
    best_weights = fit_simplex_weights(samples, temps=temps, step=step)
    tuned_brier = _mean_brier(samples, weights=best_weights, temps=temps)

    return TunedFusionParameters(
        nlp_weight=best_weights[0],
        vision_weight=best_weights[1],
        ocr_weight=best_weights[2],
        nlp_temperature=t_nlp,
        vision_temperature=t_vis,
        ocr_temperature=t_ocr,
        brier_before=baseline_brier,
        brier_after=tuned_brier,
    )
