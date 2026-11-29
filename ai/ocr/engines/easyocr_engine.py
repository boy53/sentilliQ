"""Offline-safe EasyOCR engine wrapper with language and polygon validation."""

import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ai.base.registry import ModelRegistry, RegistryEntry, sha256_file
from ai.ocr.config import REPO_ROOT, OCRConfig
from ai.ocr.engines.base import (
    OCRConfigurationError,
    OCRInferenceError,
    OCRModelUnavailableError,
    RawTextBox,
)
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModelRuntime


def _dir_has_weights(path: Path) -> bool:
    return path.is_dir() and any(path.glob("*.pth"))


def validate_easyocr_languages(languages: Sequence[str]) -> tuple[str, ...]:
    """Normalize EasyOCR language codes and verify each code is supported."""
    import easyocr.config as easyocr_cfg

    if not languages:
        raise OCRConfigurationError("At least one EasyOCR language code must be specified.")

    supported = set(getattr(easyocr_cfg, "all_lang_list", []))
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in languages:
        code = raw.strip().lower()
        if not code:
            raise OCRConfigurationError("EasyOCR language code must not be blank.")
        if supported and code not in supported:
            raise OCRConfigurationError(
                f"Unsupported EasyOCR language code '{code}'. "
                f"Expected one of {len(supported)} EasyOCR language codes."
            )
        if code not in seen:
            seen.add(code)
            normalized.append(code)
    return tuple(normalized)


def resolve_easyocr_storage_dir(
    config: OCRConfig,
    registry: ModelRegistry | None = None,
) -> tuple[Path, RegistryEntry | None, str | None]:
    """Resolve local EasyOCR model storage directory and optional registry metadata."""
    if config.model_storage_dir is not None:
        return Path(config.model_storage_dir).resolve(), None, None

    entry = registry.get(config.ocr_role) if registry is not None else None
    if entry is not None:
        resolved = registry.resolve_path(entry)  # type: ignore[union-attr]
        sha256_val = entry.weights_sha256
        if resolved.is_file():
            if sha256_val is not None:
                actual = sha256_file(resolved)
                if actual != sha256_val:
                    raise OCRModelUnavailableError(
                        f"SHA-256 mismatch for EasyOCR artifact '{resolved}': "
                        f"expected {sha256_val}, got {actual}."
                    )
            return resolved.parent, entry, sha256_val
        if resolved.is_dir():
            return resolved, entry, sha256_val

    repo_default = (REPO_ROOT / "model_artifacts" / "ocr" / "easyocr").resolve()
    if _dir_has_weights(repo_default):
        return repo_default, None, None

    user_cache = (Path.home() / ".EasyOCR" / "model").resolve()
    if _dir_has_weights(user_cache):
        return user_cache, None, None

    return repo_default, None, None


def polygon_to_axis_aligned_bounds(
    polygon: Sequence[Sequence[float | int]],
) -> tuple[float, float, float, float] | None:
    """Convert a 4-point OCR quadrilateral polygon to valid axis-aligned bounds."""
    if not polygon:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for pt in polygon:
        if len(pt) < 2:
            return None
        x_val = float(pt[0])
        y_val = float(pt[1])
        if not (math.isfinite(x_val) and math.isfinite(y_val)):
            return None
        xs.append(x_val)
        ys.append(y_val)

    x_min = max(0.0, min(xs))
    y_min = max(0.0, min(ys))
    x_max = max(xs)
    y_max = max(ys)
    if x_max <= x_min or y_max <= y_min:
        return None
    return (x_min, y_min, x_max, y_max)


def _easyocr_version() -> str:
    try:
        import easyocr

        return str(getattr(easyocr, "__version__", "1.7.2"))
    except Exception:
        return "1.7.2"


class EasyOCREngine:
    """Production OCR engine backed by EasyOCR with offline weight safety."""

    def __init__(
        self,
        config: OCRConfig | None = None,
        *,
        languages: Sequence[str] | None = None,
        registry: ModelRegistry | None = None,
        reader_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._config = config or OCRConfig()
        requested_langs = languages if languages is not None else self._config.languages
        self._languages = validate_easyocr_languages(requested_langs)
        storage_dir, entry, sha256_val = resolve_easyocr_storage_dir(
            self._config,
            registry=registry,
        )
        self._storage_dir = storage_dir

        use_gpu = self._config.gpu
        if reader_factory is None:
            import easyocr

            reader_factory = easyocr.Reader

        try:
            self._reader = reader_factory(
                list(self._languages),
                gpu=use_gpu,
                model_storage_directory=str(storage_dir),
                download_enabled=self._config.download_enabled,
                verbose=False,
                quantize=self._config.quantize,
            )
        except FileNotFoundError as exc:
            raise OCRModelUnavailableError(
                f"EasyOCR weights are missing in '{storage_dir}' and download_enabled="
                f"{self._config.download_enabled}. Run `python -m ai.ocr.engines.download` "
                f"to cache offline EasyOCR models. Detail: {exc}"
            ) from exc
        except OSError as exc:
            raise OCRModelUnavailableError(
                f"Failed to initialize EasyOCR reader from '{storage_dir}': {exc}"
            ) from exc

        lang_tag = "-".join(self._languages)
        self._metadata = ModelMetadata(
            model_id=entry.model_id if entry is not None else f"easyocr-{lang_tag}",
            model_version=entry.version if entry is not None else _easyocr_version(),
            runtime=ModelRuntime.EASYOCR,
            weights_sha256=sha256_val,
            calibrated=False,
            is_baseline=entry.is_baseline if entry is not None else True,
        )

    @property
    def languages(self) -> tuple[str, ...]:
        """Normalized language codes configured on this EasyOCR instance."""
        return self._languages

    @property
    def metadata(self) -> ModelMetadata:
        """Registry or baseline EasyOCR provenance metadata."""
        return self._metadata

    @property
    def storage_dir(self) -> Path:
        """Resolved model weight cache directory used by EasyOCR."""
        return self._storage_dir

    def detect_and_recognize(self, rgb_image: np.ndarray) -> list[RawTextBox]:
        """Run EasyOCR readtext on an RGB ndarray and return normalized RawTextBoxes."""
        try:
            raw_detections = self._reader.readtext(
                rgb_image,
                detail=1,
                paragraph=False,
                decoder=self._config.decoder,
            )
        except Exception as exc:
            raise OCRInferenceError(f"EasyOCR readtext execution failed: {exc}") from exc

        boxes: list[RawTextBox] = []
        for item in raw_detections:
            if not isinstance(item, Sequence) or len(item) < 3:
                continue
            polygon, text_val, conf_val = item[0], item[1], item[2]
            text_str = str(text_val).strip()
            if not text_str:
                continue
            bounds = polygon_to_axis_aligned_bounds(polygon)
            if bounds is None:
                continue
            try:
                conf = float(conf_val)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(conf):
                continue
            clamped_conf = max(0.0, min(1.0, conf))
            boxes.append(
                RawTextBox(
                    text=text_str,
                    confidence=clamped_conf,
                    x_min=bounds[0],
                    y_min=bounds[1],
                    x_max=bounds[2],
                    y_max=bounds[3],
                )
            )
        return boxes
