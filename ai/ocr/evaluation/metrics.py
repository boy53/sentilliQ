"""Character Error Rate (CER) and Word Error Rate (WER) evaluation metrics."""

from collections.abc import Sequence


def levenshtein_distance(seq_a: Sequence[str], seq_b: Sequence[str]) -> int:
    """Compute exact Wagner-Fischer Levenshtein edit distance over sequences."""
    len_a = len(seq_a)
    len_b = len(seq_b)
    if len_a == 0:
        return len_b
    if len_b == 0:
        return len_a

    prev = list(range(len_b + 1))
    for i, token_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, token_b in enumerate(seq_b, start=1):
            cost = 0 if token_a == token_b else 1
            curr.append(
                min(
                    curr[j - 1] + 1,
                    prev[j] + 1,
                    prev[j - 1] + cost,
                )
            )
        prev = curr
    return prev[-1]


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.strip().split())


def character_error_rate(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (edit distance divided by reference chars)."""
    ref_norm = _normalize_whitespace(reference)
    hyp_norm = _normalize_whitespace(hypothesis)
    if not ref_norm:
        return 0.0 if not hyp_norm else 1.0
    edits = levenshtein_distance(ref_norm, hyp_norm)
    return round(edits / float(len(ref_norm)), 4)


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (word edit distance divided by reference words)."""
    ref_words = _normalize_whitespace(reference).split()
    hyp_words = _normalize_whitespace(hypothesis).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    edits = levenshtein_distance(ref_words, hyp_words)
    return round(edits / float(len(ref_words)), 4)
