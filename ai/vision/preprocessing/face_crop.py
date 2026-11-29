"""Face bounding box representation and margin-expanded face cropping."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class FaceBox:
    """Detected face bounding box in image pixel coordinates."""

    x: int
    y: int
    width: int
    height: int
    score: float


def crop_face_with_margin(
    rgb_array: np.ndarray,
    box: FaceBox,
    *,
    margin: float = 1.3,
) -> np.ndarray:
    """Crop a square face region expanded by `margin` and clamped to image bounds."""
    img_h, img_w = rgb_array.shape[:2]
    center_x = box.x + (box.width / 2.0)
    center_y = box.y + (box.height / 2.0)
    side = max(float(box.width), float(box.height)) * margin

    x1 = max(0, int(round(center_x - side / 2.0)))
    y1 = max(0, int(round(center_y - side / 2.0)))
    x2 = min(img_w, int(round(center_x + side / 2.0)))
    y2 = min(img_h, int(round(center_y + side / 2.0)))

    if x2 <= x1:
        x1 = max(0, min(img_w - 1, box.x))
        x2 = min(img_w, x1 + max(1, box.width))
    if y2 <= y1:
        y1 = max(0, min(img_h - 1, box.y))
        y2 = min(img_h, y1 + max(1, box.height))

    return np.ascontiguousarray(rgb_array[y1:y2, x1:x2])
