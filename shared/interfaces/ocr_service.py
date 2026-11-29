"""Protocol contract for Optical Character Recognition (OCR) services."""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from shared.contracts.enums import InputType
from shared.contracts.ocr import OCRResult
from shared.interfaces.vision_service import SampledFrame


class OCRServiceProtocol(Protocol):
    """Domain service interface for image, screenshot, meme, and video-frame OCR."""

    def extract(
        self,
        media_path: Path,
        *,
        input_type: InputType = InputType.IMAGE,
        declared_mime_type: str | None = None,
        shared_frames: Sequence[SampledFrame] | None = None,
        languages: Sequence[str] | None = None,
    ) -> OCRResult:
        """Extract and validate readable text from visual media as an OCRResult."""
