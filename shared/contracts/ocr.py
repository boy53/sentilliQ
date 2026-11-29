"""Optical Character Recognition (OCR) contracts."""

from pydantic import Field, model_validator

from shared.constants import MAX_VIDEO_KEYFRAMES
from shared.contracts.base import (
    ConfidenceScore,
    ContractBaseModel,
    NonNegativeFloat,
    NonNegativeInt,
)
from shared.contracts.common import ModuleResultBase
from shared.contracts.enums import ModuleStatus


class BoundingBox(ContractBaseModel):
    """Axis-aligned pixel bounding box in image coordinates."""

    x_min: NonNegativeFloat
    y_min: NonNegativeFloat
    x_max: NonNegativeFloat
    y_max: NonNegativeFloat

    @model_validator(mode="after")
    def _validate_bounds(self) -> "BoundingBox":
        if self.x_max <= self.x_min:
            raise ValueError("x_max must be strictly greater than x_min")
        if self.y_max <= self.y_min:
            raise ValueError("y_max must be strictly greater than y_min")
        return self


class OCRTextRegion(ContractBaseModel):
    """Single detected text region from an image or video keyframe."""

    text: str = Field(min_length=1, max_length=2000)
    confidence: ConfidenceScore
    bbox: BoundingBox
    frame_index: NonNegativeInt | None = None
    timestamp_seconds: NonNegativeFloat | None = None
    filtered_as_ui_chrome: bool = False


class OCRResult(ModuleResultBase):
    """Output contract for the OCR text extraction and cleaning module."""

    raw_text: str = ""
    cleaned_text: str = ""
    alphabetic_token_count: NonNegativeInt = 0
    regions: list[OCRTextRegion] = Field(default_factory=list)
    frames_sampled: int = Field(default=1, ge=0, le=MAX_VIDEO_KEYFRAMES)
    deduplicated_line_count: NonNegativeInt = 0
    ui_chrome_stripped_count: NonNegativeInt = 0

    @model_validator(mode="after")
    def _validate_ocr_state(self) -> "OCRResult":
        if self.status in {
            ModuleStatus.PROCESSING,
            ModuleStatus.UNAVAILABLE_MODEL,
            ModuleStatus.FAILURE,
        }:
            if self.regions or self.cleaned_text:
                raise ValueError(
                    "OCR regions and cleaned_text must be empty when status is "
                    f"'{self.status.value}'"
                )
        return self
