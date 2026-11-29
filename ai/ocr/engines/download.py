"""Opt-in CLI to cache EasyOCR detector and recognizer weights locally."""

import argparse
from pathlib import Path

from ai.ocr.config import REPO_ROOT, OCRConfig
from ai.ocr.engines.easyocr_engine import EasyOCREngine

DEFAULT_EASYOCR_DIR = REPO_ROOT / "model_artifacts" / "ocr" / "easyocr"


def download_easyocr_weights(
    *,
    languages: tuple[str, ...] = ("en",),
    output_dir: Path = DEFAULT_EASYOCR_DIR,
    gpu: bool = False,
) -> Path:
    """Trigger explicit EasyOCR model download into a local model_artifacts directory."""
    resolved_dir = Path(output_dir).resolve()
    resolved_dir.mkdir(parents=True, exist_ok=True)
    cfg = OCRConfig(
        languages=languages,
        model_storage_dir=resolved_dir,
        download_enabled=True,
        gpu=gpu,
    )
    engine = EasyOCREngine(cfg)
    return engine.storage_dir


def main() -> None:
    """CLI entrypoint for explicit offline caching of EasyOCR weights."""
    parser = argparse.ArgumentParser(
        description="Pre-download EasyOCR weights into model_artifacts/ocr/easyocr."
    )
    parser.add_argument(
        "--languages",
        nargs="+",
        default=["en"],
        help="One or more EasyOCR language codes (default: en).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_EASYOCR_DIR,
        help="Target directory for cached .pth weights.",
    )
    parser.add_argument("--gpu", action="store_true", help="Initialize reader with GPU enabled.")
    args = parser.parse_args()

    target = download_easyocr_weights(
        languages=tuple(args.languages),
        output_dir=args.output_dir,
        gpu=bool(args.gpu),
    )
    print(f"Cached EasyOCR weights for {tuple(args.languages)} at '{target}'.")


if __name__ == "__main__":
    main()
