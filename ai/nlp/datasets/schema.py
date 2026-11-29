"""Canonical in-memory dataset example, label scheme, and load report structures."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class TextExample:
    """Single normalized text classification sample."""

    text: str
    label: str
    source_dataset: str
    example_id: str
    split: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LabelScheme:
    """Declarative mapping from raw dataset labels to target training labels."""

    name: str
    labels: tuple[str, ...]
    source_label_map: dict[str, str | None]


@dataclass(frozen=True, slots=True)
class LoadReport:
    """Audit summary emitted by dataset loaders."""

    total_rows: int
    skipped_malformed: int
    dropped_by_scheme: int
    kept: int
