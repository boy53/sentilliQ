"""Protocol contract and container for single-pass OpenCV video keyframe sampling."""

from pathlib import Path
from typing import Protocol

from pydantic import ConfigDict, Field

from shared.contracts.base import ContractBaseModel, NonNegativeFloat
from shared.interfaces.vision_service import SampledFrame


class SampledVideoBundle(ContractBaseModel):
    """Probed video dimensions, duration, and bounded sampled keyframes."""

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        extra="forbid",
        frozen=True,
    )

    frames: tuple[SampledFrame, ...] = Field(default_factory=tuple)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_seconds: float = Field(gt=0.0)
    fps: NonNegativeFloat = 0.0
    warnings: tuple[str, ...] = Field(default_factory=tuple)


class VideoFrameSamplerProtocol(Protocol):
    """Interface for single-pass video probing and bounded keyframe extraction."""

    def sample(
        self,
        video_path: Path,
        *,
        declared_mime_type: str | None = None,
        max_duration_seconds: float | None = None,
    ) -> SampledVideoBundle:
        """Validate video container/duration and extract bounded keyframes."""
