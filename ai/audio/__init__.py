"""Optional speech-to-text support for uploaded video clips."""

from ai.audio.transcription import (
    AudioTranscriptionResult,
    transcribe_video_audio,
)

__all__ = ["AudioTranscriptionResult", "transcribe_video_audio"]
