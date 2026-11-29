"""Protocol contract and shared keyframe container for Computer Vision forensics."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from shared.contracts.enums import InputType
from shared.contracts.vision import VisionResult


@dataclass(frozen=True, slots=True)
class SampledFrame:
    """Bounded RGB video keyframe shared across Vision and OCR pipelines."""

    frame_index: int
    timestamp_seconds: float
    rgb_array: Any
    width: int
    height: int


class VisionServiceProtocol(Protocol):
    """Domain service interface for image/video forensics, manipulation, and deepfake checks."""

    def analyze(
        self,
        media_path: Path,
        *,
        input_type: InputType = InputType.IMAGE,
        declared_mime_type: str | None = None,
        shared_frames: Sequence[SampledFrame] | None = None,
        artifact_output_dir: Path | None = None,
        artifact_url_prefix: str | None = None,
    ) -> VisionResult:
        """Analyze an image, meme, screenshot, or video and return a validated VisionResult."""
