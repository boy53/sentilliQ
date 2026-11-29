"""Unit tests for the protocol-only backend OCR-to-NLP handoff service."""

from pathlib import Path

import pytest
from app.services import (
    OCRNLPHandoffResult,
    OCRNLPHandoffService,
    select_forwardable_ocr_text,
)

from shared.contracts.enums import ErrorCode, InputType, ModuleStatus, RiskTier
from shared.contracts.errors import ErrorDetail
from shared.contracts.nlp import CredibilityPrediction, NLPResult
from shared.contracts.ocr import BoundingBox, OCRResult, OCRTextRegion


class _StubOCRService:
    def __init__(self, result: OCRResult) -> None:
        self._result = result
        self.calls: list[tuple[Path, InputType, tuple[str, ...] | None]] = []

    def extract(
        self,
        media_path: Path,
        *,
        input_type: InputType = InputType.IMAGE,
        declared_mime_type: str | None = None,
        shared_frames=None,
        languages=None,
    ) -> OCRResult:
        del declared_mime_type, shared_frames
        self.calls.append((media_path, input_type, tuple(languages) if languages else None))
        return self._result


class _StubNLPService:
    def __init__(self) -> None:
        self.recorded_calls: list[tuple[str | None, str | None]] = []

    def analyze(self, *, user_text: str | None, ocr_text: str | None = None) -> NLPResult:
        self.recorded_calls.append((user_text, ocr_text))
        combined = " ".join(part for part in (user_text, ocr_text) if part and part.strip())
        tokens = len(combined.split())
        if tokens < 15:
            return NLPResult(
                status=ModuleStatus.INSUFFICIENT_INPUT,
                alphabetic_token_count=tokens,
                verdict="insufficient_information",
            )
        return NLPResult(
            status=ModuleStatus.LOW_CONFIDENCE,
            confidence=0.45,
            alphabetic_token_count=tokens,
            credibility=CredibilityPrediction(
                risk_score=0.5,
                risk_tier=RiskTier.MODERATE,
                confidence=0.45,
            ),
            verdict="uncertain",
        )


def test_select_forwardable_ocr_text_gates_non_usable_states() -> None:
    """Only non-empty cleaned_text from usable statuses may be forwarded to NLP."""
    ok_res = OCRResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.91,
        raw_text="10:42 PM Headline text",
        cleaned_text="Headline text",
        alphabetic_token_count=2,
        regions=[
            OCRTextRegion(
                text="Headline text",
                confidence=0.91,
                bbox=BoundingBox(x_min=1.0, y_min=2.0, x_max=50.0, y_max=20.0),
            )
        ],
    )
    assert select_forwardable_ocr_text(ok_res) == "Headline text"

    missing_res = OCRResult(status=ModuleStatus.MISSING_RESULTS)
    assert select_forwardable_ocr_text(missing_res) is None

    unavail_res = OCRResult(status=ModuleStatus.UNAVAILABLE_MODEL)
    assert select_forwardable_ocr_text(unavail_res) is None

    fail_res = OCRResult(
        status=ModuleStatus.FAILURE,
        error=ErrorDetail(code=ErrorCode.INFERENCE_FAILURE, message="crash", retryable=True),
    )
    assert select_forwardable_ocr_text(fail_res) is None


def test_handoff_forwards_cleaned_ocr_text_and_handles_text_only(tmp_path: Path) -> None:
    """OCRNLPHandoffService forwards cleaned OCR text for media and skips OCR for text."""
    media = tmp_path / "meme.png"
    media.write_bytes(b"placeholder")
    cleaned_claim = (
        "Breaking curfew declared in Geneva tonight while emergency transit workers "
        "inspect power substations across downtown districts"
    )
    ocr_res = OCRResult(
        status=ModuleStatus.SUCCESS,
        confidence=0.88,
        raw_text=cleaned_claim,
        cleaned_text=cleaned_claim,
        alphabetic_token_count=16,
        regions=[
            OCRTextRegion(
                text=cleaned_claim,
                confidence=0.88,
                bbox=BoundingBox(x_min=10.0, y_min=10.0, x_max=200.0, y_max=40.0),
            )
        ],
    )
    ocr_stub = _StubOCRService(ocr_res)
    nlp_stub = _StubNLPService()
    handoff = OCRNLPHandoffService(ocr_service=ocr_stub, nlp_service=nlp_stub)

    result = handoff.extract_and_analyze(
        media,
        input_type=InputType.MEME,
        user_text="Saw this shared online:",
        languages=("en",),
    )
    assert isinstance(result, OCRNLPHandoffResult)
    assert result.forwarded_ocr_text == cleaned_claim
    assert result.nlp_result.status == ModuleStatus.LOW_CONFIDENCE
    assert nlp_stub.recorded_calls[-1] == ("Saw this shared online:", cleaned_claim)

    text_only = handoff.extract_and_analyze(
        None,
        input_type=InputType.TEXT,
        user_text="Plain user article text without uploaded media.",
    )
    assert text_only.ocr_result.status == ModuleStatus.MISSING_RESULTS
    assert text_only.forwarded_ocr_text is None
    assert nlp_stub.recorded_calls[-1] == (
        "Plain user article text without uploaded media.",
        None,
    )


def test_handoff_requires_media_path_for_visual_modalities() -> None:
    """Visual submissions without a media_path raise ValueError immediately."""
    handoff = OCRNLPHandoffService(
        ocr_service=_StubOCRService(OCRResult(status=ModuleStatus.MISSING_RESULTS)),
        nlp_service=_StubNLPService(),
    )
    with pytest.raises(ValueError, match="media_path is required"):
        handoff.extract_and_analyze(None, input_type=InputType.IMAGE)
