"""Engine protocol, raw detection boxes, and typed OCR engine exceptions."""

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from shared.contracts.common import ModelMetadata
from shared.exceptions import DomainError, ServiceUnavailableError


class OCREngineError(DomainError):
    """Base error for OCR engine configuration and inference failures."""


class OCRConfigurationError(OCREngineError):
    """Raised when configured OCR languages or runtime options are invalid."""


class OCRModelUnavailableError(ServiceUnavailableError):
    """Raised when offline EasyOCR detector or recognizer weights are absent."""


class OCRInferenceError(OCREngineError):
    """Raised when an OCR engine fails unexpectedly during frame execution."""


@dataclass(frozen=True, slots=True)
class RawTextBox:
    """Single uncleaned text detection emitted by an OCR engine."""

    text: str
    confidence: float
    x_min: float
    y_min: float
    x_max: float
    y_max: float


class OCREngineProtocol(Protocol):
    """Engine abstraction returning raw polygon/box text detections from an RGB frame."""

    @property
    def languages(self) -> tuple[str, ...]:
        """Normalized language codes active on this engine instance."""

    @property
    def metadata(self) -> ModelMetadata:
        """Provenance metadata describing this OCR engine instance."""

    def detect_and_recognize(self, rgb_image: np.ndarray) -> list[RawTextBox]:
        """Run text detection and recognition on a contiguous RGB uint8 image array."""
