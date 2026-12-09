"""Build a high-confidence, class-balanced training split for continual NLP fine-tuning."""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from pathlib import Path

from ai.nlp.config import REPO_ROOT
from ai.nlp.datasets.generic import load_generic_file
from ai.nlp.datasets.label_schemes import FAKENEWSNET_BINARY
from ai.nlp.datasets.liar import load_liar_split
from ai.nlp.datasets.schema import LabelScheme, TextExample
from ai.nlp.datasets.splits import remove_cross_split_duplicates

LIAR_HIGHCONF_BINARY = LabelScheme(
    name="LIAR_HIGHCONF_BINARY",
    labels=("reliable", "fake"),
    source_label_map={
        "pants-fire": "fake",
        "false": "fake",
        "barely-true": None,
        "half-true": None,
        "mostly-true": "reliable",
        "true": "reliable",
    },
)


def build_highconf_dataset(
    *,
    output_dir: Path | None = None,
    liar_train_path: Path | None = None,
    combined_dir: Path | None = None,
    news_per_class: int = 1200,
    liar_cap_per_class: int = 1200,
    seed: int = 42,
) -> Path:
    """Assemble balanced high-confidence LIAR + Gonzalo news train.tsv without valid/test leaks."""
    resolved_out = (
        output_dir
        if output_dir is not None
        else REPO_ROOT / "datasets" / "processed" / "combined_v2_highconf"
    ).resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)

    resolved_liar = (
        liar_train_path
        if liar_train_path is not None
        else REPO_ROOT / "datasets" / "raw" / "liar" / "train.tsv"
    ).resolve()
    resolved_combined = (
        combined_dir if combined_dir is not None else REPO_ROOT / "datasets" / "raw" / "combined_v2"
    ).resolve()

    liar_examples, liar_report = load_liar_split(resolved_liar, LIAR_HIGHCONF_BINARY, "train")
    liar_rel = [ex for ex in liar_examples if ex.label == "reliable"]
    liar_fake = [ex for ex in liar_examples if ex.label == "fake"]

    rng = random.Random(seed)
    rng.shuffle(liar_rel)
    rng.shuffle(liar_fake)
    liar_take = min(liar_cap_per_class, len(liar_rel), len(liar_fake))
    balanced_liar = [*liar_rel[:liar_take], *liar_fake[:liar_take]]

    combined_train_rows: list[TextExample] = []
    with (resolved_combined / "train.tsv").open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for idx, row in enumerate(reader):
            if str(row.get("source") or "").strip() != "gonzalo_fake_news":
                continue
            label = str(row.get("label") or "").strip()
            text = str(row.get("text") or "").strip()
            if label not in ("reliable", "fake") or not text:
                continue
            combined_train_rows.append(
                TextExample(
                    text=text,
                    label=label,
                    source_dataset="gonzalo_fake_news",
                    example_id=str(row.get("id") or f"gonzalo-{idx}").strip(),
                    split="train",
                )
            )

    news_rel = [ex for ex in combined_train_rows if ex.label == "reliable"]
    news_fake = [ex for ex in combined_train_rows if ex.label == "fake"]
    rng.shuffle(news_rel)
    rng.shuffle(news_fake)
    news_take = min(news_per_class, len(news_rel), len(news_fake))
    balanced_news = [*news_rel[:news_take], *news_fake[:news_take]]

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

    candidate_train = [*balanced_liar, *balanced_news]
    # Remove any train item overlapping with held-out valid/test splits.
    valid_texts = {ex.text.strip().lower() for ex in valid_examples}
    test_texts = {ex.text.strip().lower() for ex in test_examples}
    heldout_texts = valid_texts | test_texts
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

    audit = {
        "seed": seed,
        "liar_highconf_report": {
            "total_rows": liar_report.total_rows,
            "dropped_ambiguous": liar_report.dropped_by_scheme,
            "kept_highconf": liar_report.kept,
            "sampled_per_class": liar_take,
        },
        "gonzalo_news_sampled_per_class": news_take,
        "leakage_counts": leakage,
        "train_summary": {
            "total": len(clean_train),
            "labels": dict(Counter(ex.label for ex in clean_train)),
            "sources": dict(Counter(ex.source_dataset for ex in clean_train)),
        },
    }
    (resolved_out / "dataset_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return resolved_out


def main() -> None:
    """CLI entrypoint to generate high-confidence balanced training data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--news-per-class", type=int, default=1200)
    parser.add_argument("--liar-cap-per-class", type=int, default=1200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out = build_highconf_dataset(
        output_dir=args.output_dir,
        news_per_class=args.news_per_class,
        liar_cap_per_class=args.liar_cap_per_class,
        seed=args.seed,
    )
    print(f"Prepared high-confidence dataset at {out}")
    print((out / "dataset_audit.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
