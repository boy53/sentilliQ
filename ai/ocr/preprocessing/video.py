"""Streaming video validation and 1 fps keyframe extraction for OCR."""

import json
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ai.ocr.config import OCRConfig
from ai.ocr.preprocessing.validation import (
    OCRCorruptMediaError,
    OCRMediaTooLargeError,
    OCRSignatureMismatchError,
    OCRUnsupportedFormatError,
    OCRVideoDurationExceededError,
    detect_video_mime_from_bytes,
    normalize_declared_mime,
    read_header_bytes,
)
from shared.constants import ALLOWED_VIDEO_MIME_TYPES
from shared.interfaces.vision_service import SampledFrame


@dataclass(frozen=True, slots=True)
class OCRVideoMetadata:
    """Validated video container metadata before OCR keyframe streaming."""

    path: Path
    mime_type: str
    size_bytes: int
    duration_seconds: float
    width: int
    height: int
    fps: float
    codec_name: str | None = None


@dataclass(slots=True)
class OCRFrameExtractionResult:
    """Extracted video keyframes plus probe metadata and corrupt-frame warnings."""

    frames: list[SampledFrame]
    video_meta: OCRVideoMetadata
    skipped_corrupt_frames: int = 0
    warnings: list[str] = field(default_factory=list)


def _probe_with_ffprobe(
    path: Path,
    timeout_seconds: int,
) -> tuple[float, int, int, float, str | None] | None:
    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin is None:
        return None

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,avg_frame_rate,duration,codec_name:format=duration",
        "-of",
        "json",
        str(path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OCRCorruptMediaError(f"ffprobe timed out inspecting '{path.name}'.") from exc

    if proc.returncode != 0:
        raise OCRCorruptMediaError(f"ffprobe failed to parse video '{path.name}'.")

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise OCRCorruptMediaError(f"Invalid ffprobe output for '{path.name}'.") from exc

    streams = payload.get("streams") or []
    if not streams:
        raise OCRCorruptMediaError(f"No video stream found in '{path.name}'.")

    stream = streams[0]
    width = int(stream.get("width") or 0)
    height = int(stream.get("height") or 0)
    codec_name = stream.get("codec_name")

    raw_dur = stream.get("duration") or (payload.get("format") or {}).get("duration")
    duration = float(raw_dur) if raw_dur is not None else 0.0

    fps_raw = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1"
    fps = 0.0
    if isinstance(fps_raw, str) and "/" in fps_raw:
        num_s, den_s = fps_raw.split("/", 1)
        if float(den_s) > 0:
            fps = float(num_s) / float(den_s)
    elif fps_raw:
        fps = float(fps_raw)

    return duration, width, height, fps, str(codec_name) if codec_name else None


def _probe_with_opencv(path: Path) -> tuple[float, int, int, float, str | None]:
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise OCRCorruptMediaError(f"OpenCV could not open video '{path.name}'.")
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        duration = (frame_count / fps) if (fps > 0.0 and frame_count > 0.0) else 0.0
        return duration, width, height, fps, None
    finally:
        cap.release()


def validate_and_probe_ocr_video(
    path: Path,
    *,
    config: OCRConfig | None = None,
    declared_mime_type: str | None = None,
) -> OCRVideoMetadata:
    """Validate video byte size, magic bytes, stream readability, and duration caps."""
    cfg = config or OCRConfig()
    resolved = Path(path)
    if not resolved.is_file():
        raise OCRCorruptMediaError(f"Video file does not exist: '{resolved}'.")

    size_bytes = resolved.stat().st_size
    if size_bytes <= 0:
        raise OCRCorruptMediaError("Video file must not be empty.")
    if size_bytes > cfg.max_video_bytes:
        raise OCRMediaTooLargeError(
            f"Video size {size_bytes} bytes exceeds limit of {cfg.max_video_bytes} bytes."
        )

    header = read_header_bytes(resolved, 32)
    detected_mime = detect_video_mime_from_bytes(header)
    normalized_declared = normalize_declared_mime(declared_mime_type)

    if normalized_declared is not None:
        if normalized_declared not in ALLOWED_VIDEO_MIME_TYPES:
            raise OCRUnsupportedFormatError(
                f"Unsupported declared video MIME type '{normalized_declared}'."
            )
        if detected_mime is None or detected_mime != normalized_declared:
            raise OCRSignatureMismatchError(
                f"Video magic bytes ({detected_mime or 'unknown'}) do not match "
                f"declared MIME type '{normalized_declared}'."
            )

    if detected_mime is None or detected_mime not in ALLOWED_VIDEO_MIME_TYPES:
        raise OCRUnsupportedFormatError("Unsupported or unrecognized video container signature.")

    probed = _probe_with_ffprobe(resolved, cfg.ffprobe_timeout_seconds)
    if probed is None:
        probed = _probe_with_opencv(resolved)
    elif probed[0] <= 0.0 or probed[1] <= 0 or probed[2] <= 0:
        cv_dur, cv_w, cv_h, cv_fps, cv_codec = _probe_with_opencv(resolved)
        probed = (
            probed[0] if probed[0] > 0.0 else cv_dur,
            probed[1] if probed[1] > 0 else cv_w,
            probed[2] if probed[2] > 0 else cv_h,
            probed[3] if probed[3] > 0.0 else cv_fps,
            probed[4] or cv_codec,
        )

    duration_seconds, width, height, fps, codec_name = probed
    if width <= 0 or height <= 0 or duration_seconds <= 0.0:
        raise OCRCorruptMediaError(
            f"Video '{resolved.name}' has invalid stream dimensions or zero duration."
        )
    if duration_seconds > cfg.max_video_duration_seconds:
        raise OCRVideoDurationExceededError(
            f"Video duration {duration_seconds:.2f}s exceeds limit of "
            f"{cfg.max_video_duration_seconds:.1f}s."
        )

    return OCRVideoMetadata(
        path=resolved,
        mime_type=detected_mime,
        size_bytes=size_bytes,
        duration_seconds=round(duration_seconds, 3),
        width=width,
        height=height,
        fps=round(fps, 3) if fps > 0.0 else 0.0,
        codec_name=codec_name,
    )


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


def iter_ocr_video_frames(
    path: Path,
    *,
    config: OCRConfig | None = None,
    declared_mime_type: str | None = None,
    video_meta: OCRVideoMetadata | None = None,
    counters: dict[str, int] | None = None,
) -> Iterator[SampledFrame]:
    """Stream keyframes via OpenCV grab/retrieve without loading the full video into RAM."""
    import cv2

    cfg = config or OCRConfig()
    meta = video_meta or validate_and_probe_ocr_video(
        path,
        config=cfg,
        declared_mime_type=declared_mime_type,
    )

    cap = cv2.VideoCapture(str(meta.path))
    if not cap.isOpened():
        cap.release()
        raise OCRCorruptMediaError(f"Failed to open video stream '{meta.path.name}'.")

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
            if not cap.grab():
                break

            timestamp_sec = grab_index / effective_fps
            if timestamp_sec + 1e-6 >= next_target_sec:
                ok, bgr_frame = cap.retrieve()
                if not ok or bgr_frame is None or bgr_frame.size == 0:
                    skipped_corrupt += 1
                else:
                    rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
                    bounded = _downscale_rgb_if_needed(rgb_frame, max_edge=cfg.max_canvas_edge)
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


def extract_ocr_video_keyframes(
    path: Path,
    *,
    config: OCRConfig | None = None,
    declared_mime_type: str | None = None,
) -> OCRFrameExtractionResult:
    """Validate and extract bounded keyframes from a video stream for OCR."""
    cfg = config or OCRConfig()
    meta = validate_and_probe_ocr_video(
        path,
        config=cfg,
        declared_mime_type=declared_mime_type,
    )
    counters: dict[str, int] = {"skipped_corrupt_frames": 0, "grabs": 0}
    frames = list(
        iter_ocr_video_frames(
            path,
            config=cfg,
            declared_mime_type=declared_mime_type,
            video_meta=meta,
            counters=counters,
        )
    )
    if not frames:
        raise OCRCorruptMediaError(f"Zero decodable keyframes extracted from '{meta.path.name}'.")

    warnings: list[str] = []
    if counters["skipped_corrupt_frames"] > 0:
        warnings.append(
            f"Skipped {counters['skipped_corrupt_frames']} corrupt video frame(s) during decode."
        )
    if counters["grabs"] >= cfg.max_total_grabs:
        warnings.append(f"Reached max_total_grabs={cfg.max_total_grabs} resource cap.")

    return OCRFrameExtractionResult(
        frames=frames,
        video_meta=meta,
        skipped_corrupt_frames=counters["skipped_corrupt_frames"],
        warnings=warnings,
    )
