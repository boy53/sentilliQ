# OCR Intelligence Module (`ai/ocr/`)

Domain-isolated Optical Character Recognition package backed by **EasyOCR** (`CRAFT` text detector + `CRNN` text recognizer) targeting the shared [`OCRResult`](../shared/contracts/ocr.py) schema and [`OCRServiceProtocol`](../shared/interfaces/ocr_service.py).

> **Epistemic Guardrail**: `OCR_NON_VERIFICATION_NOTE` — Extracted text reflects optical character recognition of visual glyphs only and never verifies factual accuracy or authenticity of any claims.

---

## 1. Architecture & Processing Pipeline

```mermaid
flowchart LR
    IN["Media Input (Image / Meme / Screenshot / Video)"] --> VAL["Validation (Magic Bytes, Size/Dim/Duration Caps)"]
    VAL -->|"Video <= 300s"| VID["Streaming 1 fps Keyframe Sampler (<= 30 frames)"]
    VAL -->|"Still Image"| PREP["Modality-Aware Preprocessing & Quality Check"]
    VID --> PREP
    PREP --> OCR["EasyOCR Engine (Offline Cache + Language Config)"]
    OCR --> CLN["UI-Chrome Stripping & Confidence Filter (>= 0.65)"]
    CLN --> DED["Reading-Order Sort & Fuzzy Frame Dedup (>= 0.85)"]
    DED --> OUT["Validated OCRResult JSON"]
    OUT --> HO["Backend OCRNLPHandoffService -> NLPServiceProtocol"]
```

### Strict Dependency Boundaries
- `ai/ocr/` **never imports** sibling AI packages (`ai.nlp`, `ai.vision`, `ai.geolocation`, `ai.fusion`), React/frontend code, FastAPI routes, or SQLAlchemy/database models.
- All cross-module data flows use `shared/contracts/ocr.py` (`OCRResult`, `OCRTextRegion`, `BoundingBox`), `shared/interfaces/ocr_service.py` (`OCRServiceProtocol`), and `shared/interfaces/vision_service.py` (`SampledFrame`).
- Heavy libraries (`easyocr`, `cv2`, `PIL`) are imported lazily inside functions/methods so importing `ai.ocr.inference.service` does not load ML weights at backend startup.

---

## 2. Directory Layout

```text
ai/ocr/
├── __init__.py
├── config.py                       # Frozen OCRConfig & OCR_NON_VERIFICATION_NOTE
├── preprocessing/
│   ├── validation.py               # Magic-byte sniffing, byte/dim limits, EXIF transpose
│   ├── enhance.py                  # Sharpness/contrast/luminance checks + modality enhancement
│   └── video.py                    # ffprobe + OpenCV fallback + streaming 1 fps grab/retrieve
├── engines/
│   ├── base.py                     # RawTextBox, OCREngineProtocol, typed engine exceptions
│   ├── easyocr_engine.py           # EasyOCR wrapper, polygon normalization, language checks
│   └── download.py                 # Opt-in CLI to cache offline EasyOCR weights
├── extraction/
│   ├── cleaner.py                  # Unicode NFC normalization & social/device UI chrome filter
│   ├── deduplicator.py             # Reading-order sorting & >= 0.85 cross-frame fuzzy dedup
│   └── assembler.py                # Converts frame boxes into contract-valid OCRResult states
├── evaluation/
│   └── metrics.py                  # Levenshtein distance, CER, and WER metrics
├── inference/
│   └── service.py                  # OCRService implementing OCRServiceProtocol
└── tests/                          # Standalone unit and OCR->NLP handoff integration tests
```

---

## 3. Modality-Specific Preprocessing & Video Handling

| InputType | Enhancement Behavior | Purpose |
| :--- | :--- | :--- |
| `image` | EXIF orientation transpose, safe scaling (`640..2048px`), CLAHE on low contrast, mild unsharp mask if blurry | Improves faint glyphs while avoiding full-res bloat |
| `screenshot` | Dark-mode luminance detection (`mean_luminance < 85.0`) -> color inversion (`255 - rgb`) + LAB CLAHE | Converts white-on-dark social posts into dark-on-light text for EasyOCR |
| `meme` | Edge-preserving bilateral filter (`d=5`) + LAB CLAHE (`clipLimit=2.4`) | Separates stylized Impact/outlined captions from textured backgrounds |
| `video` | Single-pass `cap.grab()`/`cap.retrieve()` at `1 fps` (capped at `30` frames / `7200` grabs), or reuses `shared_frames` | Prevents full-video RAM decoding and shares frames cleanly with Vision |

Every resized box is back-projected to original media pixel coordinates via `map_box_to_original_coords`, preserving `x_max > x_min` and `y_max > y_min`.

---

## 4. EasyOCR Engine, Language Config & Offline Weights

- **Default offline safety**: `OCRConfig.download_enabled` defaults to `False`. If local `.pth` weights (`craft_mlt_25k.pth`, recognizer weights) are absent in `model_storage_dir`, `registry.yaml` (`ocr_easyocr`), `model_artifacts/ocr/easyocr/`, or `~/.EasyOCR/model/`, `EasyOCREngine` raises `OCRModelUnavailableError` and `OCRService` returns `ModuleStatus.UNAVAILABLE_MODEL` without initiating unrequested network downloads or crashing the application.
- **Language configuration**: `OCRConfig.languages` (default `("en",)`) accepts comma-separated strings or sequences of language codes, validated against `easyocr.config.all_lang_list`. Invalid codes fail fast with `OCRConfigurationError` (`ErrorCode.VALIDATION_ERROR`). Per-call overrides (`OCRService.extract(..., languages=("en", "fr"))`) are cached per normalized tuple.
- **Opt-in offline weight download**:

```powershell
& "$env:LOCALAPPDATA\multimodal-misinfo-fyp\backend-venv\Scripts\python.exe" -m ai.ocr.engines.download --languages en --output-dir model_artifacts/ocr/easyocr
```

---

## 5. Confidence Reporting, UI-Chrome Filtering & Status Mapping

1. **Raw text preservation**: Boxes above `raw_confidence_floor` (`0.15`) are preserved in `OCRResult.regions` and `OCRResult.raw_text` regardless of UI-chrome tagging or confidence thresholds.
2. **UI-chrome filtering**: Standalone device/social chrome (`"10:42 PM"`, `"98%"` in top `12%` status bar, `"14.2K Likes"`, `"Retweet"`, `"Sponsored"`) is marked `filtered_as_ui_chrome=True` and omitted from `cleaned_text`. Substantive percentages/dates in claims remain intact.
3. **Reliability threshold**: Only non-chrome regions with `confidence >= min_confidence` (`0.65`) enter `cleaned_text`.
4. **Canonical 7-state `ModuleStatus` outcomes**:
   - `success`: Non-empty `cleaned_text` and length-weighted `confidence >= 0.50`.
   - `low_confidence`: Non-empty `cleaned_text` with `confidence < 0.50`, OR non-chrome detections below `min_confidence` with `confidence < 0.50` (`cleaned_text=""` with `raw_text` preserved).
   - `insufficient_input`: Only UI chrome detected, OR detections between `0.50` and `0.65` (`cleaned_text=""`, `confidence=None`).
   - `missing_results`: No text detected (`raw_text=""`, `cleaned_text=""`, `confidence=None`) or `input_type="text"`.
   - `unavailable_model`: EasyOCR detector/recognizer `.pth` weights missing locally with `download_enabled=False`.
   - `failure`: Validation error (`PAYLOAD_TOO_LARGE`, `UNSUPPORTED_MEDIA_TYPE`, `MEDIA_SIGNATURE_MISMATCH`, `VIDEO_DURATION_EXCEEDED`, corrupt image/video) or unexpected engine exception (`INFERENCE_FAILURE`).

### Example Validated `OCRResult` JSON

```json
{
  "schema_version": "1.0.0",
  "status": "success",
  "confidence": 0.91,
  "confidence_level": "high",
  "model_meta": {
    "model_id": "easyocr-en",
    "model_version": "1.7.2",
    "runtime": "easyocr",
    "weights_sha256": null,
    "calibrated": false,
    "is_baseline": true,
    "latency_ms": 42
  },
  "raw_text": "10:42 PM\nCurfew declared in Geneva.",
  "cleaned_text": "Curfew declared in Geneva.",
  "alphabetic_token_count": 4,
  "frames_sampled": 1,
  "deduplicated_line_count": 0,
  "ui_chrome_stripped_count": 1
}
```

---

## 6. Backend Integration Layer (`OCR -> NLP` Handoff)

`backend/app/services/ocr_nlp_handoff.py` defines `OCRNLPHandoffService` using **only** `OCRServiceProtocol` and `NLPServiceProtocol` (zero `ai.*`, React, or database dependencies):
- Visual submissions execute `OCRServiceProtocol.extract(...)` first.
- `select_forwardable_ocr_text(ocr_result)` forwards `ocr_result.cleaned_text.strip()` to `NLPServiceProtocol.analyze(user_text=..., ocr_text=...)` only when `status` is usable (`success`, `low_confidence`, `insufficient_input`) and `cleaned_text` is non-empty.
- Text-only submissions (`InputType.TEXT`) mark OCR `missing_results` (`frames_sampled=0`) and pass `ocr_text=None` directly to NLP.
