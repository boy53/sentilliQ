"""Tests for FusionAssessmentBundle preservation, evaluation metrics, and DAG isolation."""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ai.fusion.calibration.tune_weights import CalibrationSample
from ai.fusion.config import FusionConfig
from ai.fusion.evaluation.metrics import (
    brier_score,
    evaluate_fusion_predictions,
    evaluate_modality_ablations,
    expected_calibration_error,
    macro_f1_score,
    roc_auc_score,
)
from ai.fusion.inference.service import FusionService
from ai.fusion.tests.conftest import (
    make_geo_result,
    make_nlp_result,
    make_ocr_result,
    make_vision_result,
)
from shared.contracts.fusion import DEFAULT_AI_DISCLAIMER, FusionResult

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_assess_preserves_raw_predictions_disclaimer_and_json_roundtrip() -> None:
    """FusionService.assess returns untouched per-module predictions alongside FusionResult."""
    nlp = make_nlp_result(risk_score=0.55, confidence=0.84)
    vision = make_vision_result(visual_risk_score=0.45, confidence=0.80)
    ocr = make_ocr_result()
    geo = make_geo_result(conflict=False)

    bundle = FusionService(FusionConfig()).assess(
        nlp=nlp,
        vision=vision,
        ocr=ocr,
        geolocation=geo,
    )
    assert bundle.results.nlp == nlp
    assert bundle.results.vision == vision
    assert bundle.results.ocr == ocr
    assert bundle.results.geolocation == geo
    assert bundle.final_result.disclaimer == DEFAULT_AI_DISCLAIMER

    round_tripped = FusionResult.model_validate_json(
        json.dumps(bundle.final_result.model_dump(mode="json"))
    )
    assert round_tripped.overall_risk_score == bundle.final_result.overall_risk_score
    assert round_tripped.assessment_label == bundle.final_result.assessment_label


def test_fusion_evaluation_metrics_and_modality_ablations() -> None:
    """Brier, ECE, ROC-AUC, Macro-F1, and modality ablation comparisons compute accurately."""
    probs = [0.90, 0.80, 0.20, 0.10]
    labels = [1, 1, 0, 0]

    report = evaluate_fusion_predictions(probs, labels)
    assert report.count == 4
    assert report.accuracy == 1.0
    assert report.macro_f1 == 1.0
    assert report.roc_auc == 1.0
    assert report.brier_score == pytest.approx(brier_score(probs, labels))
    assert report.ece == pytest.approx(expected_calibration_error(probs, labels))
    assert macro_f1_score([0.6], [1]) == pytest.approx(0.5)
    assert roc_auc_score([0.6], [1]) is None

    samples = [
        CalibrationSample(label=1, nlp_score=0.85, vision_score=0.45, ocr_score=0.80),
        CalibrationSample(label=1, nlp_score=0.48, vision_score=0.88, ocr_score=0.75),
        CalibrationSample(label=0, nlp_score=0.15, vision_score=0.20, ocr_score=0.20),
        CalibrationSample(label=0, nlp_score=0.25, vision_score=0.12, ocr_score=0.15),
    ]
    ablations = evaluate_modality_ablations(samples)
    assert set(ablations.keys()) == {"nlp_only", "vision_only", "full_fusion"}
    assert ablations["full_fusion"].accuracy == 1.0


def test_fusion_dag_isolation_and_lazy_imports() -> None:
    """ai/fusion imports no sibling AI packages, backend, React, or heavy ML libraries."""
    fusion_root = REPO_ROOT / "ai" / "fusion"
    forbidden = (
        "ai.nlp",
        "ai.vision",
        "ai.ocr",
        "ai.geolocation",
        "backend",
        "app",
        "sqlalchemy",
    )
    for py_file in fusion_root.rglob("*.py"):
        if "tests" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden), f"{py_file}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden), f"{py_file}: {node.module}"

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    code = (
        "import sys, ai.fusion.inference.service; "
        "bad = [m for m in ('torch', 'transformers', 'easyocr', 'spacy', 'cv2', 'geopy') "
        "if m in sys.modules]; "
        "assert not bad, f'Unexpected heavy imports on module import: {bad}'"
    )
    subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT), env=env, check=True)
