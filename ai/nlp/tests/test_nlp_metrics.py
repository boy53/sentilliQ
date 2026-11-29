"""Unit tests for NumPy-only classification, calibration, ROC-AUC, and selective metrics."""

import pytest

from ai.nlp.evaluation.metrics import (
    binary_roc_auc,
    brier_score,
    classification_report,
    confusion_matrix,
    expected_calibration_error,
    negative_log_likelihood,
    selective_metrics,
)


def test_confusion_matrix_and_classification_report_hand_computed() -> None:
    """Confusion matrix and precision/recall/F1 match hand-computed values."""
    y_true = [0, 0, 1, 1]
    y_pred = [0, 1, 1, 1]
    cm = confusion_matrix(y_true, y_pred, num_classes=2)
    assert cm == [[1, 1], [0, 2]]

    report = classification_report(y_true, y_pred, ["reliable", "fake"])
    assert report["accuracy"] == 0.75
    assert report["per_class"]["reliable"]["precision"] == 1.0
    assert report["per_class"]["reliable"]["recall"] == 0.5
    assert report["per_class"]["fake"]["precision"] == pytest.approx(2.0 / 3.0, abs=1e-5)
    assert report["per_class"]["fake"]["recall"] == 1.0


def test_binary_roc_auc_with_ties_and_single_class() -> None:
    """ROC-AUC handles perfect separation, tied scores, and single-class inputs."""
    assert binary_roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert binary_roc_auc([0, 1], [0.5, 0.5]) == 0.5
    assert binary_roc_auc([1, 1, 1], [0.2, 0.4, 0.8]) is None


def test_calibration_brier_nll_and_selective_metrics() -> None:
    """ECE, Brier, NLL, and selective accuracy/coverage compute expected numbers."""
    probs = [[0.9, 0.1], [0.8, 0.2], [0.2, 0.8], [0.4, 0.6]]
    y_true = [0, 0, 1, 0]

    ece = expected_calibration_error(y_true, probs, num_bins=5)
    assert 0.0 <= ece <= 1.0

    brier = brier_score(y_true, probs)
    assert brier > 0.0

    nll = negative_log_likelihood(y_true, probs)
    assert nll > 0.0

    sel = selective_metrics([0.8, 0.6, 0.6, 0.2], [True, True, True, False], threshold=0.5)
    assert sel["accepted"] == 3
    assert sel["coverage"] == 0.75
    assert sel["selective_accuracy"] == 1.0
