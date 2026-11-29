"""Unit tests for spaCy NER extraction, geographic tagging, provenance, and entity capping."""

import pytest
import spacy

from ai.nlp.models.ner import SpacyEntityExtractor
from ai.nlp.preprocessing.text import prepare_input
from shared.contracts.enums import LocationEntityType


def test_ruler_extractor_tags_geo_entities_offsets_and_provenance(
    ruler_extractor: SpacyEntityExtractor,
) -> None:
    """NER tags GPE/LOC/FAC as geographic, preserves offsets/provenance, and keeps ORG non-geo."""
    prepared = prepare_input(
        user_text="Reuters reported talks in Geneva near Logan Airport.",
        ocr_text="Storms crossed the Atlantic Ocean toward Paris.",
    )
    entities = ruler_extractor.extract(prepared)
    by_text = {ent.text: ent for ent in entities}

    assert by_text["Geneva"].is_geographic is True
    assert by_text["Geneva"].location_entity_type == LocationEntityType.GPE
    assert by_text["Geneva"].source == "user_text"
    assert by_text["Geneva"].confidence is None
    assert prepared.text[by_text["Geneva"].start_char : by_text["Geneva"].end_char] == "Geneva"

    assert by_text["Logan Airport"].is_geographic is True
    assert by_text["Logan Airport"].location_entity_type == LocationEntityType.FAC

    assert by_text["Atlantic Ocean"].is_geographic is True
    assert by_text["Atlantic Ocean"].location_entity_type == LocationEntityType.LOC
    assert by_text["Atlantic Ocean"].source == "ocr_text"

    assert by_text["Paris"].is_geographic is True
    assert by_text["Paris"].source == "ocr_text"

    assert by_text["Reuters"].is_geographic is False
    assert by_text["Reuters"].location_entity_type is None


def test_entity_cap_emits_truncation_warning() -> None:
    """Exceeding max_entities truncates entities and records ner_entities_truncated warning."""
    nlp = spacy.blank("en")
    ruler = nlp.add_pipe("entity_ruler")
    ruler.add_patterns(
        [
            {"label": "GPE", "pattern": "Geneva"},
            {"label": "GPE", "pattern": "Paris"},
            {"label": "GPE", "pattern": "London"},
        ]
    )
    extractor = SpacyEntityExtractor(nlp, max_entities=2)
    prepared = prepare_input("Geneva and Paris and London met together.", None)
    entities = extractor.extract(prepared)
    assert len(entities) == 2
    assert "ner_entities_truncated" in extractor.last_warnings


@pytest.mark.skipif(
    not spacy.util.is_package("en_core_web_sm"),
    reason="en_core_web_sm spaCy model is not installed",
)
def test_real_spacy_en_core_web_sm_extracts_geneva_as_gpe() -> None:
    """Real installed en_core_web_sm pipeline detects Geneva as GPE."""
    extractor = SpacyEntityExtractor.from_name_or_path("en_core_web_sm")
    prepared = prepare_input(
        "Officials in Geneva confirmed that emergency energy reserves remain "
        "above seasonal targets.",
        None,
    )
    entities = extractor.extract(prepared)
    geo_names = {ent.text for ent in entities if ent.is_geographic}
    assert "Geneva" in geo_names
