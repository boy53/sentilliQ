"""Unit tests for video validation, ffprobe/OpenCV probing, and streaming frame extraction."""

from collections.abc import Generator
from pathlib import Path

import pytest

from ai.vision.config import VisionConfig
from ai.vision.preprocessing.validation import (
    CorruptMediaError,
    MediaTooLargeError,
    SignatureMismatchError,
    VideoDurationExceededError,
)
from ai.vision.tests.conftest import make_synthetic_mp4
from ai.vision.video.extractor import extract_video_keyframes, iter_sampled_video_frames
from ai.vision.video.probe import validate_and_probe_video


def test_video_probe_and_streaming_keyframe_extraction(tmp_path: Path) -> None:
    """Valid MP4 probes cleanly, streams keyframes at 1 fps, and downscales large edges."""
    mp4_path = make_synthetic_mp4(
        tmp_path / "clip.mp4",
        num_frames=16,
        fps=4.0,
        size=(160, 120),
    )
    cfg = VisionConfig(video_sample_fps=1.0, max_video_keyframes=30, max_frame_edge=80)

    meta = validate_and_probe_video(mp4_path, config=cfg, declared_mime_type="video/mp4")
    assert meta.mime_type == "video/mp4"
    assert meta.duration_seconds == pytest.approx(4.0, abs=0.4)

    gen = iter_sampled_video_frames(mp4_path, config=cfg)
    assert isinstance(gen, Generator)
    streamed = list(gen)
    assert 3 <= len(streamed) <= 5
    for frame in streamed:
        assert max(frame.width, frame.height) <= 80
        assert frame.rgb_array.shape == (frame.height, frame.width, 3)

    result = extract_video_keyframes(mp4_path, config=cfg)
    assert len(result.frames) == len(streamed)


def test_video_probe_works_with_opencv_fallback_when_ffprobe_absent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When ffprobe is missing on PATH, OpenCV fallback probes stream metadata cleanly."""
    mp4_path = make_synthetic_mp4(tmp_path / "fallback.mp4", num_frames=12, fps=4.0)
    monkeypatch.setattr("shutil.which", lambda _cmd: None)

    meta = validate_and_probe_video(mp4_path)
    assert meta.width == 64
    assert meta.height == 64
    assert meta.duration_seconds > 2.0


def test_video_validation_rejects_oversize_over_duration_mismatch_and_corrupt(
    tmp_path: Path,
) -> None:
    """Video checks enforce byte limit, duration limit, magic bytes, and corrupt stream errors."""
    mp4_path = make_synthetic_mp4(tmp_path / "clip.mp4", num_frames=16, fps=4.0)

    with pytest.raises(MediaTooLargeError):
        validate_and_probe_video(mp4_path, config=VisionConfig(max_video_bytes=128))

    with pytest.raises(VideoDurationExceededError):
        validate_and_probe_video(mp4_path, config=VisionConfig(max_video_duration_seconds=2.0))

    with pytest.raises(SignatureMismatchError):
        validate_and_probe_video(mp4_path, declared_mime_type="video/webm")

    corrupt_mp4 = tmp_path / "corrupt.mp4"
    corrupt_mp4.write_bytes(b"\x00\x00\x00\x1cftypisom" + b"\x00" * 64)
    with pytest.raises(CorruptMediaError):
        validate_and_probe_video(corrupt_mp4)


def test_video_default_duration_limit_and_adaptive_sampling(tmp_path: Path) -> None:
    """Default duration cap supports up to 300s and adaptive sampling spans long clips."""
    assert VisionConfig().max_video_duration_seconds == 300.0

    mp4_path = make_synthetic_mp4(tmp_path / "span.mp4", num_frames=24, fps=4.0)
    cfg = VisionConfig(video_sample_fps=1.0, max_video_keyframes=3)
    result = extract_video_keyframes(mp4_path, config=cfg)

    assert len(result.frames) <= 3
    assert len(result.frames) >= 2
    assert result.frames[-1].timestamp_seconds > 2.5
