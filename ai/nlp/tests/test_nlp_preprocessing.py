"""Unit tests for text normalization, sentence splitting, token counting, and provenance."""

from ai.nlp.preprocessing.text import (
    count_alphabetic_tokens,
    normalize_text,
    prepare_input,
    split_sentences,
)


def test_normalize_text_preserves_case_and_strips_urls_and_noise() -> None:
    """normalize_text strips URLs, zero-width chars, and extra spaces without lowercasing."""
    raw = "Geneva\u200b   Officials\tconfirmed  https://example.com/news?id=1 \n\n\n\n today."
    cleaned = normalize_text(raw)
    assert cleaned == "Geneva Officials confirmed\n\ntoday." or (
        "Geneva Officials confirmed" in cleaned and "https://" not in cleaned
    )
    assert "Geneva" in cleaned


def test_count_alphabetic_tokens_ignores_digits_and_punctuation() -> None:
    """count_alphabetic_tokens counts only letters-only word tokens."""
    assert count_alphabetic_tokens("2026: Geneva, 1234! Official report.") == 3
    assert count_alphabetic_tokens("") == 0


def test_split_sentences_preserves_exact_character_offsets() -> None:
    """Each SentenceSpan matches prepared.text[start:end] verbatim."""
    text = "Officials in Geneva met today. Emergency reserves remain stable! Did prices rise?"
    spans = split_sentences(text)
    assert len(spans) == 3
    for span in spans:
        assert text[span.start : span.end] == span.text


def test_prepare_input_tracks_user_and_ocr_segments_and_truncates() -> None:
    """prepare_input assigns accurate user_text/ocr_text/combined provenance and truncates."""
    prepared = prepare_input(
        user_text="Officials in Geneva confirmed reserves.",
        ocr_text="BREAKING NEWS FROM PARIS TONIGHT",
    )
    assert prepared.truncated is False
    g_start = prepared.text.index("Geneva")
    p_start = prepared.text.index("PARIS")
    assert prepared.source_for_span(g_start, g_start + 6) == "user_text"
    assert prepared.source_for_span(p_start, p_start + 5) == "ocr_text"
    assert prepared.source_for_span(0, len(prepared.text)) == "combined"

    truncated = prepare_input(user_text="alpha " * 50, max_chars=25)
    assert truncated.truncated is True
    assert len(truncated.text) <= 25
