"""Shared synthetic media builders and deterministic EasyOCR/engine stubs."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ai.ocr.engines.base import RawTextBox
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModelRuntime


def make_synthetic_image(
    path: Path,
    *,
    fmt: str = "JPEG",
    size: tuple[int, int] = (320, 160),
    background: tuple[int, int, int] = (240, 240, 240),
    text_lines: Sequence[str] = (),
    text_color: tuple[int, int, int] = (15, 15, 15),
    blur_radius: float = 0.0,
    exif_orientation: int | None = None,
) -> Path:
    """Create a synthetic image, meme, dark-mode screenshot, or blank photo."""
    from PIL import Image, ImageDraw, ImageFilter

    img = Image.new("RGB", size, background)
    if text_lines:
        draw = ImageDraw.Draw(img)
        y = 16
        for line in text_lines:
            draw.text((16, y), line, fill=text_color)
            y += 22

    if blur_radius > 0.0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    save_kwargs: dict[str, Any] = {}
    if fmt.upper() == "JPEG":
        save_kwargs["quality"] = 92
        if exif_orientation is not None:
            exif = img.getexif()
            exif[0x0112] = exif_orientation
            save_kwargs["exif"] = exif.tobytes()

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format=fmt, **save_kwargs)
    return path


def make_synthetic_mp4(
    path: Path,
    *,
    num_frames: int = 12,
    fps: float = 4.0,
    size: tuple[int, int] = (128, 96),
) -> Path:
    """Write a small synthetic MP4 video clip using OpenCV VideoWriter."""
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, size)
    w, h = size
    try:
        for idx in range(num_frames):
            frame = np.full((h, w, 3), (idx * 21) % 255, dtype=np.uint8)
            frame[:, :, 1] = 140
            writer.write(frame)
    finally:
        writer.release()
    return path


class FakeEasyOCRReader:
    """Deterministic EasyOCR.Reader duck-type returning polygon tuples."""

    def __init__(
        self,
        detections: Sequence[tuple[list[list[float]], str, float]],
    ) -> None:
        self._detections = list(detections)
        self.calls: int = 0
        self.last_decoder: str | None = None

    def readtext(
        self,
        image: np.ndarray,
        *,
        detail: int = 1,
        paragraph: bool = False,
        decoder: str = "greedy",
    ) -> list[tuple[list[list[float]], str, float]]:
        del image, detail, paragraph
        self.calls += 1
        self.last_decoder = decoder
        return list(self._detections)


class FakeOCREngine:
    """Sequence-driven or callable fake implementing OCREngineProtocol."""

    def __init__(
        self,
        responses: Sequence[list[RawTextBox]] | Callable[[int, np.ndarray], list[RawTextBox]],
        *,
        languages: tuple[str, ...] = ("en",),
        model_id: str = "fake-easyocr-en",
    ) -> None:
        self._responses = responses
        self._languages = languages
        self._call_index = 0
        self.seen_shapes: list[tuple[int, ...]] = []
        self._metadata = ModelMetadata(
            model_id=model_id,
            model_version="1.7.2",
            runtime=ModelRuntime.EASYOCR,
            calibrated=False,
            is_baseline=True,
        )

    @property
    def languages(self) -> tuple[str, ...]:
        return self._languages

    @property
    def metadata(self) -> ModelMetadata:
        return self._metadata

    def detect_and_recognize(self, rgb_image: np.ndarray) -> list[RawTextBox]:
        self.seen_shapes.append(tuple(rgb_image.shape))
        idx = self._call_index
        self._call_index += 1
        if callable(self._responses):
            return self._responses(idx, rgb_image)
        if idx < len(self._responses):
            return list(self._responses[idx])
        return list(self._responses[-1]) if self._responses else []
