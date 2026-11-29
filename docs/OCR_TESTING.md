# OCR Module Testing & Verification Guide

All OCR automated tests are **offline, deterministic, and independent of React and PostgreSQL**. Synthetic images, dark-mode screenshots, blurry low-contrast images, and MP4 video fixtures are generated dynamically inside `tmp_path` via `Pillow` and `OpenCV`, with fake EasyOCR/engine test doubles verifying contract behavior alongside real local file/video validation.

---

## 1. Automated Test Coverage

| Suite File | Focus Areas Covered |
| :--- | :--- |
| [test_ocr_preprocessing.py](../ai/ocr/tests/test_ocr_preprocessing.py) | JPEG/PNG/WebP magic bytes, spoofed MIME & oversize errors, EXIF rotation transpose, dark-mode screenshot inversion, blurry/low-contrast quality warnings (`low_image_sharpness`, `low_image_contrast`), bounding-box back-projection, streaming `1 fps` MP4 extraction, OpenCV fallback when `ffprobe` is absent, duration/size caps, corrupt MP4 rejection |
| [test_ocr_engines.py](../ai/ocr/tests/test_ocr_engines.py) | `EasyOCREngine` multi-language validation against `easyocr.config.all_lang_list`, unknown language rejection, 4-point quadrilateral -> axis-aligned `BoundingBox`, degenerate polygon filtering, and offline `OCRModelUnavailableError` when weights are absent and `download_enabled=False` |
| [test_ocr_extraction_and_cleaning.py](../ai/ocr/tests/test_ocr_extraction_and_cleaning.py) | Social/device UI-chrome classification & inline prefix removal while preserving numeric claims, reading-order sorting, `>= 0.65` confidence filtering, cross-frame fuzzy video deduplication (`>= 0.85`), CER/WER evaluation metrics, and `OCRResult` JSON round-trip |
| [test_ocr_service_and_handoff.py](../ai/ocr/tests/test_ocr_service_and_handoff.py) | End-to-end image/screenshot/meme/video (`shared_frames` + MP4) extraction, blank-image `missing_results`, low-quality `low_confidence` & `insufficient_input`, offline `unavailable_model`, engine crash `failure`, language caching, real `OCRService` -> `OCRNLPHandoffService` -> `NLPService` integration, AST zero-sibling-import check, and clean subprocess lazy-import check |
| [test_ocr_nlp_handoff.py](../backend/tests/test_ocr_nlp_handoff.py) | Protocol-level unit verification of `OCRNLPHandoffService` and `select_forwardable_ocr_text` gating across `SUCCESS`, `LOW_CONFIDENCE`, `MISSING_RESULTS`, `UNAVAILABLE_MODEL`, `FAILURE`, and `InputType.TEXT` |

---

## 2. Quantitative Evaluation Metrics (`ai/ocr/evaluation/metrics.py`)

When evaluating EasyOCR checkpoints against labeled meme/screenshot/headline benchmarks:
- **Character Error Rate (`character_error_rate(reference, hypothesis)`)**: Normalized character Levenshtein edit distance divided by normalized reference length.
- **Word Error Rate (`word_error_rate(reference, hypothesis)`)**: Whitespace-tokenized Levenshtein word edit distance divided by reference word count.

No fabricated benchmark accuracy tables are reported here; quantitative CER/WER results depend on evaluating locally downloaded labeled meme/screenshot sets with cached EasyOCR weights.

---

## 3. Running the OCR Tests & Full Repository Checks

### Standalone OCR Suite (Windows PowerShell)

```powershell
$VenvPython = "$env:LOCALAPPDATA\multimodal-misinfo-fyp\backend-venv\Scripts\python.exe"
Push-Location backend
& $VenvPython -m pytest ../ai/ocr/tests tests/test_ocr_nlp_handoff.py -v
Pop-Location
```

### Full Monorepo Formatting, Linting, Contract & Integration Verification

```powershell
powershell -ExecutionPolicy Bypass -File scripts/format.ps1
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

Linux / macOS equivalent:

```bash
bash scripts/check.sh
```
