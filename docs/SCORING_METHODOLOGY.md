# Multimodal Scoring Methodology, Calibration & Double-Counting Prevention

Detailed mathematical formulation and decision policies implemented in [`ai/fusion/`](../ai/fusion/).

---

## 1. Per-Modality Score Normalization & Calibration

Each active modality `i` supplies a compatibility-aligned risk score `s_i in [0, 1]` and confidence `c_i in [0, 1]`:

1. **NLP (`NLPResult`)**: `s_nlp = nlp.credibility.risk_score` (higher = higher misinformation linguistic risk). Ideological `nlp.bias` (`left`, `center`, `right`) is surfaced purely as framing context in `key_findings` and **never alters `s_nlp`**.
2. **Vision (`VisionResult`)**: `s_vision = vision.visual_risk_score` (higher = stronger manipulation/deepfake indicator).
3. **OCR-Related (`15%` experimental budget)**:
   - A cross-modal mismatch with sufficient confidence contributes `s_cm = 1.0 - similarity_score` under the `ocr_weight` budget. Confidence combines OCR confidence with the strength of the observed match or mismatch.
   - Text agreement and low-confidence mismatches appear in the report for context. EXIF location conflicts appear in the geolocation findings and can flag an assessment for review.
   - Otherwise, if `NLP` is predictive (`success` or `low_confidence`) and analyzed `ocr.cleaned_text`, **`OCR` is excluded (`included_in_score=False`, `normalized_weight=0.0`)** to prevent double-counting the same text.
   - Only when `NLP` could *not* score the text (`unavailable_model`, `insufficient_input`, `failure`, `None`, or `ocr_text_analyzed_by_nlp=False`) does `compute_standalone_ocr_overlay_signal` compute a bounded `[0.05, 0.95]` structural overlay/EXIF-discrepancy indicator.

### Logit Temperature Scaling & Confidence Shrinkage

Implemented in [`calibrators.py`](../ai/fusion/calibration/calibrators.py):

- **Temperature Scaling** (`T > 0`): When `T != 1.0`, raw probability `s` is clamped to `(1e-6, 1 - 1e-6)` and scaled via `sigmoid(logit(s) / T)`. When `T == 1.0`, `s` is preserved unchanged.
- **Confidence Shrinkage** (`gamma >= 0`): When `gamma > 0`, predictions are pulled smoothly toward neutral uncertainty (`0.50`) scaled by `c ** gamma`.

---

## 2. Dynamic Active-Set Weight Renormalization

Given active participating modalities `A`:
- Effective unnormalized weight: `e_i = w_i * (c_i ** p)` where `p = confidence_weighting_power` (`0.0` by default).
- Normalized weight: `w_hat_i = round(e_i / sum_{j in A} e_j, 4)`, with exact `1.0000` conservation enforced on the largest contributor so `sum(w_hat_i) == 1.0`.
- Unified score and confidence:
  - `overall_risk_score = sum_{i in A} w_hat_i * s_cal_i`
  - `confidence = sum_{i in A} w_hat_i * c_i`
- When `|A| == 0`, `overall_risk_score = None`, `confidence = None`, `risk_tier = "inconclusive"`, and `assessment_label = "insufficient_evidence"`.

---

## 3. Categorical Risk Tiers & Assessment Labels (`FusionAssessmentLabel`)

| `risk_tier` | `overall_risk_score` | Modality Conflicts / Low Confidence? | `assessment_label` |
| :--- | :--- | :--- | :--- |
| `low` | `< 0.40` | None (`conf >= 0.55`, spread `< 0.45`, no EXIF/cross-modal conflict) | `higher_credibility_indicators` |
| `low` | `< 0.40` | Conf `< 0.55`, or spread `>= 0.45`, or EXIF/cross-modal conflict | `needs_verification` |
| `moderate` | `[0.40, 0.70)` | Any | `needs_verification` |
| `high` | `>= 0.70` | `conf < 0.55` | `needs_verification` |
| `high` | `>= 0.70` | `conf >= 0.55` | `suspicious_indicators` |
| `inconclusive` | `null` (`|A| == 0`) | Zero predictive modules | `insufficient_evidence` |

---

## 4. Offline Weight Tuning & Evaluation

[`tune_weights.py`](../ai/fusion/calibration/tune_weights.py) provides `fit_temperature_grid` and `fit_simplex_weights` over labeled validation sets containing optional missing modalities, optimizing Brier score via exact simplex search. [`metrics.py`](../ai/fusion/evaluation/metrics.py) implements `brier_score`, `expected_calibration_error` (10-bin ECE), `roc_auc_score`, `macro_f1_score`, and `evaluate_modality_ablations` (`nlp_only`, `vision_only`, `full_fusion`).
