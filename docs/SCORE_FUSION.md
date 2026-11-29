# Score-Fusion Engine (`ai/fusion/`)

Domain-isolated multimodal score fusion and explainable risk aggregation package implementing [`FusionServiceProtocol`](../shared/interfaces/fusion_service.py) and producing the shared [`FusionResult`](../shared/contracts/fusion.py) contract.

> **Epistemic Disclaimer**: `DEFAULT_AI_DISCLAIMER` — Outputs represent probabilistic linguistic and forensic indicators and do not constitute definitive real-world fact verification.

---

## 1. Architecture & Data Flow

```mermaid
flowchart LR
    NLP["NLPResult (50% base)"] --> NRM["extract_and_normalize_signals (Calibrate & Guard Availability)"]
    VIS["VisionResult (35% base)"] --> NRM
    OCR["OCRResult / CrossModal (15% base)"] --> DBL{"OCR Already Analyzed by NLP?"}
    DBL -->|"Yes"| EXC["Exclude OCR from Weighting (No Double-Counting)"]
    DBL -->|"No (or Cross-Modal Present)"| NRM
    EXC --> WTS["compute_normalized_contributions (Renormalize to 1.0)"]
    NRM --> WTS
    GEO["GeolocationResult (EXIF Conflict Signal)"] --> EXP["determine_tier_and_label + build_findings_and_summary"]
    WTS --> EXP
    EXP --> OUT["FusionAssessmentBundle (Raw Predictions + FusionResult)"]
```

---

## 2. Directory Structure

```text
ai/fusion/
├── __init__.py
├── config.py                       # Frozen FusionConfig (50/35/15 base weights & thresholds)
├── calibration/
│   ├── calibrators.py              # Logit temperature scaling & confidence shrinkage
│   └── tune_weights.py             # Offline temperature grid search & simplex weight tuner
├── scoring/
│   ├── ocr_signals.py              # OCR double-counting check & standalone overlay heuristic
│   └── normalizer.py               # Polarity alignment, module validation & failure isolation
├── aggregation/
│   ├── weights.py                  # Active-only renormalization (exact sum = 1.0)
│   ├── explainer.py                # Assessment labels, key findings & probabilistic summary
│   └── assembler.py                # Builds FusionResult & FusionAssessmentBundle
├── evaluation/
│   └── metrics.py                  # Brier, 10-bin ECE, ROC-AUC, Macro-F1, modality ablations
├── inference/
│   └── service.py                  # FusionService & FusionService.with_weights(...)
└── tests/                          # Standalone unit & invariance test suites
```

---

## 3. Experimental Base Weights & Partial-Availability Guarantees

- **Experimental Starting Weights** (`FusionConfig`):
  - **NLP**: `0.50` (`50%`)
  - **Vision**: `0.35` (`35%`)
  - **OCR-related** (`CrossModalConsistency` mismatch or standalone OCR overlay heuristic when NLP could not analyze it): `0.15` (`15%`)
- **Configurable Overrides**: Callers can pass custom `FusionConfig(...)` values or construct variants cleanly via `FusionService.with_weights(nlp_weight=..., vision_weight=..., ocr_weight=...)`.
- **Non-Penalization Invariant**: Any module in `{processing, unavailable_model, insufficient_input, missing_results, failure}` receives `included_in_score=False`, `raw_risk_score=None`, and `normalized_weight=0.0`. A crashed or unavailable module is **never** mapped to `0.0` (credible) or `1.0` (fake).
- **Preservation of Individual Predictions**: `FusionService.assess(...)` returns `FusionAssessmentBundle(results=AnalysisResults(...), final_result=FusionResult)` keeping unmodified `NLPResult`, `VisionResult`, `OCRResult`, and `GeolocationResult` payloads alongside the fused assessment.
