"""NumPy-only classification, calibration, and selective-prediction evaluation metrics."""

from collections.abc import Sequence
from typing import Any

import numpy as np


def confusion_matrix(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    num_classes: int,
) -> list[list[int]]:
    """Compute a num_classes x num_classes integer confusion matrix."""
    matrix = np.zeros((num_classes, num_classes), dtype=np.int64)
    for t_val, p_val in zip(y_true, y_pred, strict=True):
        if 0 <= t_val < num_classes and 0 <= p_val < num_classes:
            matrix[t_val, p_val] += 1
    return matrix.tolist()


def classification_report(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    labels: Sequence[str],
) -> dict[str, Any]:
    """Compute per-class precision/recall/F1/support plus accuracy, macro-F1, and weighted-F1."""
    num_classes = len(labels)
    cm = np.asarray(confusion_matrix(y_true, y_pred, num_classes), dtype=np.int64)
    total = int(cm.sum())
    accuracy = float(np.trace(cm) / total) if total > 0 else 0.0

    per_class: dict[str, dict[str, float | int]] = {}
    f1_values: list[float] = []
    supports: list[int] = []

    for idx, label in enumerate(labels):
        tp = int(cm[idx, idx])
        fp = int(cm[:, idx].sum() - tp)
        fn = int(cm[idx, :].sum() - tp)
        support = int(cm[idx, :].sum())

        precision = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        recall = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        f1 = (
            float(2.0 * precision * recall / (precision + recall))
            if (precision + recall) > 0.0
            else 0.0
        )

        per_class[label] = {
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "support": support,
        }
        f1_values.append(f1)
        supports.append(support)

    macro_f1 = float(np.mean(f1_values)) if f1_values else 0.0
    weighted_f1 = float(np.average(f1_values, weights=supports)) if sum(supports) > 0 else 0.0

    return {
        "total": total,
        "accuracy": round(accuracy, 6),
        "macro_f1": round(macro_f1, 6),
        "weighted_f1": round(weighted_f1, 6),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
    }


def binary_roc_auc(
    y_true_binary: Sequence[int],
    y_score: Sequence[float],
) -> float | None:
    """Compute exact rank-based ROC-AUC with average tie ranks; None if single class."""
    y_arr = np.asarray(y_true_binary, dtype=np.int64)
    s_arr = np.asarray(y_score, dtype=np.float64)
    if len(y_arr) != len(s_arr) or len(y_arr) == 0:
        return None

    pos_count = int((y_arr == 1).sum())
    neg_count = int((y_arr == 0).sum())
    if pos_count == 0 or neg_count == 0:
        return None

    order = np.argsort(s_arr, kind="mergesort")
    sorted_scores = s_arr[order]
    ranks = np.empty(len(s_arr), dtype=np.float64)

    idx = 0
    n = len(sorted_scores)
    while idx < n:
        end = idx + 1
        while end < n and sorted_scores[end] == sorted_scores[idx]:
            end += 1
        avg_rank = (idx + 1 + end) / 2.0
        ranks[order[idx:end]] = avg_rank
        idx = end

    pos_rank_sum = float(ranks[y_arr == 1].sum())
    auc = (pos_rank_sum - (pos_count * (pos_count + 1) / 2.0)) / float(pos_count * neg_count)
    return round(float(auc), 6)


def expected_calibration_error(
    y_true: Sequence[int],
    probs: Sequence[Sequence[float]],
    *,
    num_bins: int = 15,
) -> float:
    """Compute top-label Expected Calibration Error (ECE) across equal-width bins."""
    if not y_true:
        return 0.0
    y_arr = np.asarray(y_true, dtype=np.int64)
    p_arr = np.asarray(probs, dtype=np.float64)
    confidences = p_arr.max(axis=1)
    predictions = p_arr.argmax(axis=1)
    accuracies = (predictions == y_arr).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, num_bins + 1)
    ece = 0.0
    total = float(len(y_arr))

    for idx in range(num_bins):
        low = bin_edges[idx]
        high = bin_edges[idx + 1]
        if idx == 0:
            mask = (confidences >= low) & (confidences <= high)
        else:
            mask = (confidences > low) & (confidences <= high)
        count = int(mask.sum())
        if count > 0:
            bin_acc = float(accuracies[mask].mean())
            bin_conf = float(confidences[mask].mean())
            ece += (count / total) * abs(bin_acc - bin_conf)

    return round(float(ece), 6)


def brier_score(
    y_true: Sequence[int],
    probs: Sequence[Sequence[float]],
) -> float:
    """Compute multiclass Brier score: mean squared error against one-hot targets."""
    if not y_true:
        return 0.0
    y_arr = np.asarray(y_true, dtype=np.int64)
    p_arr = np.asarray(probs, dtype=np.float64)
    one_hot = np.zeros_like(p_arr)
    one_hot[np.arange(len(y_arr)), y_arr] = 1.0
    return round(float(np.mean(np.sum((p_arr - one_hot) ** 2, axis=1))), 6)


def negative_log_likelihood(
    y_true: Sequence[int],
    probs: Sequence[Sequence[float]],
    eps: float = 1e-12,
) -> float:
    """Compute mean categorical negative log-likelihood."""
    if not y_true:
        return 0.0
    y_arr = np.asarray(y_true, dtype=np.int64)
    p_arr = np.asarray(probs, dtype=np.float64)
    chosen = np.clip(p_arr[np.arange(len(y_arr)), y_arr], eps, 1.0)
    return round(float(-np.mean(np.log(chosen))), 6)


def selective_metrics(
    confidences: Sequence[float],
    correct: Sequence[bool],
    threshold: float,
) -> dict[str, float | int | None]:
    """Compute coverage and selective accuracy for samples meeting confidence threshold."""
    total = len(confidences)
    if total == 0:
        return {
            "threshold": threshold,
            "total": 0,
            "accepted": 0,
            "rejected": 0,
            "coverage": 0.0,
            "selective_accuracy": None,
        }

    accepted_correct = [
        bool(is_ok) for conf, is_ok in zip(confidences, correct, strict=True) if conf >= threshold
    ]
    accepted = len(accepted_correct)
    coverage = round(accepted / float(total), 6)
    sel_acc = (
        round(sum(1 for ok in accepted_correct if ok) / float(accepted), 6)
        if accepted > 0
        else None
    )
    return {
        "threshold": threshold,
        "total": total,
        "accepted": accepted,
        "rejected": total - accepted,
        "coverage": coverage,
        "selective_accuracy": sel_acc,
    }
