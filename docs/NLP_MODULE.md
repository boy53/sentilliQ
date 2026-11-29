# NLP Intelligence Module (`ai/nlp/`)

## 1. Purpose & Scope Disclaimer

> **Important Scope Guardrail**: `ai/nlp/` produces **probabilistic linguistic pattern indicators, political framing estimates, and named entity extractions**. Its scores reflect correlations learned from training corpora—they are **not** real-time fact verification or truth arbitration.

The NLP module operates solely on English text (user-submitted text, OCR-extracted text, or both combined) and returns a strict `NLPResult` contract (`shared/contracts/nlp.py`). **No trained fake-news or bias checkpoints are shipped or fabricated.** Out of the box, `model_artifacts/registry.yaml` is empty (`models: {}`), so classification reports `status: "unavailable_model"` until you download or fine-tune and explicitly register checkpoints.

---

## 2. Package Architecture

```text
ai/nlp/
├── config.py                 # NLPConfig (roles, thresholds, token limits, NER defaults)
├── preprocessing/
│   ├── text.py               # NFKC normalization, URL stripping, sentence offsets, provenance
│   └── tokenization.py       # Dynamic batch tokenization & full token counting
├── models/
│   ├── errors.py             # NLPModelUnavailableError, ModelIntegrityError, ModelCardError
│   ├── model_card.py         # NLPModelCard (model_card.json schema & task mappings)
│   ├── loader.py             # Local-only Transformers loader with SHA-256 verification
│   ├── ner.py                # SpacyEntityExtractor (GPE, LOC, FAC geographic tagging)
│   └── download.py           # Explicit CLI for verified pretrained baseline downloads
├── datasets/
│   ├── schema.py             # TextExample, LabelScheme, LoadReport
│   ├── label_schemes.py      # LIAR_BINARY, LIAR_SIXWAY, FAKENEWSNET_BINARY, BIAS_3WAY, BABE_BINARY
│   ├── liar.py               # 14-column TSV loader (statement text only; excludes speaker counts)
│   ├── fakenewsnet.py        # Minimal CSV title loader + deterministic SHA-256 hash splits
│   ├── generic.py            # Configurable CSV/TSV/JSONL loader
│   └── splits.py             # Fingerprint deduplication & cross-split leakage removal
├── inference/
│   ├── decision.py           # Margin confidence, verdict rules, bias slant aggregation
│   ├── explain.py            # Leave-one-sentence-out occlusion attribution
│   └── service.py            # NLPService implementing NLPServiceProtocol (lazy loading)
├── training/
│   ├── configs/              # YAML recipes for LIAR, FakeNewsNet, BABE, and 3-way bias
│   ├── config.py             # TrainingConfig schema & YAML loader
│   ├── dataset_loader.py     # Unified split loader + leakage stripper
│   ├── train_classifier.py   # Plain PyTorch fine-tuning loop (AdamW, warmup, early stopping)
│   ├── calibrate.py          # Validation NLL temperature scaling
│   └── register_model.py     # Explicit CLI writing SHA-256-verified entries to registry.yaml
├── evaluation/
│   ├── metrics.py            # NumPy-only confusion matrix, P/R/F1, ROC-AUC, ECE, Brier, selective
│   └── evaluate.py           # Offline evaluation CLI generating JSON & Markdown reports
└── tests/                    # Self-contained unit & smoke tests (no network, no real weights)
```

---

## 3. Data Flow & Guardrails

1. **Input Preparation (`prepare_input`)**: Applies Unicode NFKC normalization, removes zero-width characters and URLs, collapses extraneous whitespace without lowercasing, tracks `"user_text"` vs. `"ocr_text"` character segments, truncates at `max_input_chars` (`20,000`), and counts alphabetic tokens (`[^\W\d_]+`).
2. **Named Entity Recognition (`SpacyEntityExtractor`)**: Runs independently of the credibility classifier across **every** status. Tags `GPE`, `LOC`, and `FAC` entities with `is_geographic=True` and `location_entity_type`. Because standard spaCy statistical NER pipelines do not expose calibrated per-entity probabilities, `NamedEntity.confidence` is `None`.
3. **Minimum Token Gate (`< 15` alphabetic tokens)**: Returns `status="insufficient_input"` and `verdict="insufficient_information"` without invoking classifiers.
4. **Credibility Classification (`nlp_credibility`)**: Loads local-only weights verified via `model_card.json` and optional `weights_sha256`. Emits `unavailable_model` if no model is registered.
5. **Optional Media Bias (`nlp_media_bias`) & Loaded Language (`nlp_loaded_language`)**: Run only when credibility prediction succeeds. `MediaBiasPrediction.loaded_language_score` remains `null` when no loaded-language model is registered. `sensationalism_score` remains `null` until a dedicated model is registered.
6. **Sentence Attribution (`sentence_occlusion_spans`)**: For multi-sentence predictive inputs, computes batched leave-one-sentence-out probability drops (`signal_type="misinformation_risk"`). These are model feature attributions—not factual evidence.

---

## 4. Status, Verdict & Confidence Math

### 4.1 `ModuleStatus` & `NLPVerdict` Contract

| `ModuleStatus` | `NLPVerdict` | `credibility` | `entities` | Condition |
| :--- | :--- | :--- | :--- | :--- |
| `success` | `potentially_fake` \| `potentially_reliable` \| `uncertain` | Present | Present | `alphabetic_token_count >= 15` and `confidence >= 0.50` |
| `low_confidence` | `uncertain` | Present | Present | `alphabetic_token_count >= 15` and `confidence < 0.50` |
| `insufficient_input` | `insufficient_information` | `null` | Present | `alphabetic_token_count < 15` |
| `unavailable_model` | `null` | `null` | Present | No valid model registered for `nlp_credibility` |
| `failure` | `null` | `null` | Present | Unhandled runtime error during credibility inference |
| `processing` / `missing_results` | `null` | `null` | Present | Pending or skipped upstream |

### 4.2 Margin Confidence, Thresholds & Risk Tiers

Every credibility `model_card.json` maps every training label to a polarity (`"fake"` or `"reliable"`):

- **Fake probability mass**: \( P(\text{fake}) = \sum_{l:\,\text{polarity}(l)=\text{fake}} p_l \)
- **Reliable probability mass**: \( P(\text{reliable}) = \sum_{l:\,\text{polarity}(l)=\text{reliable}} p_l \)
- **Margin confidence**: \( \text{confidence} = |P(\text{fake}) - P(\text{reliable})| \) (for binary models, \( |2p - 1| \)).
- **Uncertainty rule**: If `confidence < decision_confidence_threshold` (default `0.50`, configurable in `[0.50, 0.99]`), `verdict` is **`uncertain`** and `risk_tier` is `moderate`. **Low-confidence predictions can never output `potentially_fake`.**
- Otherwise, `P(fake) > P(reliable)` yields `potentially_fake` (`risk_tier = "high"`), and `P(reliable) >= P(fake)` yields `potentially_reliable` (`risk_tier = "low"`).
- Raw training-label provenance is always preserved in `predicted_label` and `label_probabilities`.

---

## 5. Pretrained Model Research Summary

| Model / Package | Task / Role | Architecture / Notes | License |
| :--- | :--- | :--- | :--- |
| `microsoft/deberta-v3-small` | Base encoder for credibility & loaded-language fine-tuning | 6 layers, 768 hidden, ~44M backbone + ~98M SentencePiece embedding params; requires `sentencepiece` + `protobuf` | **MIT** |
| `distilroberta-base` | Lightweight base encoder alternative | Distilled RoBERTa base; fast CPU fine-tuning/inference | **Apache-2.0** |
| `bert-base-cased` | Tokenizer / base encoder | Cased English BERT base | **Apache-2.0** |
| `bucketresearch/politicalBiasBERT` | Optional baseline `nlp_media_bias` | BERT fine-tuned on political text; verified HF `config.json` & card: `0=left`, `1=center`, `2=right`; loads tokenizer from `bert-base-cased` (training corpus details unspecified) | **MIT** (per HF model card) |
| spaCy `en_core_web_sm` (`3.8.0`) | Default `nlp_ner` pipeline | OntoNotes 5 NER labels (`GPE`, `LOC`, `FAC`, `ORG`, `PERSON`, etc.) | **MIT** |

---

## 6. CLI Workflows (`model_artifacts/registry.yaml`)

Runtime inference enforces `local_files_only=True` and never downloads weights automatically.

1. **Optional baseline bias download**:
   ```powershell
   & $VenvPython -m ai.nlp.models.download --preset political-bias-bert
   ```
2. **Fine-tune a credibility classifier**:
   ```powershell
   & $VenvPython -m ai.nlp.training.train_classifier --config ai/nlp/training/configs/credibility_liar_binary.yaml
   ```
3. **Calibrate temperature on validation split**:
   ```powershell
   & $VenvPython -m ai.nlp.training.calibrate --model-dir model_artifacts/nlp/deberta-v3-small-liar-binary --config ai/nlp/training/configs/credibility_liar_binary.yaml
   ```
4. **Evaluate on test split (writes `eval_test.json` and `eval_test.md`)**:
   ```powershell
   & $VenvPython -m ai.nlp.evaluation.evaluate --model-dir model_artifacts/nlp/deberta-v3-small-liar-binary --config ai/nlp/training/configs/credibility_liar_binary.yaml --split test
   ```
5. **Register evaluated artifact in `model_artifacts/registry.yaml`**:
   ```powershell
   & $VenvPython -m ai.nlp.training.register_model --role nlp_credibility --model-dir model_artifacts/nlp/deberta-v3-small-liar-binary
   ```

---

## 7. Known Limitations

- **Domain shift**: LIAR contains short political statements (~15–30 tokens), whereas news articles and long posts exceed `120` alphabetic tokens (flagged with `long_input_exceeds_short_claim_training_domain`).
- **English scope**: Preprocessing, token counting, and NER target English inputs only.
- **No pre-trained credibility weights shipped**: `registry.yaml` ships empty until a checkpoint is trained, evaluated, and registered.
