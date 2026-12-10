# Unified API & Inter-Module Data Contracts (`v1.0.0`)

This document is the canonical specification for every payload exchanged between **Frontend (`frontend/src/types/`)**, **FastAPI Backend (`backend/app/schemas/`)**, and **AI Domain Services (`shared/contracts/`)**.

---

## 1. Schema Versioning & Compatibility Policy

- **Current Schema Version**: `1.0.0` (`SCHEMA_VERSION` in [base.py](file:///g:/My%20Drive/final%20fyp/shared/contracts/base.py) and [common.ts](file:///g:/My%20Drive/final%20fyp/frontend/src/types/common.ts)).
- **Field Validation**: Every contract inherits `ContractBaseModel` (`extra="forbid"`), rejecting unknown properties on ingress and guaranteeing strict schema parity across modules.
- **SemVer Rules**:
  - **PATCH (`1.0.x`)**: Clarifications, stricter documentation, or non-breaking enum/metadata additions agreed across streams.
  - **MINOR (`1.x.0`)**: Additive optional fields with defaults.
  - **MAJOR (`x.0.0`)**: Breaking renames, field removals, or semantic changes.

---

## 2. Common Unified Response Envelope

Every completed, partial, queued, or failed analysis follows a uniform envelope (`AnalysisResponse`):

```json
{
  "schema_version": "1.0.0",
  "analysis_id": "UUID",
  "input_type": "text | image | meme | screenshot | video",
  "status": "queued | processing | completed | partial | failed",
  "results": {
    "nlp": {},
    "vision": null,
    "ocr": null,
    "geolocation": {}
  },
  "final_result": {},
  "created_at": "ISO-8601 UTC timestamp",
  "completed_at": "ISO-8601 UTC timestamp | null",
  "processing_ms": 0,
  "cached": false,
  "content_sha256": "64-char hex | null",
  "error": null
}
```

- When `input_type == "text"`, `results.vision` and `results.ocr` MUST be `null` (or explicitly `status: "missing_results"`).
- `results` always retains independent per-module payloads alongside `final_result` (`FusionResult`).

---

## 3. Canonical Enumerations

### 3.1 `InputType`
`text` | `image` | `meme` | `screenshot` | `video`

### 3.2 `AnalysisStatus` & `PipelineStage`
- **`AnalysisStatus`**: `queued` | `processing` | `completed` | `partial` | `failed`
- **`PipelineStage`**: `queued` | `validating` | `processing_cv_ocr` | `processing_nlp_geo` | `fusing_report` | `completed` | `failed`

### 3.3 `ModuleStatus` (Mandatory 7-State Contract)
Every AI module (`NLPResult`, `VisionResult`, `OCRResult`, `GeolocationResult`, `FusionResult`) and sub-prediction (`ELAArtifact`, `ManipulationPrediction`, `DeepfakePrediction`, `CrossModalConsistency`) MUST emit one of these seven states:

| `ModuleStatus` | Predictive? | `confidence` | `error` | Meaning & Required Semantics |
| :--- | :--- | :--- | :--- | :--- |
| `success` | Yes | `[0.50, 1.00]` | `null` | Module executed normally with calibrated/sufficient confidence. |
| `low_confidence` | Yes | `[0.00, 0.50)` | `null` | Module produced a result, but confidence fell below `0.50`; surfaced with caution. |
| `processing` | **No** | `null` | `null` | Module execution is still in progress. |
| `unavailable_model` | **No** | `null` | `null` | Required checkpoint/service is missing or offline (e.g., model not loaded). |
| `insufficient_input` | **No** | `null` | `null` | Input did not meet domain floor (e.g., `< 15` alphabetic tokens for NLP). |
| `missing_results` | **No** | `null` | `null` | Input had nothing applicable to score (e.g., `0` human faces for deepfake, `0` locations for Geo, `vision`/`ocr` skipped on text). |
| `failure` | **No** | `null` | `ErrorDetail` | Unexpected runtime failure isolated to that module. |

### 3.4 Confidence Bands (`ConfidenceLevel`) & Risk Tiers (`RiskTier`)
- **`confidence` Range**: Continuous float in `[0.0, 1.0]`, or `null` for all non-predictive statuses.
- **`ConfidenceLevel`**:
  - `low`: `0.00 <= confidence < 0.50`
  - `medium`: `0.50 <= confidence < 0.80`
  - `high`: `0.80 <= confidence <= 1.00`
- **`RiskTier`**:
  - `low`: Low indicator risk
  - `moderate`: Moderate indicator risk
  - `high`: Elevated indicator risk
  - `inconclusive`: **Required** whenever `FusionResult` has no predictive modalities (`overall_risk_score == null`)

### 3.5 Domain-Specific Enums
- **`BiasSlant`**: `left` | `center` | `right`
- **`ModelRuntime`**: `onnx` | `pytorch` | `spacy` | `paddle` | `easyocr` | `deterministic` | `hybrid`
- **`LocationEntityType`**: `GPE` | `LOC` | `FAC` | `EXIF_GPS`
- **`LocationProvenance`**: `user_text` | `ocr_text` | `exif_gps`
- **`GeocoderProvider`**: `postgres_cache` | `geonamescache` | `nominatim` | `exif_metadata` | `unresolved`
- **`ModalityName`**: `nlp` | `verification` | `vision` | `ocr` | `geolocation` | `cross_modal`

---

## 4. Non-Penalization Invariant for Unavailable Results

> **Hard Rule**: Unavailable, missing, insufficient, processing, or failed results MUST NEVER be treated as negative (`0.0`) or positive (`1.0`) predictions, and MUST NEVER penalize `overall_risk_score`.

This invariant is enforced programmatically inside `shared/contracts/`:
1. Any module with `status` in `{processing, unavailable_model, insufficient_input, missing_results, failure}` MUST set `confidence = null` and all predictive scores (`credibility`, `visual_risk_score`, `deepfake_score`, `manipulation_score`, `similarity_score`, `overall_risk_score`) to `null`.
2. In `FusionResult.contributions`, any `ModalityContribution` whose `module_status` is non-predictive MUST have:
   - `included_in_score: false`
   - `raw_risk_score: null`
   - `normalized_weight: 0.0`
3. When at least one modality is predictive (`status` is `success` or `low_confidence`):
   - Active `normalized_weight` values MUST sum to `1.0` (`±0.01`).
   - `overall_risk_score` MUST equal `sum(raw_risk_score * normalized_weight)` over active contributions (`±0.02`).
- **When zero modalities are predictive**:
   - `FusionResult.overall_risk_score` MUST be `null`.
   - `FusionResult.risk_tier` MUST be `"inconclusive"`.

### 4.1 NLP Verdict Semantics (`NLPResult`)

- **Verdict categories (`NLPVerdict`)**: `potentially_fake` | `potentially_reliable` | `uncertain` | `insufficient_information` (or `null` when `status` is `unavailable_model`, `processing`, `missing_results`, or `failure`).
- **Margin confidence & uncertainty**: Credibility confidence is computed from polarity probability margin (`|P(fake) - P(reliable)|`). Whenever `status == "low_confidence"` (`confidence < 0.50`) or confidence falls below the decision threshold, `verdict` MUST be `"uncertain"` — low confidence must never emit `"potentially_fake"`.
- **Training-label provenance**: `predicted_label` and `label_probabilities` preserve the model's exact training label vocabulary alongside the aggregated polarity verdict.
- **Named entities (`entities`)**: Extracted independently of the credibility classifier and allowed in every `ModuleStatus` (including `insufficient_input` and `unavailable_model`).
- **Optional loaded language**: `MediaBiasPrediction.loaded_language_score` is `null` when no loaded-language model is configured.

---

## 5. Model Metadata Contract (`ModelMetadata`)

Every AI module attaches provenance metadata for reproducibility and thesis auditability:

| Field | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `model_id` | `string` | `1..128` chars | Registry identifier (e.g., `deberta-v3-small-credibility`). |
| `model_version` | `string` | `1..64` chars | Semantic version or artifact tag (e.g., `1.0.0`). |
| `runtime` | `ModelRuntime` | Enum | Execution backend (`onnx`, `pytorch`, `spacy`, etc.). |
| `weights_sha256` | `string \| null` | 64 lowercase hex chars | Optional SHA-256 digest from `model_artifacts/registry.yaml`. |
| `calibrated` | `boolean` | Default `false` | Whether temperature scaling / probability calibration was applied. |
| `is_baseline` | `boolean` | Default `false` | `true` for Week-6 pretrained checkpoints; `false` for fine-tuned models. |
| `latency_ms` | `integer \| null` | `>= 0` | Inference wall-clock latency for that model. |

---

## 6. Top-Level Schemas Summary

| Schema | Purpose | Key Validation Rules |
| :--- | :--- | :--- |
| `AnalysisRequest` | Submission contract | `text`: `media` must be `null` and `50 <= len(text.strip()) <= 10000`. `image`/`meme`/`screenshot`: `media` required, MIME in `image/{jpeg,png,webp}`, `size_bytes <= 10 MiB`, `duration_seconds` is `null`. `video`: `media` required, MIME in `video/{mp4,webm}`, `size_bytes <= 50 MiB`, `duration_seconds <= 300s`. |
| `ProcessingStatus` | Async polling contract | `progress_percent` in `[0, 100]`, `updated_at >= created_at`, `completed` requires `stage=completed` & `progress_percent=100`, `failed` requires `error != null`. |
| `NLPResult` | Linguistic risk, bias & NER | Predictive states require `alphabetic_token_count >= 15`, `credibility != null`, and `verdict != "insufficient_information"`; `low_confidence` requires `verdict` in `{"uncertain", null}`; `BiasProbabilities` and non-empty `label_probabilities` sum to `1.0 ± 0.01`; `MediaBiasPrediction.loaded_language_score` is nullable; `entities` (`NamedEntity[]`) may appear across all statuses. |
| `VisionResult` | ELA, EXIF, tamper, deepfake | `sampled_frame_count` in `[0, 30]`; `deepfake.faces_detected == 0` forbids predictive deepfake status; non-predictive states forbid scores. |
| `OCRResult` | Text extraction & cleaning | `frames_sampled` in `[0, 30]`; `BoundingBox` enforces `x_max > x_min` and `y_max > y_min`. |
| `GeolocationResult` | NER + GPS map pins | Predictive states require `>= 1` `ResolvedLocation` with valid WGS-84 coordinates (`lat ∈ [-90, 90]`, `lon ∈ [-180, 180]`) and provenance tag. |
| `FusionResult` | Multimodal aggregation | Enforces `DEFAULT_AI_DISCLAIMER`, optional `assessment_label` (`higher_credibility_indicators`, `needs_verification`, `suspicious_indicators`, `insufficient_evidence`), active weight normalization (`sum == 1.0`), and non-penalization of unavailable modules. |
| `AnalysisResponse` | Unified analysis report | `completed` / `partial` require `final_result != null`; `failed` requires `error != null`; `text` submissions forbid active `vision` / `ocr` results. |
| `AnalysisHistory` | Paginated history list | Enforces `len(items) <= page_size`, `len(items) <= total`, exact `total_pages`, and exact `has_next`. |
| `ErrorResponse` | Canonical API error format | Standardizes `error.code`, `error.message`, `error.retryable`, field-level `issues`, `request_id`, optional `analysis_id`, and UTC `timestamp`. |

---

## 7. API Error Codes & HTTP Mapping (`ErrorResponse`)

| `ErrorCode` | Typical HTTP Status | Retryable | Description |
| :--- | :--- | :--- | :--- |
| `VALIDATION_ERROR` | `422` | `false` | General schema or field validation failure (`issues` populated). |
| `INVALID_INPUT_TYPE` | `422` | `false` | Unknown or mismatched `input_type`. |
| `TEXT_TOO_SHORT` / `TEXT_TOO_LONG` | `422` | `false` | Submitted text outside `[50, 10000]` characters. |
| `PAYLOAD_TOO_LARGE` | `413` | `false` | File exceeds `10 MiB` (image) or `50 MiB` (video). |
| `UNSUPPORTED_MEDIA_TYPE` | `415` | `false` | Disallowed MIME type. |
| `MEDIA_SIGNATURE_MISMATCH` | `422` | `false` | Magic bytes do not match declared extension/MIME. |
| `VIDEO_DURATION_EXCEEDED` | `422` | `false` | `ffprobe` duration exceeds `60` seconds. |
| `ANALYSIS_NOT_FOUND` | `404` | `false` | Unknown `analysis_id`. |
| `AUTHENTICATION_REQUIRED` | `401` | `false` | An active session is required. |
| `ACCESS_DENIED` | `403` | `false` | The current role lacks permission. |
| `CONFLICT` | `409` | `false` | The requested change conflicts with existing access records. |
| `MODEL_UNAVAILABLE` | `503` | `true` | Requested model weights or inference worker unavailable. |
| `INFERENCE_TIMEOUT` | `504` | `true` | Inference exceeded execution timeout. |
| `INFERENCE_FAILURE` | `500` | `true` | Unhandled inference runtime error. |
| `GEOCODER_RATE_LIMITED` | `429` / `503` | `true` | External Nominatim throttling encountered. |
| `STORAGE_ERROR` / `DATABASE_ERROR` | `500` / `503` | `true` | Media storage or PostgreSQL persistence error. |
| `RATE_LIMIT_EXCEEDED` | `429` | `true` | Client request rate limit exceeded. |
| `INTERNAL_ERROR` | `500` | `false` | Unexpected server error. |
