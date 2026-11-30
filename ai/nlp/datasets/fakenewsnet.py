"""FakeNewsNet minimal CSV loader (article titles with deterministic hash splits)."""

import csv
import sys
from pathlib import Path

from ai.nlp.datasets.schema import LabelScheme, LoadReport, TextExample
from ai.nlp.datasets.splits import hash_split
from ai.nlp.preprocessing.text import normalize_text


def _raise_csv_field_size_limit() -> None:
    """Increase csv field limit cleanly across Windows (32-bit C long) and POSIX."""
    limit = sys.maxsize
    while limit > 131_072:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit //= 10


_raise_csv_field_size_limit()  # FakeNewsNet tweet_ids can exceed the 128KB csv field limit

_MINIMAL_FILES: tuple[tuple[str, str, str], ...] = (
    ("politifact_fake.csv", "fake", "politifact"),
    ("politifact_real.csv", "real", "politifact"),
    ("gossipcop_fake.csv", "fake", "gossipcop"),
    ("gossipcop_real.csv", "real", "gossipcop"),
)


def load_fakenewsnet_dir(
    directory: Path,
    scheme: LabelScheme,
    *,
    seed: int = 42,
) -> tuple[dict[str, list[TextExample]], LoadReport]:
    """Load FakeNewsNet minimal CSVs from a directory and assign deterministic splits."""
    root = Path(directory)
    if not root.is_dir():
        raise FileNotFoundError(f"FakeNewsNet directory not found: '{root}'")

    splits: dict[str, list[TextExample]] = {"train": [], "valid": [], "test": []}
    total_rows = 0
    skipped_malformed = 0
    dropped_by_scheme = 0
    found_any = False

    for filename, raw_label, publisher_source in _MINIMAL_FILES:
        csv_path = root / filename
        if not csv_path.is_file():
            continue
        found_any = True
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for idx, row in enumerate(reader):
                total_rows += 1
                title = normalize_text(row.get("title"))
                if not title:
                    skipped_malformed += 1
                    continue

                if raw_label not in scheme.source_label_map:
                    skipped_malformed += 1
                    continue
                mapped = scheme.source_label_map[raw_label]
                if mapped is None:
                    dropped_by_scheme += 1
                    continue

                row_id = (row.get("id") or f"{publisher_source}-{idx}").strip()
                url = (row.get("news_url") or row.get("url") or "").strip()
                split_name = hash_split(f"{publisher_source}:{row_id}:{title}", seed=seed)
                splits[split_name].append(
                    TextExample(
                        text=title,
                        label=mapped,
                        source_dataset=f"fakenewsnet_{publisher_source}",
                        example_id=row_id,
                        split=split_name,
                        metadata={"raw_label": raw_label, "url": url},
                    )
                )

    if not found_any:
        raise FileNotFoundError(f"No FakeNewsNet minimal CSV files found in '{root}'.")

    kept = sum(len(items) for items in splits.values())
    report = LoadReport(
        total_rows=total_rows,
        skipped_malformed=skipped_malformed,
        dropped_by_scheme=dropped_by_scheme,
        kept=kept,
    )
    return splits, report
