"""Computer Vision configuration schema with conservative resource and safety limits."""

from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field

from shared.constants import (
    MAX_IMAGE_SIZE_BYTES,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_KEYFRAMES,
    MAX_VIDEO_SIZE_BYTES,
    VIDEO_SAMPLE_FPS,
)
from shared.contracts.base import ContractBaseModel

REPO_ROOT = Path(__file__).resolve().parents[2]


class VisionConfig(ContractBaseModel):
    """Runtime configuration for image/video validation, forensics, and neural inference."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        populate_by_name=True,
        validate_assignment=True,
    )

    registry_path: Path = Field(
        default_factory=lambda: REPO_ROOT / "model_artifacts" / "registry.yaml"
    )
    manipulation_role: str = "vision_manipulation"
    deepfake_role: str = "vision_deepfake"
    face_detector_role: str = "vision_face_detector"

    max_image_bytes: int = Field(default=MAX_IMAGE_SIZE_BYTES, gt=0)
    min_image_dim: int = Field(default=16, ge=1)
    max_image_dim: int = Field(default=8192, ge=64)
    max_image_pixels: int = Field(default=25_000_000, ge=1024)

    max_video_bytes: int = Field(default=MAX_VIDEO_SIZE_BYTES, gt=0)
    max_video_duration_seconds: float = Field(default=float(MAX_VIDEO_DURATION_SECONDS), gt=0.0)
    video_sample_fps: float = Field(default=float(VIDEO_SAMPLE_FPS), gt=0.0)
    max_video_keyframes: int = Field(default=MAX_VIDEO_KEYFRAMES, ge=1, le=MAX_VIDEO_KEYFRAMES)
    max_frame_edge: int = Field(default=1024, ge=64, le=4096)
    max_total_grabs: int = Field(default=20_000, ge=1)
    ffprobe_timeout_seconds: int = Field(default=10, ge=1, le=60)

    ela_quality_factor: int = Field(default=90, ge=1, le=100)
    ela_scale_multiplier: float = Field(default=15.0, gt=0.0)

    face_crop_margin: float = Field(default=1.3, ge=1.0, le=3.0)
    face_score_threshold: float = Field(default=0.60, ge=0.0, le=1.0)
    max_faces_per_frame: int = Field(default=5, ge=1, le=20)

    video_aggregation: Literal["top_k_mean", "max_pool"] = "top_k_mean"
    top_k_frames: int = Field(default=3, ge=1, le=MAX_VIDEO_KEYFRAMES)
    frame_flag_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    decision_confidence_threshold: float = Field(default=0.50, ge=0.50, le=0.99)
    moderate_risk_threshold: float = Field(default=0.40, ge=0.0, le=1.0)
    high_risk_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    synthetic_suspected_threshold: float = Field(default=0.50, ge=0.0, le=1.0)

    manipulation_weight: float = Field(default=0.45, gt=0.0)
    deepfake_weight: float = Field(default=0.55, gt=0.0)

    batch_size: int = Field(default=8, ge=1, le=128)
    device: Literal["cpu", "cuda", "auto"] = "cpu"
