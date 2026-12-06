"""Unit tests for the NLI cross-encoder stance classifier module."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai.base.fetch import ModelChecksumError
from ai.nlp.inference.nli_stance import (
    TransformersNLIStanceClassifier,
    resolve_nli_label_indices,
    scores_to_stance,
)


def test_resolve_nli_label_indices_supports_multiple_orderings() -> None:
    """Dynamic label mapping handles DeBERTa, MiniLM, and string-keyed id2label maps."""
    # cross-encoder/nli-deberta-v3-xsmall convention: 0=contradiction, 1=entailment, 2=neutral
    assert resolve_nli_label_indices({0: "contradiction", 1: "entailment", 2: "neutral"}) == (
        1,
        0,
        2,
    )

    # MNLI standard uppercase / string keys: 0=ENTAILMENT, 1=NEUTRAL, 2=CONTRADICTION
    assert resolve_nli_label_indices({"0": "ENTAILMENT", "1": "NEUTRAL", "2": "CONTRADICTION"}) == (
        0,
        2,
        1,
    )

    with pytest.raises(ValueError, match="entailment, contradiction, and neutral"):
        resolve_nli_label_indices({0: "LABEL_0", 1: "LABEL_1", 2: "LABEL_2"})


def test_scores_to_stance_thresholds_and_margin() -> None:
    """Stance mapping requires threshold clearance and margin over the competing polarity."""
    con = scores_to_stance(entailment=0.05, contradiction=0.86, neutral=0.09)
    assert con.stance == "contradicting"
    assert con.confidence == 0.86

    sup = scores_to_stance(entailment=0.82, contradiction=0.08, neutral=0.10)
    assert sup.stance == "corroborating"
    assert sup.confidence == 0.82

    # High neutral -> related
    neu = scores_to_stance(entailment=0.12, contradiction=0.10, neutral=0.78)
    assert neu.stance == "related"
    assert neu.confidence == 0.88  # max(neutral=0.78, 1.0 - 0.12=0.88)

    # Narrow margin tie below margin=0.10 -> related
    tie = scores_to_stance(entailment=0.56, contradiction=0.52, neutral=0.02)
    assert tie.stance == "related"


def test_nli_classifier_availability_and_checksum_enforcement(tmp_path: Path) -> None:
    """Empty dir reports unavailable; tampered weights fail SHA-256 verification."""
    empty_dir = tmp_path / "empty_nli"
    empty_dir.mkdir(parents=True)
    missing_clf = TransformersNLIStanceClassifier(model_dir=empty_dir)
    assert missing_clf.is_available() is False
    assert missing_clf.predict_stance_batch([]) == []

    tampered_dir = tmp_path / "tampered_nli"
    tampered_dir.mkdir(parents=True)
    (tampered_dir / "model.safetensors").write_bytes(b"tampered-nli-bytes")
    tampered_clf = TransformersNLIStanceClassifier(
        model_dir=tampered_dir,
        expected_sha256="0" * 64,
    )
    assert tampered_clf.is_available() is True
    with pytest.raises(ModelChecksumError, match="SHA-256 mismatch"):
        tampered_clf.predict_stance_batch([("Premise text.", "Hypothesis claim.")])


def test_nli_classifier_real_transformers_inference_and_sha256(tmp_path: Path) -> None:
    """Real Transformers + PyTorch sequence classifier runs batched NLI inference locally."""
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizer

    from ai.base.registry import sha256_file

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
        num_labels=3,
        id2label={0: "contradiction", 1: "entailment", 2: "neutral"},
        label2id={"contradiction": 0, "entailment": 1, "neutral": 2},
    )
    model = BertForSequenceClassification(config)
    model_dir = tmp_path / "tiny_nli"
    tokenizer.save_pretrained(str(model_dir))
    model.save_pretrained(str(model_dir), safe_serialization=True)

    digest = sha256_file(model_dir / "model.safetensors")
    clf = TransformersNLIStanceClassifier(
        model_dir=model_dir,
        expected_sha256=digest,
        device="cpu",
        batch_size=2,
        max_length=64,
    )
    assert clf.is_available() is True

    results = clf.predict_stance_batch(
        [
            ("Morning trains crossed the intact Geneva bridge smoothly.", "The bridge collapsed."),
            ("WHO approved the vaccine.", "WHO approved the vaccine."),
            ("Trains crossed the bridge.", "The vaccine was approved."),
        ]
    )
    assert len(results) == 3
    for item in results:
        total = item.entailment + item.contradiction + item.neutral
        assert 0.98 <= total <= 1.02
        assert item.stance in {"corroborating", "contradicting", "related"}
        assert 0.0 <= item.confidence <= 1.0
