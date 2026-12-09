"""Build a multi-length, class-balanced dataset eliminating short-news length bias."""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

from ai.nlp.config import REPO_ROOT
from ai.nlp.datasets.generic import load_generic_file
from ai.nlp.datasets.label_schemes import FAKENEWSNET_BINARY
from ai.nlp.datasets.liar import load_liar_split
from ai.nlp.datasets.schema import TextExample
from ai.nlp.datasets.splits import remove_cross_split_duplicates
from ai.nlp.preprocessing.text import count_alphabetic_tokens, normalize_text
from ai.nlp.training.prepare_highconf_dataset import LIAR_HIGHCONF_BINARY

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT_RE.split(normalize_text(text)) if s.strip()]


def _crop_to_word_range(
    text: str,
    *,
    min_words: int = 18,
    max_words: int = 44,
    skip_lead: bool = False,
) -> str | None:
    """Crop an article cleanly at sentence boundaries (or word boundaries) to 18-44 words."""
    sentences = _split_sentences(text)
    if not sentences:
        return None

    start_idx = 1 if (skip_lead and len(sentences) >= 3) else 0
    selected: list[str] = []
    word_count = 0
    for sent in sentences[start_idx:]:
        sent_words = count_alphabetic_tokens(sent)
        if not selected:
            selected.append(sent)
            word_count = sent_words
            if word_count >= min_words:
                break
        elif word_count + sent_words <= max_words:
            selected.append(sent)
            word_count += sent_words
            if word_count >= min_words:
                break
        else:
            break

    candidate = " ".join(selected).strip()
    n_words = count_alphabetic_tokens(candidate)
    if n_words > max_words:
        words = candidate.split()
        trimmed: list[str] = []
        for tok in words:
            if count_alphabetic_tokens(" ".join([*trimmed, tok])) > max_words:
                break
            trimmed.append(tok)
        candidate = " ".join(trimmed).strip()
        if candidate and candidate[-1] not in ".!?":
            candidate = candidate.rstrip(",;:") + "."
        n_words = count_alphabetic_tokens(candidate)

    if min_words <= n_words <= max_words:
        return candidate
    return None


def _load_gonzalo_rows(tsv_path: Path) -> list[TextExample]:
    rows: list[TextExample] = []
    with tsv_path.open("r", encoding="utf-8", newline="") as handle:
        for idx, row in enumerate(csv.DictReader(handle, delimiter="\t")):
            if str(row.get("source") or "").strip() != "gonzalo_fake_news":
                continue
            label = str(row.get("label") or "").strip()
            text = str(row.get("text") or "").strip()
            if label not in ("reliable", "fake") or not text:
                continue
            rows.append(
                TextExample(
                    text=text,
                    label=label,
                    source_dataset="gonzalo_fake_news",
                    example_id=str(row.get("id") or f"gonzalo-{idx}").strip(),
                    split=str(row.get("split") or "train").strip(),
                )
            )
    return rows


def _length_bucket(text: str) -> str:
    n = count_alphabetic_tokens(text)
    if n < 15:
        return "<15"
    if n <= 30:
        return "15-30"
    if n <= 60:
        return "31-60"
    return ">60"


def build_multilength_dataset(
    *,
    output_dir: Path | None = None,
    combined_dir: Path | None = None,
    liar_train_path: Path | None = None,
    full_per_class: int = 800,
    short_per_class: int = 1000,
    liar_per_class: int = 600,
    valid_short_per_class: int = 400,
    seed: int = 42,
) -> Path:
    """Create multi-length balanced train.tsv and held-out valid_short_news.tsv."""
    resolved_out = (
        output_dir
        if output_dir is not None
        else REPO_ROOT / "datasets" / "processed" / "combined_v2_multilength"
    ).resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)

    resolved_combined = (
        combined_dir if combined_dir is not None else REPO_ROOT / "datasets" / "raw" / "combined_v2"
    ).resolve()
    resolved_liar = (
        liar_train_path
        if liar_train_path is not None
        else REPO_ROOT / "datasets" / "raw" / "liar" / "train.tsv"
    ).resolve()

    rng = random.Random(seed)
    gonzalo_train = _load_gonzalo_rows(resolved_combined / "train.tsv")

    full_by_cls: dict[str, list[TextExample]] = {"reliable": [], "fake": []}
    short_by_cls: dict[str, list[TextExample]] = {"reliable": [], "fake": []}

    for cls_name in ("reliable", "fake"):
        long_pool = [
            ex
            for ex in gonzalo_train
            if ex.label == cls_name and count_alphabetic_tokens(ex.text) > 60
        ]
        rng.shuffle(long_pool)
        full_selected = long_pool[:full_per_class]
        full_by_cls[cls_name].extend(full_selected)

        used_ids = {ex.example_id for ex in full_selected}
        crop_pool = [
            ex for ex in gonzalo_train if ex.example_id not in used_ids and ex.label == cls_name
        ]
        rng.shuffle(crop_pool)

        half_short = short_per_class // 2
        lead_crops: list[TextExample] = []
        body_crops: list[TextExample] = []
        for ex in crop_pool:
            if len(lead_crops) < half_short:
                cropped = _crop_to_word_range(ex.text, skip_lead=False)
                if cropped is not None:
                    lead_crops.append(
                        TextExample(
                            text=cropped,
                            label=cls_name,
                            source_dataset="gonzalo_short_lead",
                            example_id=f"{ex.example_id}-lead",
                            split="train",
                        )
                    )
                    continue
            if len(body_crops) < (short_per_class - half_short):
                cropped = _crop_to_word_range(ex.text, skip_lead=True)
                if cropped is not None:
                    body_crops.append(
                        TextExample(
                            text=cropped,
                            label=cls_name,
                            source_dataset="gonzalo_short_body",
                            example_id=f"{ex.example_id}-body",
                            split="train",
                        )
                    )
            if len(lead_crops) >= half_short and len(body_crops) >= (short_per_class - half_short):
                break
        short_by_cls[cls_name].extend([*lead_crops, *body_crops])

    liar_examples, _ = load_liar_split(resolved_liar, LIAR_HIGHCONF_BINARY, "train")
    liar_balanced: list[TextExample] = []
    for cls_name in ("reliable", "fake"):
        pool = [ex for ex in liar_examples if ex.label == cls_name]
        rng.shuffle(pool)
        liar_balanced.extend(pool[:liar_per_class])

    valid_examples, _ = load_generic_file(
        resolved_combined / "valid.tsv",
        text_field="text",
        label_field="label",
        split_field="split",
        id_field="id",
        source_dataset="combined_v2",
        scheme=FAKENEWSNET_BINARY,
        default_split="valid",
    )
    test_examples, _ = load_generic_file(
        resolved_combined / "test.tsv",
        text_field="text",
        label_field="label",
        split_field="split",
        id_field="id",
        source_dataset="combined_v2",
        scheme=FAKENEWSNET_BINARY,
        default_split="test",
    )

    candidate_train = [
        *full_by_cls["reliable"],
        *full_by_cls["fake"],
        *short_by_cls["reliable"],
        *short_by_cls["fake"],
        *liar_balanced,
    ]
    heldout_texts = {ex.text.strip().lower() for ex in (*valid_examples, *test_examples)}
    filtered_train = [ex for ex in candidate_train if ex.text.strip().lower() not in heldout_texts]
    clean_train, _, _, leakage = remove_cross_split_duplicates(
        filtered_train,
        valid_examples,
        test_examples,
    )
    rng.shuffle(clean_train)

    train_path = resolved_out / "train.tsv"
    with train_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["id", "text", "label", "split", "source"])
        for ex in clean_train:
            flat_text = ex.text.replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
            writer.writerow([ex.example_id, flat_text, ex.label, "train", ex.source_dataset])

    # Build held-out short-news validation diagnostic slice from combined_v2/valid.tsv.
    gonzalo_valid = _load_gonzalo_rows(resolved_combined / "valid.tsv")
    valid_short: list[TextExample] = []
    for cls_name in ("reliable", "fake"):
        v_pool = [
            ex
            for ex in gonzalo_valid
            if ex.label == cls_name and count_alphabetic_tokens(ex.text) > 60
        ]
        rng.shuffle(v_pool)
        count_taken = 0
        for idx, ex in enumerate(v_pool):
            cropped = _crop_to_word_range(ex.text, skip_lead=(idx % 2 == 1))
            if cropped is None:
                continue
            valid_short.append(
                TextExample(
                    text=cropped,
                    label=cls_name,
                    source_dataset="gonzalo_valid_short",
                    example_id=f"{ex.example_id}-vshort",
                    split="valid",
                )
            )
            count_taken += 1
            if count_taken >= valid_short_per_class:
                break

    valid_short_path = resolved_out / "valid_short_news.tsv"
    with valid_short_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["id", "text", "label", "split", "source"])
        for ex in valid_short:
            flat_text = ex.text.replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
            writer.writerow([ex.example_id, flat_text, ex.label, "valid", ex.source_dataset])

    audit = {
        "seed": seed,
        "leakage_counts": leakage,
        "train_summary": {
            "total": len(clean_train),
            "labels": dict(Counter(ex.label for ex in clean_train)),
            "sources": dict(Counter(ex.source_dataset for ex in clean_train)),
            "length_by_label": {
                f"{b}:{lbl}": sum(
                    1 for ex in clean_train if _length_bucket(ex.text) == b and ex.label == lbl
                )
                for b in ("<15", "15-30", "31-60", ">60")
                for lbl in ("reliable", "fake")
            },
        },
        "valid_short_news_summary": {
            "total": len(valid_short),
            "labels": dict(Counter(ex.label for ex in valid_short)),
        },
    }
    (resolved_out / "dataset_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return resolved_out


def main() -> None:
    """CLI entrypoint to generate multi-length balanced training and diagnostic data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out = build_multilength_dataset(output_dir=args.output_dir, seed=args.seed)
    print(f"Prepared multilength dataset at {out}")
    print((out / "dataset_audit.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
