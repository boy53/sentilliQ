"""Deterministic fingerprinting, deduplication, and hash-based splitting utilities."""

from collections.abc import Sequence
from hashlib import sha1, sha256

from ai.nlp.datasets.schema import TextExample
from ai.nlp.preprocessing.text import normalize_text


def text_fingerprint(text: str) -> str:
    """Compute a normalized, case-folded SHA-1 fingerprint for deduplication."""
    normalized = normalize_text(text).lower()
    return sha1(normalized.encode("utf-8")).hexdigest()


def deduplicate(examples: Sequence[TextExample]) -> tuple[list[TextExample], int]:
    """Keep the first occurrence of each text_fingerprint and return (kept, removed_count)."""
    seen: set[str] = set()
    kept: list[TextExample] = []
    removed = 0
    for item in examples:
        fp = text_fingerprint(item.text)
        if fp in seen:
            removed += 1
            continue
        seen.add(fp)
        kept.append(item)
    return kept, removed


def remove_cross_split_duplicates(
    train: Sequence[TextExample],
    valid: Sequence[TextExample],
    test: Sequence[TextExample],
) -> tuple[list[TextExample], list[TextExample], list[TextExample], dict[str, int]]:
    """Deduplicate within train and remove any valid/test examples overlapping earlier splits."""
    clean_train, train_dups = deduplicate(train)
    train_fps = {text_fingerprint(item.text) for item in clean_train}

    clean_valid: list[TextExample] = []
    valid_seen: set[str] = set()
    valid_dropped = 0
    for item in valid:
        fp = text_fingerprint(item.text)
        if fp in train_fps or fp in valid_seen:
            valid_dropped += 1
            continue
        valid_seen.add(fp)
        clean_valid.append(item)

    prior_fps = train_fps | valid_seen
    clean_test: list[TextExample] = []
    test_seen: set[str] = set()
    test_dropped = 0
    for item in test:
        fp = text_fingerprint(item.text)
        if fp in prior_fps or fp in test_seen:
            test_dropped += 1
            continue
        test_seen.add(fp)
        clean_test.append(item)

    counts = {
        "train_duplicates_removed": train_dups,
        "valid_leakage_removed": valid_dropped,
        "test_leakage_removed": test_dropped,
    }
    return clean_train, clean_valid, clean_test, counts


def hash_split(
    key: str,
    *,
    train_ratio: float = 0.8,
    val_ratio: float = 0.1,
    seed: int = 42,
) -> str:
    """Deterministically assign 'train', 'valid', or 'test' using salted SHA-256."""
    digest = sha256(f"{seed}:{key}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") / float(1 << 64)
    if bucket < train_ratio:
        return "train"
    if bucket < train_ratio + val_ratio:
        return "valid"
    return "test"
