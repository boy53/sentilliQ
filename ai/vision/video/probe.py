"""Video container validation and ffprobe/OpenCV metadata inspection."""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ai.vision.config import VisionConfig
from ai.vision.preprocessing.validation import (
    CorruptMediaError,
    MediaTooLargeError,
    SignatureMismatchError,
    UnsupportedFormatError,
    VideoDurationExceededError,
    detect_video_mime_from_bytes,
    normalize_declared_mime,
    read_header_bytes,
)
from shared.constants import ALLOWED_VIDEO_MIME_TYPES


@dataclass(frozen=True, slots=True)
class VideoMetadata:
    """Probed video stream parameters validated before frame extraction."""

    path: Path
    mime_type: str
    size_bytes: int
    duration_seconds: float
    width: int
    height: int
    fps: float
    codec_name: str | None = None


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
        raise CorruptMediaError(f"ffprobe timed out inspecting '{path.name}'.") from exc

    if proc.returncode != 0:
        raise CorruptMediaError(f"ffprobe failed to parse video '{path.name}'.")

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise CorruptMediaError(f"Invalid ffprobe output for '{path.name}'.") from exc

    streams = payload.get("streams") or []
    if not streams:
        raise CorruptMediaError(f"No video stream found in '{path.name}'.")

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
            raise CorruptMediaError(f"OpenCV could not open video '{path.name}'.")
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        duration = (frame_count / fps) if (fps > 0.0 and frame_count > 0.0) else 0.0
        return duration, width, height, fps, None
    finally:
        cap.release()


def validate_and_probe_video(
    path: Path,
    *,
    config: VisionConfig | None = None,
    declared_mime_type: str | None = None,
) -> VideoMetadata:
    """Validate video size, container signature, stream readability, and duration caps."""
    cfg = config or VisionConfig()
    resolved = Path(path)
    if not resolved.is_file():
        raise CorruptMediaError(f"Video file does not exist: '{resolved}'.")

    size_bytes = resolved.stat().st_size
    if size_bytes <= 0:
        raise CorruptMediaError("Video file must not be empty.")
    if size_bytes > cfg.max_video_bytes:
        raise MediaTooLargeError(
            f"Video size {size_bytes} bytes exceeds limit of {cfg.max_video_bytes} bytes."
        )

    header = read_header_bytes(resolved, 32)
    detected_mime = detect_video_mime_from_bytes(header)
    normalized_declared = normalize_declared_mime(declared_mime_type)

    if normalized_declared is not None:
        if normalized_declared not in ALLOWED_VIDEO_MIME_TYPES:
            raise UnsupportedFormatError(
                f"Unsupported declared video MIME type '{normalized_declared}'."
            )
        if detected_mime is None or detected_mime != normalized_declared:
            raise SignatureMismatchError(
                f"Video magic bytes ({detected_mime or 'unknown'}) do not match "
                f"declared MIME type '{normalized_declared}'."
            )

    if detected_mime is None or detected_mime not in ALLOWED_VIDEO_MIME_TYPES:
        raise UnsupportedFormatError("Unsupported or unrecognized video container signature.")

    probed = _probe_with_ffprobe(resolved, cfg.ffprobe_timeout_seconds)
    if probed is None:
        probed = _probe_with_opencv(resolved)
    elif probed[0] <= 0.0 or probed[1] <= 0 or probed[2] <= 0:
        # Fallback if container metadata omitted stream duration; inspect via OpenCV.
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
        raise CorruptMediaError(
            f"Video '{resolved.name}' has invalid stream dimensions or zero duration."
        )
    if duration_seconds > cfg.max_video_duration_seconds:
        raise VideoDurationExceededError(
            f"Video duration {duration_seconds:.2f}s exceeds limit of "
            f"{cfg.max_video_duration_seconds:.1f}s."
        )

    return VideoMetadata(
        path=resolved,
        mime_type=detected_mime,
        size_bytes=size_bytes,
        duration_seconds=round(duration_seconds, 3),
        width=width,
        height=height,
        fps=round(fps, 3) if fps > 0.0 else 0.0,
        codec_name=codec_name,
    )
