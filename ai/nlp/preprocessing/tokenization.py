"""Tokenization helpers wrapping Hugging Face tokenizers cleanly."""

from collections.abc import Sequence
from typing import Any


def tokenize_batch(
    tokenizer: Any,
    texts: Sequence[str],
    max_length: int,
) -> dict[str, Any]:
    """Tokenize a sequence of texts with dynamic batch padding and explicit truncation."""
    return tokenizer(
        list(texts),
        padding="longest",
        truncation=True,
        max_length=max_length,
        return_tensors="pt",
    )


def count_model_tokens(tokenizer: Any, text: str) -> int:
    """Count full subword token length (with special tokens) prior to truncation."""
    encoded = tokenizer.encode(text, add_special_tokens=True, truncation=False)
    return len(encoded)
