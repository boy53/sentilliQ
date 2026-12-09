"""Unit tests for the local BERT sentence embedder used by RAG ranking."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai.base.fetch import ModelChecksumError
from ai.base.registry import sha256_file
from ai.nlp.inference.sentence_embedding import TransformersSentenceEmbedder


def test_sentence_embedder_reports_missing_weights(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_embedder"
    empty_dir.mkdir(parents=True)
    embedder = TransformersSentenceEmbedder(model_dir=empty_dir)
    assert embedder.is_available() is False
    assert embedder.embed_texts([]) == []


def test_sentence_embedder_rejects_tampered_weights(tmp_path: Path) -> None:
    tampered_dir = tmp_path / "tampered_embedder"
    tampered_dir.mkdir(parents=True)
    (tampered_dir / "model.safetensors").write_bytes(b"tampered-embedder-bytes")
    embedder = TransformersSentenceEmbedder(
        model_dir=tampered_dir,
        expected_sha256="0" * 64,
    )
    assert embedder.is_available() is True
    with pytest.raises(ModelChecksumError, match="SHA-256 mismatch"):
        embedder.embed_texts(["A sentence to embed."])


def test_sentence_embedder_real_transformers_mean_pooling_and_normalization(
    tmp_path: Path,
) -> None:
    """A tiny local BERT yields normalized vectors without network access."""
    from transformers import BertConfig, BertModel, BertTokenizer

    vocab_tokens = [
        "[PAD]",
        "[UNK]",
        "[CLS]",
        "[SEP]",
        "[MASK]",
        "the",
        "bridge",
        "geneva",
        "collapsed",
        "intact",
        "trains",
        "crossed",
        "smoothly",
        "vaccine",
        "approved",
        "who",
    ]
    vocab_file = tmp_path / "vocab.txt"
    vocab_file.write_text("\n".join(vocab_tokens) + "\n", encoding="utf-8")
    tokenizer = BertTokenizer(vocab_file=str(vocab_file), do_lower_case=True)
    config = BertConfig(
        vocab_size=len(vocab_tokens),
        hidden_size=32,
        num_hidden_layers=2,
        num_attention_heads=2,
        intermediate_size=64,
    )
    model = BertModel(config)
    model_dir = tmp_path / "tiny_embedder"
    tokenizer.save_pretrained(str(model_dir))
    model.save_pretrained(str(model_dir), safe_serialization=True)

    embedder = TransformersSentenceEmbedder(
        model_dir=model_dir,
        expected_sha256=sha256_file(model_dir / "model.safetensors"),
        device="cpu",
        batch_size=2,
        max_length=32,
    )
    assert embedder.is_available() is True
    assert embedder.embedding_centering is False

    vectors = embedder.embed_texts(
        [
            "the geneva bridge collapsed",
            "trains crossed the intact bridge smoothly",
            "who approved the vaccine",
        ]
    )
    assert len(vectors) == 3
    for vector in vectors:
        assert len(vector) == config.hidden_size
        norm = sum(value * value for value in vector) ** 0.5
        assert norm == pytest.approx(1.0, abs=1e-4)
