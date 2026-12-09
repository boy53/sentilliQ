"""Tests for place normalization, plausibility filtering, and spaCy geo extraction."""

from ai.geolocation.config import GeolocationConfig
from ai.geolocation.extraction.ner import (
    SpacyGeoExtractor,
    extract_paired_qualifier,
    filter_named_entities,
)
from ai.geolocation.extraction.normalizer import (
    infer_country_iso2,
    is_plausible_location_mention,
    normalize_place_name,
)
from shared.contracts.enums import LocationEntityType, LocationProvenance
from shared.contracts.nlp import NamedEntity


def test_normalize_place_name_and_plausibility_rejects_non_places() -> None:
    """Normalization cleans possessives/abbreviations and rejects URLs/UI/noise."""
    assert normalize_place_name("the United Kingdom") == "United Kingdom"
    assert normalize_place_name("Geneva's") == "Geneva"
    assert normalize_place_name("U.S.A.") == "United States"
    assert normalize_place_name("Washington D.C.") == "Washington, D.C."
    assert infer_country_iso2("Switzerland") == "CH"
    assert infer_country_iso2("Georgia") is None

    assert is_plausible_location_mention("Geneva") is True
    assert is_plausible_location_mention("https://example.com/news") is False
    assert is_plausible_location_mention("@geneva") is False
    assert is_plausible_location_mention("#breaking") is False
    assert is_plausible_location_mention("98%") is False
    assert is_plausible_location_mention("Retweet") is False
    assert is_plausible_location_mention("X") is False
    assert is_plausible_location_mention("AI") is False
    assert is_plausible_location_mention("LLM") is False
    assert is_plausible_location_mention("OCR") is False
    assert is_plausible_location_mention("NLP") is False


def test_filter_named_entities_rejects_non_location_entity_labels() -> None:
    """Non-location entities (PERSON, ORG, DATE) are never treated as locations."""
    text = "Alice spoke for Reuters on Tuesday in Springfield, Illinois."
    entities = [
        NamedEntity(
            text="Alice",
            label="PERSON",
            start_char=0,
            end_char=5,
            source="user_text",
            is_geographic=False,
        ),
        NamedEntity(
            text="Reuters",
            label="ORG",
            start_char=16,
            end_char=23,
            source="user_text",
            is_geographic=False,
        ),
        NamedEntity(
            text="https://bad.example.com",
            label="GPE",
            start_char=0,
            end_char=23,
            source="ocr_text",
            is_geographic=True,
            location_entity_type=LocationEntityType.GPE,
        ),
        NamedEntity(
            text="Springfield",
            label="GPE",
            start_char=38,
            end_char=49,
            source="user_text",
            is_geographic=True,
            location_entity_type=LocationEntityType.GPE,
        ),
    ]
    mentions = filter_named_entities(entities, user_text=text)
    assert len(mentions) == 1
    assert mentions[0].normalized_name == "Springfield"
    assert mentions[0].paired_qualifier == "Illinois"
    assert mentions[0].provenance == LocationProvenance.USER_TEXT
    assert extract_paired_qualifier(text, 49) == "Illinois"


def test_spacy_geo_extractor_runs_with_en_core_web_sm_and_preserves_provenance() -> None:
    """Real installed en_core_web_sm extracts GPE/LOC/FAC per stream safely."""
    extractor = SpacyGeoExtractor.from_registry_or_fallback(None, GeolocationConfig())
    mentions = extractor.extract_mentions(
        user_text="World Health Organization officials met in Geneva, Switzerland on Monday.",
        ocr_text="BREAKING NEWS FROM TOKYO STATION",
    )
    assert any(
        m.normalized_name == "Geneva" and m.provenance == LocationProvenance.USER_TEXT
        for m in mentions
    )
    assert not any(m.normalized_name == "World Health Organization" for m in mentions)


def test_paired_qualifier_stops_before_lowercase_verbs_and_biases_us_states() -> None:
    """Qualifier extraction does not swallow trailing clause text and infers US state bias."""
    from ai.geolocation.extraction.ner import LocationMention
    from ai.geolocation.inference.service import GeolocationService

    text = "Officials in Atlanta, Georgia reviewed ballot totals on Tuesday."
    atl_end = text.index("Atlanta") + len("Atlanta")
    assert extract_paired_qualifier(text, atl_end) == "Georgia"

    svc = GeolocationService(GeolocationConfig())
    _, cc_us = svc._build_query_string(
        LocationMention(
            surface_form="Atlanta",
            normalized_name="Atlanta",
            entity_type=LocationEntityType.GPE,
            provenance=LocationProvenance.USER_TEXT,
            paired_qualifier="Georgia",
        )
    )
    _, cc_ge = svc._build_query_string(
        LocationMention(
            surface_form="Tbilisi",
            normalized_name="Tbilisi",
            entity_type=LocationEntityType.GPE,
            provenance=LocationProvenance.USER_TEXT,
            paired_qualifier="Georgia",
        )
    )
    assert cc_us == "US"
    assert cc_ge is None
