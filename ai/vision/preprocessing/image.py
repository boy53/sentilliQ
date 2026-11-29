"""Image decoding and normalized tensor batch preprocessing."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ai.vision.config import VisionConfig
from ai.vision.preprocessing.validation import validate_image_file


def load_rgb_image(
    path: Path,
    *,
    config: VisionConfig | None = None,
    declared_mime_type: str | None = None,
) -> np.ndarray:
    """Validate and decode an image file into an EXIF-oriented RGB uint8 NumPy array."""
    from PIL import Image, ImageOps

    validate_image_file(path, config=config, declared_mime_type=declared_mime_type)
    with Image.open(path) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        return np.asarray(oriented, dtype=np.uint8)


def preprocess_rgb_batch(
    images: Sequence[np.ndarray],
    *,
    input_size: int = 224,
    mean: tuple[float, float, float] = (0.485, 0.456, 0.406),
    std: tuple[float, float, float] = (0.229, 0.224, 0.225),
) -> Any:
    """Resize and normalize RGB uint8 arrays into a float32 torch.Tensor (N, 3, H, W)."""
    import torch
    from PIL import Image

    if not images:
        return torch.empty((0, 3, input_size, input_size), dtype=torch.float32)

    mean_arr = np.asarray(mean, dtype=np.float32).reshape(1, 1, 3)
    std_arr = np.asarray(std, dtype=np.float32).reshape(1, 1, 3)

    batch_arrays: list[np.ndarray] = []
    for rgb in images:
        pil_img = Image.fromarray(rgb, mode="RGB")
        resized = pil_img.resize((input_size, input_size), resample=Image.Resampling.BILINEAR)
        arr = np.asarray(resized, dtype=np.float32) / 255.0
        normalized = (arr - mean_arr) / std_arr
        batch_arrays.append(np.transpose(normalized, (2, 0, 1)))

    stacked = np.stack(batch_arrays, axis=0)
    return torch.from_numpy(stacked).to(dtype=torch.float32)
