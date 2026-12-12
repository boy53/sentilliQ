"""Unit tests for ModelRegistry, RegistryEntry, SHA-256 checks, and local model loading."""

from pathlib import Path

import pytest

from ai.base.registry import (
    ModelRegistry,
    RegistryEntry,
    RegistryError,
    register_model,
    sha256_file,
)
from ai.nlp.models.errors import ModelCardError, ModelIntegrityError, NLPModelUnavailableError
from ai.nlp.models.loader import find_weights_file, load_sequence_classifier
from ai.nlp.models.model_card import NLPModelCard
from shared.contracts.enums import ModelRuntime


def test_registry_handles_missing_empty_invalid_and_roundtrip(tmp_path: Path) -> None:
    """Missing/empty registry loads cleanly, invalid YAML errors, and register preserves roles."""
    missing = ModelRegistry.load(tmp_path / "does_not_exist.yaml")
    assert missing.models == {}

    empty_file = tmp_path / "empty.yaml"
    empty_file.write_text("", encoding="utf-8")
    assert ModelRegistry.load(empty_file).models == {}

    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text("- not a mapping\n", encoding="utf-8")
    with pytest.raises(RegistryError):
        ModelRegistry.load(bad_file)

    reg_path = tmp_path / "registry.yaml"
    entry_a = RegistryEntry(
        model_id="cred-a",
        version="1.0.0",
        task="credibility",
        runtime=ModelRuntime.PYTORCH,
        path="nlp/cred-a",
    )
    entry_b = RegistryEntry(
        model_id="bias-b",
        version="1.0.0",
        task="media_bias",
        runtime=ModelRuntime.PYTORCH,
        path="nlp/bias-b",
    )
    register_model(reg_path, "nlp_credibility", entry_a)
    updated = register_model(reg_path, "nlp_media_bias", entry_b)
    assert set(updated.models.keys()) == {"nlp_credibility", "nlp_media_bias"}
    assert updated.resolve_path(entry_a) == (tmp_path / "nlp" / "cred-a").resolve()


def test_sequence_classifier_loader_validates_card_sha256_and_temperature(
    tiny_classifier_factory,
    tmp_path: Path,
) -> None:
    """Local loader verifies model_card.json, num_labels, SHA-256, and temperature scaling."""
    model_dir = tiny_classifier_factory()
    weights = find_weights_file(model_dir)
    assert weights is not None
    digest = sha256_file(weights)

    clf = load_sequence_classifier(model_dir, expected_sha256=digest)
    probs = clf.predict_proba(["Officials in Geneva confirmed emergency reserves today."])
    assert len(probs) == 1
    assert abs(sum(probs[0]) - 1.0) < 1e-4

    # Temperature scaling shifts non-uniform logits smoothly toward uniform.
    card = NLPModelCard.load(model_dir)
    hot_card = card.model_copy(update={"temperature": 5.0, "calibrated": True})
    hot_card.save(model_dir)
    hot_clf = load_sequence_classifier(model_dir)
    hot_probs = hot_clf.predict_proba(["Officials in Geneva confirmed emergency reserves today."])
    assert abs(hot_probs[0][0] - 0.5) <= abs(probs[0][0] - 0.5) + 1e-6

    with pytest.raises(ModelIntegrityError):
        load_sequence_classifier(model_dir, expected_sha256="0" * 64)

    bad_labels_card = card.model_copy(
        update={
            "labels": ["a", "b", "c"],
            "label_polarity": {"a": "fake", "b": "reliable", "c": "reliable"},
        }
    )
    bad_labels_card.save(model_dir)
    with pytest.raises(ModelCardError):
        load_sequence_classifier(model_dir)

    empty_dir = tmp_path / "no_card"
    empty_dir.mkdir()
    with pytest.raises(ModelCardError):
        load_sequence_classifier(empty_dir)

    with pytest.raises(NLPModelUnavailableError):
        load_sequence_classifier(tmp_path / "nonexistent_dir")


def test_sequence_classifier_long_input_uses_multi_window_pooling(tiny_classifier_factory) -> None:
    """Inputs exceeding max_length pool logits across windows rather than dropping tail tokens."""
    model_dir = tiny_classifier_factory()
    card = NLPModelCard.load(model_dir)
    short_card = card.model_copy(update={"max_length": 16})
    short_card.save(model_dir)

    clf = load_sequence_classifier(model_dir)
    head_only = "Geneva officials confirmed monthly water inspection data."
    long_with_tail = (
        f"{head_only} "
        + "Additional background context across municipal bridges and transit schedules. " * 4
        + "Confirmed emergency reserves remain verified today."
    )
    assert clf.count_tokens(long_with_tail) > 16
    probs = clf.predict_proba([head_only, long_with_tail])
    assert len(probs) == 2
    assert all(abs(sum(row) - 1.0) < 1e-4 for row in probs)
    assert probs[0] != probs[1]
