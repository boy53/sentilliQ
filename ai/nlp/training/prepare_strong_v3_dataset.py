"""Build a clean, multi-domain, multi-length, shortcut-debiased credibility dataset."""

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
from ai.nlp.training.prepare_multilength_dataset import (
    _crop_to_word_range,
    _length_bucket,
    _load_gonzalo_rows,
)

_NORM_KEY_RE = re.compile(r"[^\W_]+")


def _canonical_key(text: str) -> str:
    return " ".join(_NORM_KEY_RE.findall(text.casefold()))


def _shortcut_debias_variant(text: str) -> str:
    """Lowercase and soften sensational punctuation so models ignore surface casing cues."""
    lowered = text.lower()
    lowered = re.sub(r"!+", ".", lowered)
    return normalize_text(lowered)


def _sensational_surface_variant(text: str, mode: int) -> str:
    """Apply sensational casing/punctuation to reliable text without altering semantics."""
    cleaned = normalize_text(text)
    if mode % 3 == 0:
        return cleaned.upper().rstrip(".!?") + "!!"
    if mode % 3 == 1:
        parts = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)
        if len(parts) == 2:
            return f"{parts[0].upper()} {parts[1].rstrip('.!?')}!"
        return cleaned.upper().rstrip(".!?") + "!"
    return cleaned.rstrip(".!?") + "!!"


def _calm_surface_variant(text: str, mode: int) -> str:
    """Normalize sensational fake text into calm lowercase or sentence-cased prose."""
    cleaned = re.sub(r"!+", ".", normalize_text(text))
    if mode % 2 == 0:
        return cleaned.lower()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned.lower()) if s.strip()]
    return " ".join(s[0].upper() + s[1:] if len(s) > 1 else s.upper() for s in sentences)


def _load_averitec_keys(benchmarks_dir: Path) -> set[str]:
    keys: set[str] = set()
    av_dir = benchmarks_dir / "averitec_splits"
    for name in ("averitec_tune.json", "averitec_heldout.json", "averitec_diagnostic60.json"):
        path = av_dir / name
        if path.is_file():
            for row in json.loads(path.read_text(encoding="utf-8")):
                claim = str(row.get("claim") or "").strip()
                if claim:
                    keys.add(_canonical_key(claim))
    return keys


def _write_tsv(path: Path, items: list[TextExample], split_label: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["id", "text", "label", "split", "source"])
        for ex in items:
            flat_text = ex.text.replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
            writer.writerow([ex.example_id, flat_text, ex.label, split_label, ex.source_dataset])


def build_strong_v3_dataset(
    *,
    output_dir: Path | None = None,
    liar2_train_path: Path | None = None,
    combined_dir: Path | None = None,
    benchmarks_dir: Path | None = None,
    liar2_per_class: int = 4500,
    liar_highconf_per_class: int = 0,
    full_news_per_class: int = 2200,
    short_news_per_class: int = 2000,
    medium_news_per_class: int = 800,
    debias_per_class: int = 350,
    short_debias_per_class: int = 0,
    liar2_debias_per_class: int = 0,
    bidirectional_debias: bool = False,
    balance_valid_liar2: bool = False,
    max_combined_valid_per_class: int | None = None,
    seed: int = 42,
) -> Path:
    """Assemble leakage-free multi-domain + multi-length + case-debiased splits."""
    resolved_out = (
        output_dir
        if output_dir is not None
        else REPO_ROOT / "datasets" / "processed" / "credibility_strong_v3"
    ).resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)

    resolved_liar2 = (
        liar2_train_path
        if liar2_train_path is not None
        else REPO_ROOT / "datasets" / "processed" / "liar2_commercial" / "train.tsv"
    ).resolve()
    resolved_combined = (
        combined_dir if combined_dir is not None else REPO_ROOT / "datasets" / "raw" / "combined_v2"
    ).resolve()
    resolved_bm = (
        benchmarks_dir if benchmarks_dir is not None else REPO_ROOT / "datasets" / "benchmarks"
    ).resolve()

    rng = random.Random(seed)

    # Load all held-out evaluation splits so zero overlap ever leaks into training.
    valid_combined, _ = load_generic_file(
        resolved_combined / "valid.tsv",
        text_field="text",
        label_field="label",
        split_field="split",
        id_field="id",
        source_dataset="combined_v2",
        scheme=FAKENEWSNET_BINARY,
        default_split="valid",
    )
    test_combined, _ = load_generic_file(
        resolved_combined / "test.tsv",
        text_field="text",
        label_field="label",
        split_field="split",
        id_field="id",
        source_dataset="combined_v2",
        scheme=FAKENEWSNET_BINARY,
        default_split="test",
    )
    liar2_valid, _ = load_generic_file(
        resolved_bm / "nlp_independent" / "liar2_valid.tsv",
        text_field="text",
        label_field="label",
        id_field=None,
        source_dataset="liar2_valid",
        scheme=FAKENEWSNET_BINARY,
        default_split="valid",
    )
    liar2_test, _ = load_generic_file(
        resolved_bm / "nlp_independent" / "liar2_test.tsv",
        text_field="text",
        label_field="label",
        id_field=None,
        source_dataset="liar2_test",
        scheme=FAKENEWSNET_BINARY,
        default_split="test",
    )

    short_valid_path = (
        REPO_ROOT / "datasets" / "processed" / "combined_v2_multilength" / "valid_short_news.tsv"
    )
    short_valid: list[TextExample] = []
    if short_valid_path.is_file():
        short_valid, _ = load_generic_file(
            short_valid_path,
            text_field="text",
            label_field="label",
            split_field="split",
            id_field="id",
            source_dataset="gonzalo_valid_short",
            scheme=FAKENEWSNET_BINARY,
            default_split="valid",
        )

    blocked_keys: set[str] = _load_averitec_keys(resolved_bm)
    for split_items in (valid_combined, test_combined, liar2_valid, liar2_test, short_valid):
        for ex in split_items:
            blocked_keys.add(_canonical_key(ex.text))

    # 1. Sample balanced LIAR2 claims.
    liar2_all, _ = load_generic_file(
        resolved_liar2,
        text_field="text",
        label_field="label",
        id_field=None,
        source_dataset="liar2_apache2",
        scheme=FAKENEWSNET_BINARY,
        default_split="train",
    )
    liar2_selected: list[TextExample] = []
    liar2_debias_variants: list[TextExample] = []
    for cls_name in ("reliable", "fake"):
        pool = [
            ex
            for ex in liar2_all
            if ex.label == cls_name and _canonical_key(ex.text) not in blocked_keys
        ]
        rng.shuffle(pool)
        liar2_selected.extend(pool[:liar2_per_class])
        if liar2_debias_per_class > 0:
            debias_liar_pool = pool[liar2_per_class : liar2_per_class + liar2_debias_per_class]
            for idx, ex in enumerate(debias_liar_pool):
                transformed = (
                    _sensational_surface_variant(ex.text, idx)
                    if (bidirectional_debias and cls_name == "reliable")
                    else _calm_surface_variant(ex.text, idx)
                    if bidirectional_debias
                    else _shortcut_debias_variant(ex.text)
                )
                if transformed and count_alphabetic_tokens(transformed) >= 8:
                    liar2_debias_variants.append(
                        TextExample(
                            text=transformed,
                            label=cls_name,
                            source_dataset="liar2_style_debiased",
                            example_id=f"{ex.example_id}-liar-debias-{idx}",
                            split="train",
                        )
                    )

    # 2. Sample disjoint full, medium, and short news from GonzaloA/fake_news train.
    gonzalo_train = _load_gonzalo_rows(resolved_combined / "train.tsv")
    news_selected: list[TextExample] = []
    debias_variants: list[TextExample] = []

    for cls_name in ("reliable", "fake"):
        long_pool = [
            ex
            for ex in gonzalo_train
            if ex.label == cls_name
            and count_alphabetic_tokens(ex.text) > 60
            and _canonical_key(ex.text) not in blocked_keys
        ]
        rng.shuffle(long_pool)
        full_chosen = long_pool[:full_news_per_class]
        news_selected.extend(full_chosen)

        debias_pool = long_pool[full_news_per_class : full_news_per_class + debias_per_class]
        for idx, ex in enumerate(debias_pool):
            debiased = (
                _sensational_surface_variant(ex.text, idx)
                if (bidirectional_debias and cls_name == "reliable")
                else _calm_surface_variant(ex.text, idx)
                if bidirectional_debias
                else _shortcut_debias_variant(ex.text)
            )
            if debiased and count_alphabetic_tokens(debiased) >= 12:
                debias_variants.append(
                    TextExample(
                        text=debiased,
                        label=cls_name,
                        source_dataset="gonzalo_case_debiased",
                        example_id=f"{ex.example_id}-debias-{idx}",
                        split="train",
                    )
                )

        used_ids = {ex.example_id for ex in (*full_chosen, *debias_pool)}
        crop_pool = [
            ex
            for ex in gonzalo_train
            if ex.label == cls_name
            and ex.example_id not in used_ids
            and _canonical_key(ex.text) not in blocked_keys
        ]
        rng.shuffle(crop_pool)

        short_taken: list[TextExample] = []
        medium_taken: list[TextExample] = []
        short_debias_taken: list[TextExample] = []
        for idx, ex in enumerate(crop_pool):
            if len(short_taken) < short_news_per_class:
                cropped = _crop_to_word_range(
                    ex.text,
                    min_words=16,
                    max_words=44,
                    skip_lead=(idx % 2 == 1),
                )
                if cropped is not None and _canonical_key(cropped) not in blocked_keys:
                    short_taken.append(
                        TextExample(
                            text=cropped,
                            label=cls_name,
                            source_dataset="gonzalo_short_crop",
                            example_id=f"{ex.example_id}-short",
                            split="train",
                        )
                    )
                    continue
            if len(medium_taken) < medium_news_per_class:
                cropped_med = _crop_to_word_range(
                    ex.text,
                    min_words=45,
                    max_words=95,
                    skip_lead=(idx % 2 == 1),
                )
                if cropped_med is not None and _canonical_key(cropped_med) not in blocked_keys:
                    medium_taken.append(
                        TextExample(
                            text=cropped_med,
                            label=cls_name,
                            source_dataset="gonzalo_medium_crop",
                            example_id=f"{ex.example_id}-med",
                            split="train",
                        )
                    )
                    continue
            if len(short_debias_taken) < short_debias_per_class:
                cropped_deb = _crop_to_word_range(
                    ex.text,
                    min_words=16,
                    max_words=50,
                    skip_lead=(idx % 2 == 1),
                )
                if cropped_deb is not None and _canonical_key(cropped_deb) not in blocked_keys:
                    styled = (
                        _sensational_surface_variant(cropped_deb, len(short_debias_taken))
                        if (bidirectional_debias and cls_name == "reliable")
                        else _calm_surface_variant(cropped_deb, len(short_debias_taken))
                        if bidirectional_debias
                        else _shortcut_debias_variant(cropped_deb)
                    )
                    short_debias_taken.append(
                        TextExample(
                            text=styled,
                            label=cls_name,
                            source_dataset="gonzalo_short_style_debiased",
                            example_id=f"{ex.example_id}-short-debias",
                            split="train",
                        )
                    )
            if (
                len(short_taken) >= short_news_per_class
                and len(medium_taken) >= medium_news_per_class
                and len(short_debias_taken) >= short_debias_per_class
            ):
                break
        news_selected.extend([*short_taken, *medium_taken, *short_debias_taken])

    candidate_train = [
        *liar2_selected,
        *liar2_debias_variants,
        *news_selected,
        *debias_variants,
    ]
    if liar_highconf_per_class > 0:
        raw_liar_train = REPO_ROOT / "datasets" / "raw" / "liar" / "train.tsv"
        if raw_liar_train.is_file():
            liar_hc_all, _ = load_liar_split(raw_liar_train, LIAR_HIGHCONF_BINARY, "train")
            for cls_name in ("reliable", "fake"):
                hc_pool = [
                    ex
                    for ex in liar_hc_all
                    if ex.label == cls_name and _canonical_key(ex.text) not in blocked_keys
                ]
                rng.shuffle(hc_pool)
                candidate_train.extend(hc_pool[:liar_highconf_per_class])

    # Build multi-domain validation split (combined_v2 valid + liar2_valid, zero test overlap).
    test_blocked = {_canonical_key(ex.text) for ex in (*test_combined, *liar2_test)}
    valid_comb_filtered = [
        ex for ex in valid_combined if _canonical_key(ex.text) not in test_blocked
    ]
    if max_combined_valid_per_class is not None:
        sampled_comb: list[TextExample] = []
        for cls_name in ("reliable", "fake"):
            cls_items = [ex for ex in valid_comb_filtered if ex.label == cls_name]
            rng.shuffle(cls_items)
            sampled_comb.extend(cls_items[:max_combined_valid_per_class])
        valid_comb_filtered = sampled_comb

    valid_liar_filtered = [ex for ex in liar2_valid if _canonical_key(ex.text) not in test_blocked]
    if balance_valid_liar2:
        rel_liar = [ex for ex in valid_liar_filtered if ex.label == "reliable"]
        fak_liar = [ex for ex in valid_liar_filtered if ex.label == "fake"]
        cap = min(len(rel_liar), len(fak_liar))
        rng.shuffle(rel_liar)
        rng.shuffle(fak_liar)
        valid_liar_filtered = [*rel_liar[:cap], *fak_liar[:cap]]

    valid_pool = [*valid_comb_filtered, *valid_liar_filtered]
    clean_train, clean_valid, clean_test, leakage = remove_cross_split_duplicates(
        candidate_train,
        valid_pool,
        [*test_combined, *liar2_test],
    )
    # Keep test.tsv strictly matching combined_v2/test.tsv for direct comparability.
    final_test = [ex for ex in clean_test if ex.source_dataset != "liar2_test"]

    rng.shuffle(clean_train)
    rng.shuffle(clean_valid)

    _write_tsv(resolved_out / "train.tsv", clean_train, "train")
    _write_tsv(resolved_out / "valid.tsv", clean_valid, "valid")
    _write_tsv(resolved_out / "test.tsv", final_test, "test")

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
        "valid_summary": {
            "total": len(clean_valid),
            "labels": dict(Counter(ex.label for ex in clean_valid)),
            "sources": dict(Counter(ex.source_dataset for ex in clean_valid)),
        },
        "test_summary": {
            "total": len(final_test),
            "labels": dict(Counter(ex.label for ex in final_test)),
        },
    }
    (resolved_out / "dataset_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return resolved_out


def build_strong_v3_3_dataset(
    *,
    output_dir: Path | None = None,
    seed: int = 42,
) -> Path:
    """Build balanced multi-length + bidirectionally style-debiased v3.3 dataset."""
    resolved_out = (
        output_dir
        if output_dir is not None
        else REPO_ROOT / "datasets" / "processed" / "credibility_strong_v3_3"
    ).resolve()
    return build_strong_v3_dataset(
        output_dir=resolved_out,
        liar2_per_class=600,
        full_news_per_class=300,
        short_news_per_class=700,
        medium_news_per_class=400,
        debias_per_class=100,
        short_debias_per_class=250,
        liar2_debias_per_class=100,
        bidirectional_debias=True,
        balance_valid_liar2=True,
        max_combined_valid_per_class=400,
        seed=seed,
    )


def build_strong_v3_4_dataset(
    *,
    output_dir: Path | None = None,
    seed: int = 42,
) -> Path:
    """Build balanced v3.4 corpus with LIAR, LIAR2, multi-length news, and bidirectional debias."""
    resolved_out = (
        output_dir
        if output_dir is not None
        else REPO_ROOT / "datasets" / "processed" / "credibility_strong_v3_4"
    ).resolve()
    return build_strong_v3_dataset(
        output_dir=resolved_out,
        liar2_per_class=150,
        liar_highconf_per_class=300,
        full_news_per_class=120,
        short_news_per_class=500,
        medium_news_per_class=250,
        debias_per_class=60,
        short_debias_per_class=150,
        liar2_debias_per_class=80,
        bidirectional_debias=True,
        balance_valid_liar2=True,
        max_combined_valid_per_class=250,
        seed=seed,
    )


def build_strong_v4_dataset(
    *,
    output_dir: Path | None = None,
    seed: int = 42,
) -> Path:
    """Build full-scale multi-domain, multi-length, bidirectionally style-debiased v4 dataset."""
    resolved_out = (
        output_dir
        if output_dir is not None
        else REPO_ROOT / "datasets" / "processed" / "credibility_strong_v4"
    ).resolve()
    return build_strong_v3_dataset(
        output_dir=resolved_out,
        liar2_per_class=3800,
        full_news_per_class=2000,
        short_news_per_class=2000,
        medium_news_per_class=900,
        debias_per_class=400,
        short_debias_per_class=500,
        liar2_debias_per_class=600,
        bidirectional_debias=True,
        balance_valid_liar2=True,
        max_combined_valid_per_class=None,
        seed=seed,
    )


def main() -> None:
    """CLI entrypoint to generate multi-domain, shortcut-debiased credibility splits."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--profile", choices=["v3", "v3_3", "v3_4", "v4"], default="v3")
    args = parser.parse_args()

    if args.profile == "v4":
        out = build_strong_v4_dataset(output_dir=args.output_dir, seed=args.seed)
    elif args.profile == "v3_4":
        out = build_strong_v3_4_dataset(output_dir=args.output_dir, seed=args.seed)
    elif args.profile == "v3_3":
        out = build_strong_v3_3_dataset(output_dir=args.output_dir, seed=args.seed)
    else:
        out = build_strong_v3_dataset(output_dir=args.output_dir, seed=args.seed)
    print(f"Prepared {args.profile} dataset at {out}")
    print((out / "dataset_audit.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
