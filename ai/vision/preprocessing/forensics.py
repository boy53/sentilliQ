"""Deterministic Error Level Analysis (ELA) and EXIF metadata forensics."""

import io
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from shared.contracts.enums import ModuleStatus
from shared.contracts.vision import ELAArtifact, EXIFForensics, GPSCoordinates

_EDITING_SOFTWARE_TOKENS = (
    "photoshop",
    "gimp",
    "lightroom",
    "affinity",
    "pixelmator",
    "canva",
    "ffmpeg",
    "stable diffusion",
    "midjourney",
    "dall-e",
)


def compute_ela(
    rgb_array: np.ndarray,
    *,
    quality_factor: int = 90,
    scale_multiplier: float = 15.0,
    artifact_output_dir: Path | None = None,
    artifact_stem: str = "ela",
    artifact_url_prefix: str | None = None,
) -> ELAArtifact:
    """Compute JPEG Error Level Analysis residual heatmap and contrast anomaly indicator."""
    from PIL import Image

    orig_img = Image.fromarray(rgb_array, mode="RGB")
    jpeg_buf = io.BytesIO()
    orig_img.save(jpeg_buf, format="JPEG", quality=quality_factor)
    jpeg_buf.seek(0)

    with Image.open(jpeg_buf) as recomp_img:
        recomp_rgb = np.asarray(recomp_img.convert("RGB"), dtype=np.float32)

    orig_f32 = rgb_array.astype(np.float32)
    abs_diff = np.abs(orig_f32 - recomp_rgb)
    mean_err = float(np.mean(abs_diff))
    p95_err = float(np.percentile(abs_diff, 95))

    anomaly_score = round(min(1.0, max(0.0, (p95_err - mean_err) / 45.0)), 4)

    artifact_url: str | None = None
    if artifact_output_dir is not None:
        out_dir = Path(artifact_output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        heatmap = np.clip(abs_diff * scale_multiplier, 0.0, 255.0).astype(np.uint8)
        filename = f"{artifact_stem}_ela.png"
        Image.fromarray(heatmap, mode="RGB").save(out_dir / filename, format="PNG")
        prefix = (artifact_url_prefix or str(out_dir)).rstrip("/")
        artifact_url = f"{prefix}/{filename}"

    summary = (
        f"ELA at QF={quality_factor}: mean residual {mean_err:.2f}, 95th-percentile {p95_err:.2f}."
    )
    return ELAArtifact(
        status=ModuleStatus.SUCCESS,
        artifact_url=artifact_url,
        anomaly_score=anomaly_score,
        quality_factor=quality_factor,
        summary=summary,
    )


def _clean_str(value: Any, *, max_len: int = 128) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="ignore")
    else:
        text = str(value)
    cleaned = text.replace("\x00", "").strip()
    if not cleaned:
        return None
    return cleaned[:max_len]


def _rational_to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, tuple | list) and len(value) == 2:
        num, den = value
        if float(den) == 0.0:
            return None
        return float(num) / float(den)
    try:
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _dms_to_decimal(dms: Any, ref: Any) -> float | None:
    if not isinstance(dms, tuple | list) or len(dms) != 3:
        return None
    deg = _rational_to_float(dms[0])
    minutes = _rational_to_float(dms[1])
    seconds = _rational_to_float(dms[2])
    if deg is None or minutes is None or seconds is None:
        return None

    decimal = deg + (minutes / 60.0) + (seconds / 3600.0)
    ref_str = _clean_str(ref, max_len=4)
    if ref_str and ref_str.upper() in ("S", "W"):
        decimal = -abs(decimal)
    return round(decimal, 6)


def _parse_exif_datetime(raw_dt: str | None) -> datetime | None:
    if not raw_dt:
        return None
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw_dt, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def inspect_exif(path: Path) -> EXIFForensics:
    """Extract sanitized camera, software, timestamp, and WGS-84 GPS metadata via Pillow."""
    from PIL import Image

    anomaly_notes: list[str] = []
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return EXIFForensics(
                    status=ModuleStatus.SUCCESS,
                    exif_present=False,
                    anomaly_notes=[
                        "EXIF metadata stripped (common in social media or messaging exports)."
                    ],
                )

            camera_make = _clean_str(exif.get(0x010F))
            camera_model = _clean_str(exif.get(0x0110))
            software_tag = _clean_str(exif.get(0x0131))

            sub_exif = exif.get_ifd(0x8769) if hasattr(exif, "get_ifd") else {}
            raw_dt = _clean_str(
                (sub_exif.get(0x9003) if sub_exif else None) or exif.get(0x0132),
                max_len=64,
            )
            captured_at = _parse_exif_datetime(raw_dt)

            gps_coords: GPSCoordinates | None = None
            gps_ifd = exif.get_ifd(0x8825) if hasattr(exif, "get_ifd") else {}
            if gps_ifd:
                lat = _dms_to_decimal(gps_ifd.get(2), gps_ifd.get(1))
                lon = _dms_to_decimal(gps_ifd.get(4), gps_ifd.get(3))
                if (
                    lat is not None
                    and lon is not None
                    and -90.0 <= lat <= 90.0
                    and -180.0 <= lon <= 180.0
                ):
                    alt = _rational_to_float(gps_ifd.get(6))
                    alt_ref = gps_ifd.get(5)
                    if alt is not None and alt_ref in (1, b"\x01"):
                        alt = -abs(alt)
                    gps_coords = GPSCoordinates(
                        latitude=lat,
                        longitude=lon,
                        altitude_meters=round(alt, 2) if alt is not None else None,
                    )

            if software_tag:
                lower_sw = software_tag.lower()
                if any(token in lower_sw for token in _EDITING_SOFTWARE_TOKENS):
                    anomaly_notes.append(
                        f"Editing or media processing software tag detected: '{software_tag}'."
                    )

            exif_present = any(
                val is not None
                for val in (camera_make, camera_model, software_tag, captured_at, gps_coords)
            )
            if not exif_present:
                anomaly_notes.append(
                    "EXIF container present with no camera, timestamp, or GPS tags."
                )

            return EXIFForensics(
                status=ModuleStatus.SUCCESS,
                exif_present=exif_present,
                camera_make=camera_make,
                camera_model=camera_model,
                software_tag=software_tag,
                captured_at=captured_at,
                gps=gps_coords,
                anomaly_notes=anomaly_notes,
            )
    except Exception:
        return EXIFForensics(
            status=ModuleStatus.SUCCESS,
            exif_present=False,
            anomaly_notes=["EXIF metadata unreadable or omitted by image container."],
        )
