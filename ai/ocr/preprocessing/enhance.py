"""Modality-aware OCR image enhancement, quality assessment, and coordinate mapping."""

from dataclasses import dataclass

import numpy as np

from ai.ocr.config import OCRConfig
from shared.contracts.enums import InputType
from shared.contracts.ocr import BoundingBox


@dataclass(frozen=True, slots=True)
class ImageQualityMetrics:
    """Image resolution, sharpness, contrast, luminance, and scaling telemetry."""

    width: int
    height: int
    sharpness_laplacian_var: float
    contrast_std: float
    mean_luminance: float
    is_blurry: bool
    is_low_contrast: bool
    is_dark_mode: bool
    scale_x: float
    scale_y: float


@dataclass(frozen=True, slots=True)
class PreprocessedFrame:
    """Enhanced RGB image ready for EasyOCR alongside coordinate back-projection scales."""

    rgb_array: np.ndarray
    original_width: int
    original_height: int
    scale_x: float
    scale_y: float
    quality: ImageQualityMetrics
    warnings: list[str]


def _apply_lab_clahe(rgb_array: np.ndarray, *, clip_limit: float = 2.0) -> np.ndarray:
    import cv2

    lab = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8))
    enhanced_l = clahe.apply(l_channel)
    merged = cv2.merge((enhanced_l, a_channel, b_channel))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)


def _apply_unsharp_mask(rgb_array: np.ndarray) -> np.ndarray:
    import cv2

    blurred = cv2.GaussianBlur(rgb_array, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(rgb_array, 1.4, blurred, -0.4, 0)


def preprocess_frame_for_ocr(
    rgb_array: np.ndarray,
    *,
    input_type: InputType = InputType.IMAGE,
    config: OCRConfig | None = None,
) -> PreprocessedFrame:
    """Inspect image quality, rescale safely, and enhance glyphs for EasyOCR."""
    import cv2

    cfg = config or OCRConfig()
    if rgb_array.ndim != 3 or rgb_array.shape[2] != 3:
        raise ValueError("Expected RGB image array with shape (H, W, 3).")

    orig_h, orig_w = int(rgb_array.shape[0]), int(rgb_array.shape[1])
    if orig_h <= 0 or orig_w <= 0:
        raise ValueError("Image array dimensions must be positive.")

    work = np.ascontiguousarray(rgb_array, dtype=np.uint8)
    gray = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(gray.std())
    luminance = float(gray.mean())

    is_blurry = sharpness < cfg.low_sharpness_threshold
    is_low_contrast = contrast < cfg.low_contrast_threshold
    is_dark_mode = luminance < cfg.dark_mode_luminance_threshold

    warnings: list[str] = []
    longest = max(orig_h, orig_w)
    if longest > cfg.max_canvas_edge:
        factor = cfg.max_canvas_edge / float(longest)
        new_w = max(1, int(round(orig_w * factor)))
        new_h = max(1, int(round(orig_h * factor)))
        work = cv2.resize(work, (new_w, new_h), interpolation=cv2.INTER_AREA)
    elif longest < cfg.min_upscale_edge:
        factor = min(
            2.0,
            cfg.min_upscale_edge / float(max(1, longest)),
            cfg.max_canvas_edge / float(max(1, longest)),
        )
        new_w = max(1, int(round(orig_w * factor)))
        new_h = max(1, int(round(orig_h * factor)))
        work = cv2.resize(work, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

    proc_h, proc_w = int(work.shape[0]), int(work.shape[1])
    scale_x = proc_w / float(orig_w)
    scale_y = proc_h / float(orig_h)

    if input_type == InputType.SCREENSHOT:
        if is_dark_mode:
            work = (255 - work).astype(np.uint8)
        work = _apply_lab_clahe(work, clip_limit=2.0)
    elif input_type == InputType.MEME:
        work = cv2.bilateralFilter(work, d=5, sigmaColor=40, sigmaSpace=40)
        work = _apply_lab_clahe(work, clip_limit=2.4)
    elif is_low_contrast:
        work = _apply_lab_clahe(work, clip_limit=2.0)

    if is_low_contrast:
        warnings.append("low_image_contrast")
    if is_blurry:
        work = _apply_unsharp_mask(work)
        warnings.append("low_image_sharpness")

    metrics = ImageQualityMetrics(
        width=orig_w,
        height=orig_h,
        sharpness_laplacian_var=round(sharpness, 3),
        contrast_std=round(contrast, 3),
        mean_luminance=round(luminance, 3),
        is_blurry=is_blurry,
        is_low_contrast=is_low_contrast,
        is_dark_mode=is_dark_mode and input_type == InputType.SCREENSHOT,
        scale_x=scale_x,
        scale_y=scale_y,
    )
    return PreprocessedFrame(
        rgb_array=work,
        original_width=orig_w,
        original_height=orig_h,
        scale_x=scale_x,
        scale_y=scale_y,
        quality=metrics,
        warnings=warnings,
    )


def map_box_to_original_coords(
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
    *,
    scale_x: float,
    scale_y: float,
    original_width: int,
    original_height: int,
) -> BoundingBox | None:
    """Back-project preprocessed coordinates to clamped original image pixel bounds."""
    if scale_x <= 0.0 or scale_y <= 0.0:
        return None
    if original_width <= 0 or original_height <= 0:
        return None

    mapped_x_min = round(max(0.0, min(float(original_width), x_min / scale_x)), 2)
    mapped_y_min = round(max(0.0, min(float(original_height), y_min / scale_y)), 2)
    mapped_x_max = round(max(0.0, min(float(original_width), x_max / scale_x)), 2)
    mapped_y_max = round(max(0.0, min(float(original_height), y_max / scale_y)), 2)

    if mapped_x_max <= mapped_x_min or mapped_y_max <= mapped_y_min:
        return None

    return BoundingBox(
        x_min=mapped_x_min,
        y_min=mapped_y_min,
        x_max=mapped_x_max,
        y_max=mapped_y_max,
    )
