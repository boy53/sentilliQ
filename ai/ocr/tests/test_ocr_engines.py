"""Tests for EasyOCREngine language validation, polygon conversion, and offline guard."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ai.ocr.config import OCRConfig
from ai.ocr.engines.base import OCRConfigurationError, OCRModelUnavailableError
from ai.ocr.engines.easyocr_engine import (
    EasyOCREngine,
    polygon_to_axis_aligned_bounds,
    validate_easyocr_languages,
)
from ai.ocr.tests.conftest import FakeEasyOCRReader
from shared.contracts.enums import ModelRuntime


def test_language_validation_accepts_supported_and_rejects_unknown() -> None:
    """Language validator normalizes supported EasyOCR codes and rejects unknown ones."""
    assert validate_easyocr_languages(["EN", "fr", "en"]) == ("en", "fr")

    with pytest.raises(OCRConfigurationError):
        validate_easyocr_languages([])

    with pytest.raises(OCRConfigurationError):
        validate_easyocr_languages(["xx_not_real"])


def test_polygon_to_axis_aligned_bounds_handles_rotated_and_degenerate_boxes() -> None:
    """Rotated quadrilaterals convert to enclosing boxes; zero-area polygons return None."""
    bounds = polygon_to_axis_aligned_bounds([[12, 20], [110, 18], [112, 48], [10, 50]])
    assert bounds == (10.0, 18.0, 112.0, 50.0)

    assert polygon_to_axis_aligned_bounds([[5, 5], [5, 5], [5, 15], [5, 15]]) is None
    assert polygon_to_axis_aligned_bounds([[float("nan"), 1], [10, 1], [10, 20], [1, 20]]) is None


def test_easyocr_engine_wraps_reader_and_reports_missing_offline_weights(tmp_path: Path) -> None:
    """EasyOCREngine parses reader detections and fails cleanly offline if weights lack."""
    captured_args: dict[str, Any] = {}

    def _factory(lang_list: list[str], **kwargs: Any) -> FakeEasyOCRReader:
        captured_args["lang_list"] = lang_list
        captured_args.update(kwargs)
        return FakeEasyOCRReader(
            [
                ([[10, 10], [200, 10], [200, 40], [10, 40]], "Curfew alert", 0.93),
                ([[5, 5], [5, 5], [5, 20], [5, 20]], "Degenerate", 0.99),
                ([[20, 60], [120, 60], [120, 80], [20, 80]], "   ", 0.85),
            ]
        )

    cfg = OCRConfig(
        languages=("en", "de"),
        model_storage_dir=tmp_path,
        download_enabled=False,
        decoder="beamsearch",
    )
    engine = EasyOCREngine(cfg, reader_factory=_factory)
    assert captured_args["lang_list"] == ["en", "de"]
    assert captured_args["download_enabled"] is False
    assert engine.metadata.runtime == ModelRuntime.EASYOCR
    assert engine.metadata.model_id == "easyocr-en-de"

    boxes = engine.detect_and_recognize(np.zeros((96, 240, 3), dtype=np.uint8))
    assert len(boxes) == 1
    assert boxes[0].text == "Curfew alert"
    assert boxes[0].confidence == pytest.approx(0.93)

    # Real easyocr.Reader against an empty directory with download_enabled=False must raise
    # OCRModelUnavailableError without making any network requests.
    empty_dir = tmp_path / "no_weights"
    empty_dir.mkdir()
    real_cfg = OCRConfig(languages=("en",), model_storage_dir=empty_dir, download_enabled=False)
    with pytest.raises(OCRModelUnavailableError, match="download_enabled=False"):
        EasyOCREngine(real_cfg)
