"""Backend integration layer forwarding cleaned OCR text to NLP without AI coupling."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from shared.contracts.enums import InputType, ModuleStatus
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.interfaces import NLPServiceProtocol, OCRServiceProtocol, SampledFrame

_FORWARDABLE_STATUSES: frozenset[ModuleStatus] = frozenset(
    {
        ModuleStatus.SUCCESS,
        ModuleStatus.LOW_CONFIDENCE,
        ModuleStatus.INSUFFICIENT_INPUT,
    }
)


@dataclass(frozen=True, slots=True)
class OCRNLPHandoffResult:
    """Paired OCR extraction output and downstream NLP analysis result."""

    ocr_result: OCRResult
    nlp_result: NLPResult
    forwarded_ocr_text: str | None


def select_forwardable_ocr_text(ocr_result: OCRResult) -> str | None:
    """Return cleaned OCR text eligible for NLP forwarding, or None if unusable.

    Extracted OCR text reflects character recognition only and is never treated as
    factual verification. Non-predictive error or unavailable states forward None.
    """
    if ocr_result.status not in _FORWARDABLE_STATUSES:
        return None
    cleaned = ocr_result.cleaned_text.strip()
    return cleaned or None


class OCRNLPHandoffService:
    """Backend orchestrator helper bridging OCRServiceProtocol to NLPServiceProtocol."""

    def __init__(
        self,
        *,
        ocr_service: OCRServiceProtocol,
        nlp_service: NLPServiceProtocol,
    ) -> None:
        self._ocr = ocr_service
        self._nlp = nlp_service

    def extract_and_analyze(
        self,
        media_path: Path | None,
        *,
        input_type: InputType,
        user_text: str | None = None,
        declared_mime_type: str | None = None,
        shared_frames: Sequence[SampledFrame] | None = None,
        languages: Sequence[str] | None = None,
    ) -> OCRNLPHandoffResult:
        """Run OCR on visual media and forward validated cleaned_text to NLP."""
        if input_type == InputType.TEXT:
            ocr_result = OCRResult(
                status=ModuleStatus.MISSING_RESULTS,
                status_reason="OCR skipped for text-only submissions.",
                frames_sampled=0,
            )
            nlp_result = self._nlp.analyze(user_text=user_text, ocr_text=None)
            return OCRNLPHandoffResult(
                ocr_result=ocr_result,
                nlp_result=nlp_result,
                forwarded_ocr_text=None,
            )

        if media_path is None:
            raise ValueError(f"media_path is required when input_type is '{input_type.value}'.")

        ocr_result = self._ocr.extract(
            media_path,
            input_type=input_type,
            declared_mime_type=declared_mime_type,
            shared_frames=shared_frames,
            languages=languages,
        )
        forwarded_text = select_forwardable_ocr_text(ocr_result)
        nlp_result = self._nlp.analyze(user_text=user_text, ocr_text=forwarded_text)
        return OCRNLPHandoffResult(
            ocr_result=ocr_result,
            nlp_result=nlp_result,
            forwarded_ocr_text=forwarded_text,
        )
