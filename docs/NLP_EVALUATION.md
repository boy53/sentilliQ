# NLP Evaluation Protocol & Reproducibility

## 1. Evaluation Protocol

1. **Split Hygiene**:
   - **LIAR**: Uses the official `train.tsv`, `valid.tsv`, and `test.tsv` splits.
   - **FakeNewsNet / single-file datasets**: Uses deterministic SHA-256 `hash_split` (80% train / 10% valid / 10% test).
   - **Leakage Removal**: Before training, calibration, or evaluation, `remove_cross_split_duplicates()` removes duplicate normalized lowercased texts inside `train` and drops any `valid`/`test` text whose fingerprint matches an earlier split.
2. **Preprocessing Parity**: Training, calibration, evaluation, and live inference all invoke the exact same `normalize_text()` (`PREPROCESSING_VERSION = "1.0.0"`).
3. **Post-Hoc Calibration**: Validation logits are used once in `ai.nlp.training.calibrate` to fit a scalar temperature \( T \in [0.50, 5.00] \) (step `0.05`) minimizing validation Negative Log-Likelihood (NLL).

---

## 2. Metric Definitions (`ai/nlp/evaluation/metrics.py`)

All metrics are implemented deterministically using NumPy only:

- **Classification Report**: Per-class Precision, Recall, F1 (`zero-division -> 0.0`), Accuracy, Macro-F1, Weighted-F1, and Confusion Matrix—computed both on raw training labels and aggregated polarity (`reliable` vs. `fake`).
- **ROC-AUC (`P(fake)`)**: Exact rank-based Mann-Whitney U statistic with average tie handling (`None` if only one class is present).
- **Expected Calibration Error (ECE)**: Top-label confidence vs. accuracy across `15` equal-width bins in `[0, 1]`.
- **Multiclass Brier Score & NLL**: Proper scoring rules measuring probability calibration quality.
- **Selective Prediction & Thresholding**: Evaluates `coverage` (fraction of samples with margin confidence `>= threshold`) and `selective_accuracy` on accepted samples. Higher thresholds reduce false-positive `potentially_fake` calls by routing ambiguous items to `uncertain`.
- **Alphabetic Token-Length Slices**: Reports accuracy and Macro-F1 across `<15`, `15-30`, `31-60`, and `>60` alphabetic tokens to surface short-text vs. long-text behavior.

---

## 3. Benchmark Results

> **Status: Not yet evaluated — populate from `eval_<split>.json`**
>
> No trained NLP credibility, media-bias, or loaded-language weights exist in this repository yet, and no fabricated benchmark numbers are reported. Run the commands in Section 4 after acquiring datasets and update this table strictly from the generated `eval_test.json` files.

| Model ID | Dataset & Split | Accuracy | Macro-F1 | Polarity Macro-F1 | ROC-AUC | ECE | Brier | Selective Acc (@0.50) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `deberta-v3-small-liar-binary` | LIAR (`test`) | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* |
| `distilroberta-fakenewsnet-binary` | FakeNewsNet (`test`) | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* |
| `deberta-v3-small-babe-loaded-language` | BABE (`test`) | *Pending* | *Pending* | *N/A* | *N/A* | *Pending* | *Pending* | *N/A* |

---

## 4. Reproducibility Commands

```powershell
. .\scripts\_common.ps1
$VenvPython = Join-Path (Get-BackendVenvDir -RepoRoot $PWD) "Scripts\python.exe"

# 1. Train
& $VenvPython -m ai.nlp.training.train_classifier --config ai/nlp/training/configs/credibility_liar_binary.yaml

# 2. Calibrate on validation split
& $VenvPython -m ai.nlp.training.calibrate --model-dir model_artifacts/nlp/deberta-v3-small-liar-binary --config ai/nlp/training/configs/credibility_liar_binary.yaml

# 3. Evaluate on test split (writes eval_test.json and eval_test.md)
& $VenvPython -m ai.nlp.evaluation.evaluate --model-dir model_artifacts/nlp/deberta-v3-small-liar-binary --config ai/nlp/training/configs/credibility_liar_binary.yaml --split test --threshold 0.50

# 4. Register evaluated artifact
& $VenvPython -m ai.nlp.training.register_model --role nlp_credibility --model-dir model_artifacts/nlp/deberta-v3-small-liar-binary
```

---

## 5. Automated Test Suite (`ai/nlp/tests/`)

The automated NLP test suite runs independently of the backend, PostgreSQL, and network access:

- **Synthetic test-only BERT fixture**: Built dynamically in `tmp_path` with random initialization (`test-tiny-random`) solely to verify tokenization, forward pass, temperature scaling, training/calibration/evaluation/registration CLI plumbing, and `NLPResult` contract compliance. It is **never** registered in `model_artifacts/registry.yaml` and its random outputs are never asserted as verdicts or reported as benchmark metrics.
- **Deterministic NER double**: Uses `spacy.blank("en")` + `entity_ruler` for repeatable geographic tagging checks, plus an optional `en_core_web_sm` test when the spaCy package is installed.
