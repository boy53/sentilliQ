"""Tests for optional video audio transcription with graceful degradation."""

from __future__ import annotations

from pathlib import Path

from ai.audio.transcription import (
    AudioTranscriptionResult,
    is_predictive,
    transcribe_video_audio,
)
from shared.contracts.enums import ModuleStatus


def test_disabled_setting_reports_insufficient_input(tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    result = transcribe_video_audio(video, enabled=False)
    assert result.status == ModuleStatus.INSUFFICIENT_INPUT
    assert result.text is None
    assert is_predictive(result) is False


def test_missing_video_file_reports_missing_results(tmp_path: Path) -> None:
    result = transcribe_video_audio(tmp_path / "absent.mp4")
    assert result.status == ModuleStatus.MISSING_RESULTS
    assert is_predictive(result) is False


def test_failure_result_is_never_predictive() -> None:
    failed = AudioTranscriptionResult(
        status=ModuleStatus.FAILURE,
        text=None,
        summary="boom",
    )
    unavailable = AudioTranscriptionResult(
        status=ModuleStatus.UNAVAILABLE_MODEL,
        text=None,
        summary="no engine",
    )
    assert is_predictive(failed) is False
    assert is_predictive(unavailable) is False
    predictive = AudioTranscriptionResult(
        status=ModuleStatus.SUCCESS,
        text="the bridge reopened after the flood",
        summary="ok",
    )
    assert is_predictive(predictive) is True
    empty = AudioTranscriptionResult(
        status=ModuleStatus.SUCCESS,
        text="",
        summary="empty",
    )
    assert is_predictive(empty) is False


def test_transcribe_degrades_cleanly_without_ffmpeg_or_engine(tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    result = transcribe_video_audio(
        video,
        download_root=tmp_path / "whisper",
        timeout_seconds=5.0,
    )
    assert result.status in {
        ModuleStatus.UNAVAILABLE_MODEL,
        ModuleStatus.MISSING_RESULTS,
        ModuleStatus.FAILURE,
    }
    assert result.text is None
    assert result.summary
    assert is_predictive(result) is False
