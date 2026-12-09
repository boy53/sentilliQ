"""Streaming, resource-bounded video keyframe extractor using grab/retrieve."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ai.vision.config import VisionConfig
from ai.vision.preprocessing.validation import CorruptMediaError
from ai.vision.video.probe import VideoMetadata, validate_and_probe_video
from shared.interfaces.vision_service import SampledFrame


@dataclass(slots=True)
class FrameExtractionResult:
    """Extracted video keyframes plus probe metadata and corrupt-frame diagnostics."""

    frames: list[SampledFrame]
    video_meta: VideoMetadata
    skipped_corrupt_frames: int = 0
    warnings: list[str] = field(default_factory=list)


def _downscale_rgb_if_needed(rgb_frame: object, *, max_edge: int) -> object:
    import cv2

    height, width = rgb_frame.shape[:2]  # type: ignore[attr-defined]
    longest = max(height, width)
    if longest <= max_edge:
        return rgb_frame
    scale = max_edge / float(longest)
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    return cv2.resize(rgb_frame, (new_w, new_h), interpolation=cv2.INTER_AREA)  # type: ignore[arg-type]


def iter_sampled_video_frames(
    path: Path,
    *,
    config: VisionConfig | None = None,
    declared_mime_type: str | None = None,
    video_meta: VideoMetadata | None = None,
    counters: dict[str, int] | None = None,
) -> Iterator[SampledFrame]:
    """Stream keyframes via OpenCV grab/retrieve without loading the full video into RAM."""
    import cv2

    cfg = config or VisionConfig()
    meta = video_meta or validate_and_probe_video(
        path,
        config=cfg,
        declared_mime_type=declared_mime_type,
    )

    cap = cv2.VideoCapture(str(meta.path))
    if not cap.isOpened():
        cap.release()
        raise CorruptMediaError(f"Failed to open video stream '{meta.path.name}'.")

    effective_fps = meta.fps if meta.fps > 0.0 else float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    if effective_fps <= 0.0:
        effective_fps = 25.0

    base_interval_sec = 1.0 / cfg.video_sample_fps
    adaptive_interval_sec = (
        meta.duration_seconds / float(cfg.max_video_keyframes)
        if meta.duration_seconds > 0.0 and cfg.max_video_keyframes > 0
        else base_interval_sec
    )
    sample_interval_sec = max(base_interval_sec, adaptive_interval_sec)
    next_target_sec = 0.0
    grab_index = 0
    yielded_count = 0
    skipped_corrupt = 0

    try:
        while yielded_count < cfg.max_video_keyframes and grab_index < cfg.max_total_grabs:
            grabbed = cap.grab()
            if not grabbed:
                break

            timestamp_sec = grab_index / effective_fps
            if timestamp_sec + 1e-6 >= next_target_sec:
                ok, bgr_frame = cap.retrieve()
                if not ok or bgr_frame is None or bgr_frame.size == 0:
                    skipped_corrupt += 1
                else:
                    rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
                    bounded = _downscale_rgb_if_needed(rgb_frame, max_edge=cfg.max_frame_edge)
                    h, w = bounded.shape[:2]  # type: ignore[attr-defined]
                    yield SampledFrame(
                        frame_index=grab_index,
                        timestamp_seconds=round(timestamp_sec, 3),
                        rgb_array=bounded,
                        width=int(w),
                        height=int(h),
                    )
                    yielded_count += 1
                next_target_sec += sample_interval_sec

            grab_index += 1
    finally:
        cap.release()
        if counters is not None:
            counters["skipped_corrupt_frames"] = skipped_corrupt
            counters["grabs"] = grab_index


def extract_video_keyframes(
    path: Path,
    *,
    config: VisionConfig | None = None,
    declared_mime_type: str | None = None,
) -> FrameExtractionResult:
    """Validate and extract bounded keyframes from a video stream."""
    cfg = config or VisionConfig()
    meta = validate_and_probe_video(
        path,
        config=cfg,
        declared_mime_type=declared_mime_type,
    )
    counters: dict[str, int] = {"skipped_corrupt_frames": 0, "grabs": 0}
    frames = list(
        iter_sampled_video_frames(
            path,
            config=cfg,
            declared_mime_type=declared_mime_type,
            video_meta=meta,
            counters=counters,
        )
    )
    if not frames:
        raise CorruptMediaError(f"Zero decodable keyframes extracted from '{meta.path.name}'.")

    warnings: list[str] = []
    if counters["skipped_corrupt_frames"] > 0:
        warnings.append(
            f"Skipped {counters['skipped_corrupt_frames']} corrupt video frame(s) during decode."
        )
    if counters["grabs"] >= cfg.max_total_grabs:
        warnings.append(f"Reached max_total_grabs={cfg.max_total_grabs} resource cap.")

    return FrameExtractionResult(
        frames=frames,
        video_meta=meta,
        skipped_corrupt_frames=counters["skipped_corrupt_frames"],
        warnings=warnings,
    )
