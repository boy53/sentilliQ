"""Tests for context disambiguation, no-guessing ties, EXIF conflicts, and Acc@km."""

import pytest

from ai.geolocation.config import GeolocationConfig
from ai.geolocation.evaluation.metrics import compute_geoparsing_metrics
from ai.geolocation.extraction.ner import LocationMention
from ai.geolocation.resolution.disambiguator import (
    detect_exif_coordinate_conflict,
    disambiguate_candidates,
    extract_document_context,
    geodesic_distance_km,
)
from ai.geolocation.tests.conftest import canonical_catalog
from shared.contracts.enums import GeocoderProvider, LocationEntityType, LocationProvenance
from shared.contracts.geolocation import ResolvedLocation, UnresolvedLocationMention


def test_context_disambiguates_springfield_and_georgia() -> None:
    """Co-occurring country/state cues and qualifiers pick exact candidate confidently."""
    catalog = canonical_catalog()
    cfg = GeolocationConfig()

    springfield_il = LocationMention(
        surface_form="Springfield",
        normalized_name="Springfield",
        entity_type=LocationEntityType.GPE,
        provenance=LocationProvenance.OCR_TEXT,
        paired_qualifier="Illinois",
    )
    ctx_il = extract_document_context([springfield_il], user_text="Curfew reported in Illinois.")
    res_il = disambiguate_candidates(
        springfield_il,
        catalog["springfield"],  # type: ignore[arg-type]
        doc_context=ctx_il,
        provider=GeocoderProvider.NOMINATIM,
        config=cfg,
    )
    assert isinstance(res_il, ResolvedLocation)
    assert "Illinois" in res_il.resolved_name
    assert res_il.confidence >= 0.70

    georgia_mention = LocationMention(
        surface_form="Georgia",
        normalized_name="Georgia",
        entity_type=LocationEntityType.GPE,
        provenance=LocationProvenance.USER_TEXT,
    )
    ctx_ge = extract_document_context(
        [georgia_mention],
        user_text="Protests in Tbilisi drew attention across Georgia.",
    )
    res_ge = disambiguate_candidates(
        georgia_mention,
        catalog["georgia"],  # type: ignore[arg-type]
        doc_context=ctx_ge,
        provider=GeocoderProvider.NOMINATIM,
        config=cfg,
    )
    assert isinstance(res_ge, ResolvedLocation)
    assert res_ge.country_code == "GE"

    ctx_us = extract_document_context(
        [georgia_mention],
        user_text="Ballot audit announced in Atlanta, Georgia.",
    )
    res_us = disambiguate_candidates(
        georgia_mention,
        catalog["georgia"],  # type: ignore[arg-type]
        doc_context=ctx_us,
        provider=GeocoderProvider.NOMINATIM,
        config=cfg,
    )
    assert isinstance(res_us, ResolvedLocation)
    assert res_us.country_code == "US"


def test_ambiguous_near_tie_refuses_to_guess_coordinates() -> None:
    """Near-identical scores without context return UnresolvedLocationMention."""
    catalog = canonical_catalog()
    cfg = GeolocationConfig(tie_refusal_margin=0.06)

    bare_springfield = LocationMention(
        surface_form="Springfield",
        normalized_name="Springfield",
        entity_type=LocationEntityType.GPE,
        provenance=LocationProvenance.OCR_TEXT,
    )
    outcome = disambiguate_candidates(
        bare_springfield,
        catalog["springfield"],  # type: ignore[arg-type]
        doc_context=extract_document_context([bare_springfield]),
        provider=GeocoderProvider.NOMINATIM,
        config=cfg,
    )
    assert isinstance(outcome, UnresolvedLocationMention)
    assert outcome.reason == "ambiguous_low_confidence"


def test_exif_gps_conflict_detection_and_eval_metrics() -> None:
    """EXIF coordinates far from text locations trigger conflict warning & accurate metrics."""
    tokyo_exif = ResolvedLocation(
        surface_form="EXIF GPS",
        resolved_name="EXIF GPS (35.6828, 139.7595)",
        entity_type=LocationEntityType.EXIF_GPS,
        provenance=LocationProvenance.EXIF_GPS,
        latitude=35.6828,
        longitude=139.7595,
        provider=GeocoderProvider.EXIF_METADATA,
        confidence=0.95,
    )
    geneva_text = ResolvedLocation(
        surface_form="Geneva",
        resolved_name="Geneva, Switzerland",
        entity_type=LocationEntityType.GPE,
        provenance=LocationProvenance.USER_TEXT,
        latitude=46.2044,
        longitude=6.1432,
        country_code="CH",
        provider=GeocoderProvider.NOMINATIM,
        confidence=0.88,
    )
    conflict, summary = detect_exif_coordinate_conflict(
        tokyo_exif,
        [geneva_text],
        threshold_km=250.0,
    )
    assert conflict is True
    assert summary is not None and "km from closest text location" in summary

    assert geodesic_distance_km(46.2044, 6.1432, 46.2044, 6.1432) == pytest.approx(0.0, abs=0.01)
    eval_summary = compute_geoparsing_metrics(
        [(46.21, 6.14), None],
        [(46.2044, 6.1432), (35.6828, 139.7595)],
    )
    assert eval_summary.total_items == 2
    assert eval_summary.resolved_items == 1
    assert eval_summary.accuracy_at_25km == pytest.approx(0.5)
