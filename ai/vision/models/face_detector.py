"""YuNet ONNX face detector wrapper using OpenCV FaceDetectorYN."""

from pathlib import Path
from typing import Any, Protocol

import numpy as np

from ai.base.registry import ModelRegistry, RegistryEntry, sha256_file
from ai.vision.config import VisionConfig
from ai.vision.models.errors import VisionIntegrityError, VisionModelUnavailableError
from ai.vision.preprocessing.face_crop import FaceBox
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModelRuntime


class FaceDetectorProtocol(Protocol):
    """Protocol implemented by face detectors and deterministic test stubs."""

    @property
    def metadata(self) -> ModelMetadata:
        """Return detector provenance metadata."""

    def detect(self, rgb_array: np.ndarray) -> list[FaceBox]:
        """Detect up to max_faces_per_frame faces sorted by descending prominence."""


class YuNetFaceDetector:
    """Face detector backed by OpenCV FaceDetectorYN (YuNet ONNX)."""

    def __init__(
        self,
        onnx_path: Path,
        *,
        score_threshold: float = 0.60,
        nms_threshold: float = 0.30,
        max_faces: int = 5,
        expected_sha256: str | None = None,
        registry_entry: RegistryEntry | None = None,
    ) -> None:
        resolved = Path(onnx_path).resolve()
        if not resolved.is_file():
            raise VisionModelUnavailableError(f"YuNet ONNX file not found: '{resolved}'.")

        computed_sha = sha256_file(resolved)
        target_sha = expected_sha256 or (
            registry_entry.weights_sha256 if registry_entry is not None else None
        )
        if target_sha is not None and computed_sha != target_sha:
            raise VisionIntegrityError(
                f"SHA-256 verification failed for YuNet ONNX file '{resolved}'."
            )

        import cv2

        self._detector: Any = cv2.FaceDetectorYN.create(
            str(resolved),
            "",
            (320, 320),
            score_threshold,
            nms_threshold,
            5000,
        )
        self._max_faces = max_faces
        self._metadata = ModelMetadata(
            model_id=(
                registry_entry.model_id if registry_entry is not None else "yunet-face-detector"
            ),
            model_version=registry_entry.version if registry_entry is not None else "2023mar",
            runtime=ModelRuntime.ONNX,
            weights_sha256=computed_sha,
            calibrated=False,
            is_baseline=True,
        )

    @property
    def metadata(self) -> ModelMetadata:
        return self._metadata

    def detect(self, rgb_array: np.ndarray) -> list[FaceBox]:
        """Detect faces in an RGB uint8 image and return clamped FaceBox instances."""
        import cv2

        height, width = rgb_array.shape[:2]
        if height <= 0 or width <= 0:
            return []

        bgr = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)
        self._detector.setInputSize((int(width), int(height)))
        _, raw_faces = self._detector.detect(bgr)
        if raw_faces is None or len(raw_faces) == 0:
            return []

        boxes: list[FaceBox] = []
        for row in raw_faces:
            x = max(0, int(round(float(row[0]))))
            y = max(0, int(round(float(row[1]))))
            w = max(1, min(width - x, int(round(float(row[2])))))
            h = max(1, min(height - y, int(round(float(row[3])))))
            score = float(row[14]) if len(row) > 14 else 1.0
            if w > 0 and h > 0:
                boxes.append(FaceBox(x=x, y=y, width=w, height=h, score=score))

        boxes.sort(key=lambda b: (b.width * b.height, b.score), reverse=True)
        return boxes[: self._max_faces]


def _resolve_onnx_path(candidate: Path) -> Path:
    if candidate.is_file():
        return candidate
    if candidate.is_dir():
        for name in ("face_detection_yunet_2023mar.onnx", "model.onnx"):
            sub = candidate / name
            if sub.is_file():
                return sub
    return candidate


def load_face_detector_from_registry(
    registry: ModelRegistry,
    config: VisionConfig,
) -> FaceDetectorProtocol | None:
    """Load the registered YuNet face detector, or return None if unregistered."""
    entry = registry.get(config.face_detector_role)
    if entry is None:
        return None
    resolved = _resolve_onnx_path(registry.resolve_path(entry))
    return YuNetFaceDetector(
        resolved,
        score_threshold=config.face_score_threshold,
        max_faces=config.max_faces_per_frame,
        expected_sha256=entry.weights_sha256,
        registry_entry=entry,
    )
