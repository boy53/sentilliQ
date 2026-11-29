"""Shared synthetic image, video, tiny ViT, and stub fixtures for ai/vision/tests."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ai.vision.models.model_card import VisionModelCard, VisionPolarity, VisionTask
from ai.vision.preprocessing.face_crop import FaceBox
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModelRuntime


def make_synthetic_image(
    path: Path,
    *,
    fmt: str = "JPEG",
    size: tuple[int, int] = (96, 96),
    exif_bytes: bytes | None = None,
) -> Path:
    """Create a synthetic RGB image file on disk for testing."""
    from PIL import Image

    w, h = size
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0] = np.linspace(20, 220, w, dtype=np.uint8)
    arr[:, :, 1] = np.linspace(30, 200, h, dtype=np.uint8)[:, None]
    arr[:, :, 2] = 140
    img = Image.fromarray(arr, mode="RGB")

    save_kwargs: dict[str, Any] = {}
    if exif_bytes is not None and fmt.upper() == "JPEG":
        save_kwargs["exif"] = exif_bytes
    if fmt.upper() == "JPEG":
        save_kwargs["quality"] = 92

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format=fmt, **save_kwargs)
    return path


def make_exif_gps_bytes(*, software: str = "Adobe Photoshop 25.0") -> bytes:
    """Create valid Pillow 13 EXIF + GPS sub-IFD bytes pointing near Geneva."""
    from PIL import Image

    img = Image.new("RGB", (64, 64), (100, 140, 180))
    exif = img.getexif()
    exif[0x010F] = "Canon"
    exif[0x0110] = "EOS R5"
    exif[0x0131] = software
    exif.get_ifd(0x8769)[0x9003] = "2026:11:27 10:15:30"
    exif.get_ifd(0x8825).update(
        {
            1: "N",
            2: (46.0, 12.0, 15.84),
            3: "E",
            4: (6.0, 8.0, 35.52),
            5: b"\x00",
            6: 375.0,
        }
    )
    return exif.tobytes()


def make_synthetic_mp4(
    path: Path,
    *,
    num_frames: int = 12,
    fps: float = 4.0,
    size: tuple[int, int] = (64, 64),
) -> Path:
    """Write a small synthetic MP4 video clip using OpenCV VideoWriter."""
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, size)
    w, h = size
    try:
        for idx in range(num_frames):
            frame = np.full((h, w, 3), (idx * 17) % 255, dtype=np.uint8)
            frame[:, :, 1] = 120
            writer.write(frame)
    finally:
        writer.release()
    return path


def build_tiny_hf_vit_dir(
    target_dir: Path,
    *,
    task: VisionTask = "manipulation",
    labels: list[str] | None = None,
    label_polarity: dict[str, VisionPolarity] | None = None,
    temperature: float = 1.0,
) -> Path:
    """Build a RANDOMLY INITIALIZED tiny local HF ViT (TEST-ONLY — NEVER REGISTERED)."""
    import torch
    from transformers import ViTConfig, ViTForImageClassification, ViTImageProcessor

    resolved_labels = labels or (
        ["authentic", "manipulated"] if task == "manipulation" else ["authentic", "deepfake"]
    )
    if label_polarity is None:
        pos = "manipulated" if task == "manipulation" else "deepfake"
        label_polarity = {"authentic": "authentic", pos: pos}

    id2label = {idx: lbl for idx, lbl in enumerate(resolved_labels)}
    label2id = {lbl: idx for idx, lbl in enumerate(resolved_labels)}

    cfg = ViTConfig(
        image_size=32,
        patch_size=8,
        num_channels=3,
        hidden_size=16,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=32,
        num_labels=len(resolved_labels),
        id2label=id2label,
        label2id=label2id,
    )
    torch.manual_seed(0)
    model = ViTForImageClassification(cfg)
    processor = ViTImageProcessor(size={"height": 32, "width": 32})

    target_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(target_dir))
    processor.save_pretrained(str(target_dir))

    card = VisionModelCard(
        model_id="test-tiny-vision-random",
        version="0.0.1",
        task=task,
        architecture="hf_vit",
        base_model="test-tiny-vit",
        is_task_finetuned=True,
        labels=resolved_labels,
        label_polarity=label_polarity,
        input_size=32,
        temperature=temperature,
        calibrated=False,
        is_baseline=True,
        training_datasets=["synthetic-test-fixture"],
        created_at=datetime.now(UTC),
    )
    card.save(target_dir)
    return target_dir


class StubVisionClassifier:
    """Deterministic VisionClassifierProtocol double for unit testing."""

    def __init__(
        self,
        card: VisionModelCard,
        *,
        fixed_probs: list[float] | None = None,
        probs_per_call: list[list[float]] | None = None,
        raise_exc: Exception | None = None,
    ) -> None:
        self._card = card
        self._fixed_probs = fixed_probs or [1.0 / len(card.labels)] * len(card.labels)
        self._probs_per_call = probs_per_call
        self._raise_exc = raise_exc
        self.call_batches: list[int] = []
        self._metadata = ModelMetadata(
            model_id=card.model_id,
            model_version=card.version,
            runtime=ModelRuntime.PYTORCH,
            calibrated=card.calibrated,
            is_baseline=card.is_baseline,
        )

    @property
    def card(self) -> VisionModelCard:
        return self._card

    @property
    def metadata(self) -> ModelMetadata:
        return self._metadata

    def predict_proba(self, rgb_images: Sequence[np.ndarray]) -> list[list[float]]:
        self.call_batches.append(len(rgb_images))
        if self._raise_exc is not None:
            raise self._raise_exc
        if self._probs_per_call is not None:
            return [
                self._probs_per_call[idx % len(self._probs_per_call)]
                for idx in range(len(rgb_images))
            ]
        return [list(self._fixed_probs) for _ in rgb_images]


class StubFaceDetector:
    """Deterministic FaceDetectorProtocol double."""

    def __init__(self, boxes: list[FaceBox] | None = None) -> None:
        self._boxes = boxes if boxes is not None else []
        self._metadata = ModelMetadata(
            model_id="stub-face-detector",
            model_version="1.0.0",
            runtime=ModelRuntime.ONNX,
            is_baseline=True,
        )

    @property
    def metadata(self) -> ModelMetadata:
        return self._metadata

    def detect(self, rgb_array: np.ndarray) -> list[FaceBox]:
        return list(self._boxes)


@pytest.fixture()
def tiny_vision_classifier_factory(tmp_path: Path) -> Callable[..., Path]:
    """Factory creating isolated tiny local ViT artifacts inside tmp_path."""
    counter = 0

    def _factory(**kwargs: Any) -> Path:
        nonlocal counter
        counter += 1
        return build_tiny_hf_vit_dir(tmp_path / f"tiny_vision_{counter}", **kwargs)

    return _factory
