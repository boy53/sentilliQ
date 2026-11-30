"""Top-level analysis submission request and unified report response contracts."""

from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from shared.constants import (
    ALLOWED_IMAGE_MIME_TYPES,
    ALLOWED_VIDEO_MIME_TYPES,
    MAX_IMAGE_SIZE_BYTES,
    MAX_TEXT_CHARS,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_SIZE_BYTES,
    MIN_TEXT_CHARS,
)
from shared.contracts.base import (
    SCHEMA_VERSION,
    ContractBaseModel,
    NonNegativeInt,
    SemVerStr,
    Sha256Str,
)
from shared.contracts.enums import AnalysisStatus, InputType, ModuleStatus
from shared.contracts.errors import ErrorDetail
from shared.contracts.fusion import FusionResult
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.verification import EvidenceVerificationResult, UrlExtractionSummary
from shared.contracts.vision import VisionResult


class MediaInputMetadata(ContractBaseModel):
    """Validated metadata describing an uploaded image, meme, screenshot, or video."""

    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0, le=MAX_VIDEO_SIZE_BYTES)
    duration_seconds: float | None = Field(
        default=None,
        gt=0.0,
        le=MAX_VIDEO_DURATION_SECONDS,
    )
    sha256: Sha256Str | None = None


class AnalysisRequest(ContractBaseModel):
    """Unified submission contract for text, image, meme, screenshot, video, and url inputs."""

    schema_version: SemVerStr = SCHEMA_VERSION
    input_type: InputType
    text: str | None = None
    url: str | None = Field(default=None, max_length=2048)
    media: MediaInputMetadata | None = None
    source_context: str | None = Field(default=None, max_length=500)
    skip_cache: bool = False

    @model_validator(mode="after")
    def _validate_modality_inputs(self) -> "AnalysisRequest":
        stripped_text = self.text.strip() if self.text is not None else ""
        stripped_url = self.url.strip() if self.url is not None else ""

        if self.input_type == InputType.TEXT:
            if self.media is not None:
                raise ValueError("media must be None when input_type is 'text'")
            if not stripped_text:
                raise ValueError("text is required when input_type is 'text'")
            if len(stripped_text) < MIN_TEXT_CHARS:
                raise ValueError(
                    f"text must contain at least {MIN_TEXT_CHARS} non-whitespace characters"
                )
            if len(stripped_text) > MAX_TEXT_CHARS:
                raise ValueError(f"text must not exceed {MAX_TEXT_CHARS} characters")
        elif self.input_type == InputType.URL:
            if self.media is not None:
                raise ValueError("media must be None when input_type is 'url'")
            if not stripped_url:
                raise ValueError("url is required when input_type is 'url'")
            lowered = stripped_url.lower()
            if not (lowered.startswith("http://") or lowered.startswith("https://")):
                raise ValueError("url must start with 'http://' or 'https://'")
        elif self.input_type in {InputType.IMAGE, InputType.MEME, InputType.SCREENSHOT}:
            if self.media is None:
                raise ValueError(f"media is required when input_type is '{self.input_type.value}'")
            if self.media.mime_type not in ALLOWED_IMAGE_MIME_TYPES:
                raise ValueError(
                    f"Unsupported image mime_type '{self.media.mime_type}'; allowed: "
                    f"{sorted(ALLOWED_IMAGE_MIME_TYPES)}"
                )
            if self.media.size_bytes > MAX_IMAGE_SIZE_BYTES:
                raise ValueError(
                    f"Image size_bytes {self.media.size_bytes} exceeds limit of "
                    f"{MAX_IMAGE_SIZE_BYTES} bytes"
                )
            if self.media.duration_seconds is not None:
                raise ValueError("duration_seconds must be None for image submissions")
            if stripped_text and len(stripped_text) > MAX_TEXT_CHARS:
                raise ValueError(f"text must not exceed {MAX_TEXT_CHARS} characters")
        elif self.input_type == InputType.VIDEO:
            if self.media is None:
                raise ValueError("media is required when input_type is 'video'")
            if self.media.mime_type not in ALLOWED_VIDEO_MIME_TYPES:
                raise ValueError(
                    f"Unsupported video mime_type '{self.media.mime_type}'; allowed: "
                    f"{sorted(ALLOWED_VIDEO_MIME_TYPES)}"
                )
            if self.media.size_bytes > MAX_VIDEO_SIZE_BYTES:
                raise ValueError(
                    f"Video size_bytes {self.media.size_bytes} exceeds limit of "
                    f"{MAX_VIDEO_SIZE_BYTES} bytes"
                )
            if stripped_text and len(stripped_text) > MAX_TEXT_CHARS:
                raise ValueError(f"text must not exceed {MAX_TEXT_CHARS} characters")

        return self


class AnalysisResults(ContractBaseModel):
    """Per-module analytical outputs keyed by domain."""

    nlp: NLPResult | None = None
    vision: VisionResult | None = None
    ocr: OCRResult | None = None
    geolocation: GeolocationResult | None = None
    url_extraction: UrlExtractionSummary | None = None
    verification: EvidenceVerificationResult | None = None


class AnalysisResponse(ContractBaseModel):
    """Canonical unified response envelope for every multimodal analysis."""

    schema_version: SemVerStr = SCHEMA_VERSION
    analysis_id: UUID
    input_type: InputType
    status: AnalysisStatus
    results: AnalysisResults
    final_result: FusionResult | None = None
    created_at: AwareDatetime
    completed_at: AwareDatetime | None = None
    processing_ms: NonNegativeInt | None = None
    cached: bool = False
    content_sha256: Sha256Str | None = None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def _validate_response_invariants(self) -> "AnalysisResponse":
        if self.completed_at is not None and self.completed_at < self.created_at:
            raise ValueError("completed_at must be >= created_at")

        if self.status in {AnalysisStatus.COMPLETED, AnalysisStatus.PARTIAL}:
            if self.final_result is None:
                raise ValueError(f"final_result is required when status is '{self.status.value}'")

        if self.status == AnalysisStatus.COMPLETED and self.error is not None:
            raise ValueError("error must be None when status is 'completed'")

        if self.status == AnalysisStatus.FAILED and self.error is None:
            raise ValueError("error is required when status is 'failed'")

        if self.input_type == InputType.TEXT:
            if (
                self.results.vision is not None
                and self.results.vision.status != ModuleStatus.MISSING_RESULTS
            ):
                raise ValueError(
                    "results.vision must be None or 'missing_results' for 'text' submissions"
                )
            if (
                self.results.ocr is not None
                and self.results.ocr.status != ModuleStatus.MISSING_RESULTS
            ):
                raise ValueError(
                    "results.ocr must be None or 'missing_results' for 'text' submissions"
                )

        return self
