"""Calibration and classification evaluation metrics for score fusion."""

from collections.abc import Sequence
from dataclasses import dataclass

from ai.fusion.calibration.tune_weights import CalibrationSample, _predict_sample


@dataclass(frozen=True, slots=True)
class FusionEvalReport:
    """Aggregate discrimination and calibration metrics for fused predictions."""

    count: int
    brier_score: float
    ece: float
    roc_auc: float | None
    macro_f1: float
    accuracy: float


def brier_score(probs: Sequence[float], labels: Sequence[int]) -> float:
    """Compute mean squared error Brier score across [0.0, 1.0] probabilities."""
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have equal length.")
    if not probs:
        return 0.0
    total = sum(
        (float(p) - (1.0 if y > 0 else 0.0)) ** 2 for p, y in zip(probs, labels, strict=True)
    )
    return round(total / float(len(probs)), 6)


def expected_calibration_error(
    probs: Sequence[float],
    labels: Sequence[int],
    *,
    num_bins: int = 10,
) -> float:
    """Compute Expected Calibration Error (ECE) over equal-width probability bins."""
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have equal length.")
    n = len(probs)
    if n == 0:
        return 0.0

    ece = 0.0
    for bin_idx in range(num_bins):
        low = bin_idx / float(num_bins)
        high = (bin_idx + 1) / float(num_bins)
        members = [
            (float(p), 1.0 if y > 0 else 0.0)
            for p, y in zip(probs, labels, strict=True)
            if (low <= float(p) < high) or (bin_idx == num_bins - 1 and float(p) == high)
        ]
        if not members:
            continue
        avg_conf = sum(p for p, _ in members) / float(len(members))
        avg_acc = sum(y for _, y in members) / float(len(members))
        ece += (len(members) / float(n)) * abs(avg_acc - avg_conf)
    return round(ece, 6)


def roc_auc_score(probs: Sequence[float], labels: Sequence[int]) -> float | None:
    """Compute exact Mann-Whitney / trapezoidal ROC-AUC handling tied predictions."""
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have equal length.")
    pos_scores = [float(p) for p, y in zip(probs, labels, strict=True) if y > 0]
    neg_scores = [float(p) for p, y in zip(probs, labels, strict=True) if y <= 0]
    if not pos_scores or not neg_scores:
        return None

    wins = 0.0
    for p_pos in pos_scores:
        for p_neg in neg_scores:
            if p_pos > p_neg:
                wins += 1.0
            elif p_pos == p_neg:
                wins += 0.5
    return round(wins / float(len(pos_scores) * len(neg_scores)), 6)


def macro_f1_score(
    probs: Sequence[float],
    labels: Sequence[int],
    *,
    threshold: float = 0.5,
) -> float:
    """Compute binary macro-averaged F1 across positive and negative classes."""
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have equal length.")
    if not probs:
        return 0.0

    f1_values: list[float] = []
    for target in (0, 1):
        tp = fp = fn = 0
        for p, y in zip(probs, labels, strict=True):
            pred_cls = 1 if float(p) >= threshold else 0
            true_cls = 1 if y > 0 else 0
            if pred_cls == target and true_cls == target:
                tp += 1
            elif pred_cls == target and true_cls != target:
                fp += 1
            elif pred_cls != target and true_cls == target:
                fn += 1
        denom = (2 * tp) + fp + fn
        f1_values.append((2.0 * tp) / float(denom) if denom > 0 else 0.0)
    return round(sum(f1_values) / 2.0, 6)


def evaluate_fusion_predictions(
    probs: Sequence[float],
    labels: Sequence[int],
    *,
    threshold: float = 0.5,
) -> FusionEvalReport:
    """Summarize accuracy, Macro-F1, ROC-AUC, Brier score, and ECE."""
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have equal length.")
    if not probs:
        return FusionEvalReport(
            count=0,
            brier_score=0.0,
            ece=0.0,
            roc_auc=None,
            macro_f1=0.0,
            accuracy=0.0,
        )

    correct = sum(
        1
        for p, y in zip(probs, labels, strict=True)
        if (1 if float(p) >= threshold else 0) == (1 if y > 0 else 0)
    )
    return FusionEvalReport(
        count=len(probs),
        brier_score=brier_score(probs, labels),
        ece=expected_calibration_error(probs, labels),
        roc_auc=roc_auc_score(probs, labels),
        macro_f1=macro_f1_score(probs, labels, threshold=threshold),
        accuracy=round(correct / float(len(probs)), 6),
    )


def evaluate_modality_ablations(
    samples: Sequence[CalibrationSample],
    *,
    weights: tuple[float, float, float] = (0.50, 0.35, 0.15),
    temps: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> dict[str, FusionEvalReport]:
    """Compare NLP-only, Vision-only, and Full-Fusion performance on validation samples."""
    regimes: dict[str, tuple[float, float, float]] = {
        "nlp_only": (1.0, 0.0, 0.0),
        "vision_only": (0.0, 1.0, 0.0),
        "full_fusion": weights,
    }
    reports: dict[str, FusionEvalReport] = {}
    for name, w_vec in regimes.items():
        probs: list[float] = []
        ys: list[int] = []
        for sample in samples:
            pred = _predict_sample(sample, weights=w_vec, temps=temps)
            if pred is None:
                continue
            probs.append(pred)
            ys.append(1 if sample.label > 0 else 0)
        reports[name] = evaluate_fusion_predictions(probs, ys)
    return reports
