"""Adapter exposing OpenCV video probing/sampling via VideoFrameSamplerProtocol."""

from pathlib import Path

from ai.vision.config import VisionConfig
from ai.vision.video.extractor import extract_video_keyframes
from shared.interfaces.video_sampler import SampledVideoBundle


class OpenCVVideoFrameSampler:
    """Single-pass OpenCV keyframe extractor shared across Vision and OCR pipelines."""

    def __init__(self, config: VisionConfig | None = None) -> None:
        self._config = config or VisionConfig()

    def sample(
        self,
        video_path: Path,
        *,
        declared_mime_type: str | None = None,
        max_duration_seconds: float | None = None,
    ) -> SampledVideoBundle:
        """Validate container/duration caps and extract bounded 1 fps keyframes."""
        cfg = (
            self._config.model_copy(update={"max_video_duration_seconds": max_duration_seconds})
            if max_duration_seconds is not None
            else self._config
        )
        result = extract_video_keyframes(
            video_path,
            config=cfg,
            declared_mime_type=declared_mime_type,
        )
        return SampledVideoBundle(
            frames=tuple(result.frames),
            width=result.video_meta.width,
            height=result.video_meta.height,
            duration_seconds=result.video_meta.duration_seconds,
            fps=result.video_meta.fps,
            warnings=tuple(result.warnings),
        )
