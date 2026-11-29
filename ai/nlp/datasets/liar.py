"""LIAR TSV dataset loader (statement text only; credit-history columns excluded)."""

import csv
from pathlib import Path

from ai.nlp.datasets.schema import LabelScheme, LoadReport, TextExample
from ai.nlp.preprocessing.text import normalize_text


def load_liar_split(
    path: Path,
    scheme: LabelScheme,
    split: str,
) -> tuple[list[TextExample], LoadReport]:
    """Load a LIAR 14-column TSV split, normalizing statement text and mapping labels."""
    resolved = Path(path)
    if not resolved.is_file():
        raise FileNotFoundError(f"LIAR split file not found: '{resolved}'")

    examples: list[TextExample] = []
    total_rows = 0
    skipped_malformed = 0
    dropped_by_scheme = 0

    with resolved.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
        for row in reader:
            total_rows += 1
            if len(row) != 14:
                skipped_malformed += 1
                continue

            example_id = row[0].strip()
            raw_label = row[1].strip().lower()
            statement = normalize_text(row[2])

            if not statement or raw_label not in scheme.source_label_map:
                skipped_malformed += 1
                continue

            mapped = scheme.source_label_map[raw_label]
            if mapped is None:
                dropped_by_scheme += 1
                continue

            examples.append(
                TextExample(
                    text=statement,
                    label=mapped,
                    source_dataset="liar",
                    example_id=example_id or f"liar-{split}-{total_rows}",
                    split=split,
                    metadata={
                        "raw_label": raw_label,
                        "subject": row[3].strip(),
                        "context": row[13].strip(),
                    },
                )
            )

    report = LoadReport(
        total_rows=total_rows,
        skipped_malformed=skipped_malformed,
        dropped_by_scheme=dropped_by_scheme,
        kept=len(examples),
    )
    return examples, report
