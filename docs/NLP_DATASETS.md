# NLP Datasets, Label Definitions & Licensing Guide

All raw datasets are gitignored under `datasets/raw/` and must be downloaded manually by researchers in compliance with each dataset's terms of use.

---

## 1. Investigated Datasets Overview

| Dataset | Task | Content Type | Official Splits | License / Terms | Verification Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **LIAR** (Wang, ACL 2017) | Fake-news / claim credibility | Short political statements (~12.8K) from PolitiFact | `train.tsv`, `valid.tsv`, `test.tsv` | Research purposes only; PolitiFact retains underlying copyright | Verified from paper/repo terms |
| **FakeNewsNet** (Shu et al. / `KaiDMML`) | News headline / article credibility | Minimal CSVs (IDs, URLs, titles, tweet IDs) from PolitiFact & GossipCop | None (uses deterministic `hash_split` 80/10/10) | Code: **MIT**. Data redistribution restricted by X/Twitter ToS & publisher copyrights; Kaggle/Dataverse mirrors commonly cite **CC BY-NC-SA 4.0** | Verify mirror terms before redistribution |
| **BABE** (Spinde et al., EMNLP-Findings 2021) | Loaded-language / lexical bias | Sentence-level news excerpts (`mediabiasgroup/BABE`) | None (split via `hash_split` or user splits) | **CC BY-NC 4.0** (non-commercial) | Verified from HF dataset card |
| **AllSides-derived 3-way Bias Corpora** | Political slant (`left`/`center`/`right`) | Article or headline text | Varies by release | **Unverified — confirm before use** | Confirm source license before downloading |
| **WELFake / ISOT** | Long-form news credibility | Full-text news articles | None | **Unverified — confirm before use** | Confirm source license and leakage risks before use |

> **Academic / Non-Commercial FYP Implication**: Because LIAR ("research purposes only"), BABE (`CC BY-NC 4.0`), and FakeNewsNet restrict commercial use or raw redistribution, trained checkpoints derived from them are strictly for academic FYP evaluation and must not be redistributed commercially.

---

## 2. LIAR Dataset Specification (`ai/nlp/datasets/liar.py`)

- **Source**: Wang (2017), *"Liar, Liar Pants on Fire": A New Benchmark Dataset for Fake News Detection*, ACL 2017 (`https://www.cs.ucsb.edu/~william/data/liar_dataset.zip`).
- **Reported split sizes (Wang, 2017)**: `10,269` train / `1,284` validation / `1,283` test statements (not independently verified locally because raw files are not bundled).
- **14 TSV Columns**:
  `[0]` ID, `[1]` Label, `[2]` Statement, `[3]` Subject(s), `[4]` Speaker, `[5]` Job title, `[6]` State, `[7]` Party, `[8..12]` Speaker historical credit counts (`barely_true`, `false`, `half_true`, `mostly_true`, `pants_on_fire`), `[13]` Context/venue.
- **Leakage Guardrail**: `load_liar_split()` reads **only column `[2]` (statement)** and ignores speaker credit-history counts (`[8..12]`), preventing the model from memorizing speaker history instead of linguistic signals.

### Label Schemes (`ai/nlp/datasets/label_schemes.py`)

| Raw LIAR Label | PolitiFact Meaning | `LIAR_BINARY` | `LIAR_BINARY_INCLUSIVE` | `LIAR_SIXWAY` (Polarity) |
| :--- | :--- | :--- | :--- | :--- |
| `pants-fire` | Not accurate & makes ridiculous claim | `fake` | `fake` | `pants-fire` (`fake`) |
| `false` | Not accurate | `fake` | `fake` | `false` (`fake`) |
| `barely-true` | Element of truth, ignores critical facts | `fake` | `fake` | `barely-true` (`fake`) |
| `half-true` | Partially accurate, leaves out context | *dropped* (`None`) | `reliable` | `half-true` (`reliable`*) |
| `mostly-true` | Accurate, needs clarification | `reliable` | `reliable` | `mostly-true` (`reliable`) |
| `true` | Accurate with nothing significant missing | `reliable` | `reliable` | `true` (`reliable`) |

*\*Note: Mapping `half-true` to `"reliable"` in `LIAR_SIXWAY` polarity is a documented modeling choice to separate clearly deceptive tiers (`pants-fire`, `false`, `barely-true`) from partially or mostly accurate claims; users should inspect `predicted_label` alongside `verdict`.*

---

## 3. FakeNewsNet Minimal CSVs (`ai/nlp/datasets/fakenewsnet.py`)

- **Expected files** in `datasets/raw/fakenewsnet/`:
  - `politifact_fake.csv` (`fake`)
  - `politifact_real.csv` (`reliable`)
  - `gossipcop_fake.csv` (`fake`)
  - `gossipcop_real.csv` (`reliable`)
- **Columns**: `id`, `news_url` (or `url`), `title`, `tweet_ids`.
- **Headline-only scope**: Because full article HTML and tweets require external crawling/hydration subject to X/Twitter Developer Terms and publisher copyrights, `load_fakenewsnet_dir()` classifies only normalized `title` strings and uses deterministic `hash_split(..., seed=42)` (80% train / 10% valid / 10% test).

---

## 4. BABE & Generic Corpora (`ai/nlp/datasets/generic.py`)

- **`BABE_BINARY`**: Maps `"0"`, `"non-biased"`, `"non_biased"`, `"not_biased"` → `"non_biased"`; `"1"`, `"biased"` → `"biased"`; `"no agreement"` → *dropped* (`None`).
- **`BIAS_3WAY`**: Maps `"left"`/`"0"` → `"left"`, `"center"`/`"centre"`/`"1"` → `"center"`, `"right"`/`"2"` → `"right"`.
- **Deduplication & Cross-Split Leakage Removal (`ai/nlp/datasets/splits.py`)**: All training/evaluation CLIs apply `text_fingerprint` (SHA-1 of normalized lowercased text) to remove duplicate texts within `train` and drop any `valid` or `test` examples overlapping earlier splits.

---

## 5. Manual Download Placement

Place manually downloaded datasets under the gitignored `datasets/raw/` directory:

```text
datasets/raw/
├── liar/
│   ├── train.tsv
│   ├── valid.tsv
│   └── test.tsv
├── fakenewsnet/
│   ├── politifact_fake.csv
│   ├── politifact_real.csv
│   ├── gossipcop_fake.csv
│   └── gossipcop_real.csv
├── babe/
│   └── babe.csv
└── media_bias/
    ├── train.jsonl
    ├── valid.jsonl
    └── test.jsonl
```
