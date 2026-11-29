"""Explicit label schemes and polarity mappings for NLP datasets."""

from typing import Literal

from ai.nlp.datasets.schema import LabelScheme

LIAR_BINARY = LabelScheme(
    name="LIAR_BINARY",
    labels=("reliable", "fake"),
    source_label_map={
        "pants-fire": "fake",
        "false": "fake",
        "barely-true": "fake",
        "half-true": None,
        "mostly-true": "reliable",
        "true": "reliable",
    },
)

LIAR_BINARY_INCLUSIVE = LabelScheme(
    name="LIAR_BINARY_INCLUSIVE",
    labels=("reliable", "fake"),
    source_label_map={
        "pants-fire": "fake",
        "false": "fake",
        "barely-true": "fake",
        "half-true": "reliable",
        "mostly-true": "reliable",
        "true": "reliable",
    },
)

LIAR_SIXWAY = LabelScheme(
    name="LIAR_SIXWAY",
    labels=("pants-fire", "false", "barely-true", "half-true", "mostly-true", "true"),
    source_label_map={
        "pants-fire": "pants-fire",
        "false": "false",
        "barely-true": "barely-true",
        "half-true": "half-true",
        "mostly-true": "mostly-true",
        "true": "true",
    },
)

FAKENEWSNET_BINARY = LabelScheme(
    name="FAKENEWSNET_BINARY",
    labels=("reliable", "fake"),
    source_label_map={
        "fake": "fake",
        "real": "reliable",
        "reliable": "reliable",
    },
)

BIAS_3WAY = LabelScheme(
    name="BIAS_3WAY",
    labels=("left", "center", "right"),
    source_label_map={
        "left": "left",
        "center": "center",
        "centre": "center",
        "right": "right",
        "0": "left",
        "1": "center",
        "2": "right",
    },
)

BABE_BINARY = LabelScheme(
    name="BABE_BINARY",
    labels=("non_biased", "biased"),
    source_label_map={
        "0": "non_biased",
        "1": "biased",
        "non-biased": "non_biased",
        "non_biased": "non_biased",
        "not_biased": "non_biased",
        "biased": "biased",
        "no agreement": None,
    },
)

_SCHEMES: dict[str, LabelScheme] = {
    scheme.name: scheme
    for scheme in (
        LIAR_BINARY,
        LIAR_BINARY_INCLUSIVE,
        LIAR_SIXWAY,
        FAKENEWSNET_BINARY,
        BIAS_3WAY,
        BABE_BINARY,
    )
}

# Modeling polarity assignments used when deriving potentially_fake vs potentially_reliable.
DEFAULT_CREDIBILITY_POLARITIES: dict[str, dict[str, Literal["fake", "reliable"]]] = {
    "LIAR_BINARY": {"reliable": "reliable", "fake": "fake"},
    "LIAR_BINARY_INCLUSIVE": {"reliable": "reliable", "fake": "fake"},
    "FAKENEWSNET_BINARY": {"reliable": "reliable", "fake": "fake"},
    "LIAR_SIXWAY": {
        "pants-fire": "fake",
        "false": "fake",
        "barely-true": "fake",
        "half-true": "reliable",
        "mostly-true": "reliable",
        "true": "reliable",
    },
}


def get_scheme(name: str) -> LabelScheme:
    """Look up a named LabelScheme or raise KeyError."""
    if name not in _SCHEMES:
        available = ", ".join(sorted(_SCHEMES))
        raise KeyError(f"Unknown label scheme '{name}'. Available: {available}")
    return _SCHEMES[name]
