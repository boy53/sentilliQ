"""Context-aware candidate disambiguation and EXIF GPS discrepancy analysis."""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from ai.geolocation.config import GeolocationConfig
from ai.geolocation.extraction.ner import LocationMention
from ai.geolocation.extraction.normalizer import (
    AMBIGUOUS_BARE_TOPONYMS,
    US_STATE_NAMES,
    infer_country_iso2,
    normalize_place_name,
)
from shared.contracts.enums import GeocoderProvider, LocationEntityType
from shared.contracts.geolocation import ResolvedLocation, UnresolvedLocationMention
from shared.interfaces.geocoder import GeocodeCandidateRecord

_FAC_PLACE_TYPES: frozenset[str] = frozenset(
    {
        "aerodrome",
        "airport",
        "amenity",
        "building",
        "hospital",
        "railway",
        "school",
        "stadium",
        "station",
        "university",
    }
)
_LOC_PLACE_TYPES: frozenset[str] = frozenset(
    {
        "bay",
        "mountain",
        "natural",
        "peak",
        "peninsula",
        "region",
        "river",
        "sea",
        "strait",
        "valley",
        "waterway",
    }
)
_GPE_PLACE_TYPES: frozenset[str] = frozenset(
    {
        "administrative",
        "borough",
        "city",
        "country",
        "county",
        "municipality",
        "province",
        "state",
        "suburb",
        "town",
        "village",
    }
)

_REGIONAL_COUNTRY_CUES: dict[str, tuple[str | None, str | None]] = {
    "tbilisi": ("GE", None),
    "caucasus": ("GE", None),
    "batumi": ("GE", None),
    "atlanta": ("US", "Georgia"),
    "savannah": ("US", "Georgia"),
    "chicago": ("US", "Illinois"),
    "columbus": ("US", "Ohio"),
    "dallas": ("US", "Texas"),
    "austin": ("US", "Texas"),
    "geneva": ("CH", None),
    "zurich": ("CH", None),
    "kyiv": ("UA", None),
    "london": ("GB", None),
    "ontario": ("CA", None),
    "karachi": ("PK", None),
    "lahore": ("PK", None),
    "islamabad": ("PK", None),
    "rawalpindi": ("PK", None),
    "peshawar": ("PK", None),
    "quetta": ("PK", None),
    "gwadar": ("PK", None),
    "kurram": ("PK", None),
    "multan": ("PK", None),
    "faisalabad": ("PK", None),
    "balochistan": ("PK", None),
    "sindh": ("PK", None),
    "khyber pakhtunkhwa": ("PK", None),
}

_REGIONAL_CUE_PATTERNS: tuple[tuple[re.Pattern[str], str | None, str | None], ...] = tuple(
    (re.compile(rf"\b{re.escape(cue)}\b", re.IGNORECASE), cue_cc, cue_state)
    for cue, (cue_cc, cue_state) in _REGIONAL_COUNTRY_CUES.items()
)


@dataclass(frozen=True, slots=True)
class DocumentGeoContext:
    """Co-occurring country and US-state signals across a multimodal submission."""

    mentioned_countries: frozenset[str]
    mentioned_us_states: frozenset[str]


def geodesic_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute WGS-84 surface distance in kilometers using GeoPy geodesic."""
    try:
        from geopy.distance import geodesic

        return float(geodesic((lat1, lon1), (lat2, lon2)).kilometers)
    except Exception:
        # Pure-math Haversine fallback in case GeoPy distance cannot execute.
        r_km = 6371.0088
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = (
            math.sin(dphi / 2.0) ** 2
            + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
        )
        return 2.0 * r_km * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def extract_document_context(
    mentions: Sequence[LocationMention],
    *,
    user_text: str | None = None,
    ocr_text: str | None = None,
) -> DocumentGeoContext:
    """Gather co-occurring unambiguous country and state cues for disambiguation."""
    countries: set[str] = set()
    states: set[str] = set()

    for mention in mentions:
        for candidate_str in (mention.normalized_name, mention.paired_qualifier or ""):
            cc = infer_country_iso2(candidate_str)
            if cc is not None:
                countries.add(cc)
            st_key = normalize_place_name(candidate_str).lower()
            if st_key in US_STATE_NAMES and st_key != "georgia":
                states.add(st_key)
                countries.add("US")

    combined_text = " ".join(part for part in (user_text or "", ocr_text or "") if part.strip())
    for pattern, cue_cc, cue_state in _REGIONAL_CUE_PATTERNS:
        if pattern.search(combined_text):
            if cue_cc:
                countries.add(cue_cc)
            if cue_state:
                states.add(cue_state.lower())

    return DocumentGeoContext(
        mentioned_countries=frozenset(countries),
        mentioned_us_states=frozenset(states),
    )


def _deduplicate_nearby_candidates(
    candidates: Sequence[GeocodeCandidateRecord],
    *,
    min_distance_km: float,
) -> list[GeocodeCandidateRecord]:
    distinct: list[GeocodeCandidateRecord] = []
    for cand in candidates:
        too_close = False
        for existing in distinct:
            dist = geodesic_distance_km(
                existing.latitude,
                existing.longitude,
                cand.latitude,
                cand.longitude,
            )
            if dist < min_distance_km and existing.country_code == cand.country_code:
                too_close = True
                break
        if not too_close:
            distinct.append(cand)
    return distinct


def _qualifier_matches_candidate(
    qualifier: str,
    cand: GeocodeCandidateRecord,
) -> tuple[bool, bool]:
    """Return (matched, contradicted) for a paired qualifier against a candidate."""
    qual_norm = normalize_place_name(qualifier).lower()
    if not qual_norm:
        return False, False

    qual_cc = infer_country_iso2(qualifier)
    if qual_cc is not None and cand.country_code is not None:
        if qual_cc == cand.country_code.upper():
            return True, False
        return False, True

    qual_pattern = re.compile(rf"\b{re.escape(qual_norm)}\b", re.IGNORECASE)
    cand_fields = [
        cand.state_or_admin or "",
        cand.country_name or "",
        cand.country_code or "",
        cand.display_name,
    ]
    if any(qual_pattern.search(field) for field in cand_fields if field):
        return True, False

    if qual_norm in US_STATE_NAMES:
        state_val = (cand.state_or_admin or "").lower()
        if cand.country_code != "US" or (state_val and not qual_pattern.search(state_val)):
            return False, True

    return False, False


def _score_candidate(
    mention: LocationMention,
    cand: GeocodeCandidateRecord,
    *,
    doc_context: DocumentGeoContext,
) -> tuple[float, bool]:
    """Score a candidate in [0.0, 1.0] and report whether context explicitly confirmed it."""
    score = 0.45 + 0.40 * max(0.0, min(1.0, cand.importance))
    confirmed = False

    if mention.paired_qualifier:
        matched, contradicted = _qualifier_matches_candidate(mention.paired_qualifier, cand)
        if matched:
            score += 0.20
            confirmed = True
        elif contradicted:
            score -= 0.25

    mention_cc = infer_country_iso2(mention.normalized_name)
    cand_state_lower = (cand.state_or_admin or "").lower()
    if cand.country_code and cand.country_code in doc_context.mentioned_countries:
        if mention_cc != cand.country_code or mention.paired_qualifier is not None:
            score += 0.12
            confirmed = True
    if cand_state_lower and cand_state_lower in doc_context.mentioned_us_states:
        if mention.normalized_name.lower() != cand_state_lower:
            score += 0.14
            confirmed = True

    ptype = (cand.place_type or "").lower()
    if mention.entity_type == LocationEntityType.FAC and ptype in _FAC_PLACE_TYPES:
        score += 0.05
    elif mention.entity_type == LocationEntityType.LOC and ptype in _LOC_PLACE_TYPES:
        score += 0.05
    elif mention.entity_type == LocationEntityType.GPE and ptype in _GPE_PLACE_TYPES:
        score += 0.04

    return round(max(0.0, min(0.99, score)), 4), confirmed


def disambiguate_candidates(
    mention: LocationMention,
    candidates: Sequence[GeocodeCandidateRecord],
    *,
    doc_context: DocumentGeoContext,
    provider: GeocoderProvider,
    config: GeolocationConfig,
) -> ResolvedLocation | UnresolvedLocationMention:
    """Select a high-confidence disambiguated coordinate or refuse near-tied ambiguity."""
    distinct = _deduplicate_nearby_candidates(
        candidates,
        min_distance_km=config.distinct_place_distance_km,
    )
    if not distinct:
        return UnresolvedLocationMention(
            surface_form=mention.surface_form,
            entity_type=mention.entity_type,
            provenance=mention.provenance,
            reason="no_match",
        )

    scored = [
        (
            cand,
            *_score_candidate(mention, cand, doc_context=doc_context),
        )
        for cand in distinct
    ]
    scored.sort(key=lambda item: (item[1], item[0].importance), reverse=True)

    best_cand, best_score, best_confirmed = scored[0]
    ambiguity_note: str | None = None
    is_known_ambiguous = mention.normalized_name.lower() in AMBIGUOUS_BARE_TOPONYMS

    if len(scored) >= 2:
        second_cand, second_score, _ = scored[1]
        margin = best_score - second_score
        if margin < config.tie_refusal_margin and not best_confirmed:
            return UnresolvedLocationMention(
                surface_form=mention.surface_form,
                entity_type=mention.entity_type,
                provenance=mention.provenance,
                reason="ambiguous_low_confidence",
            )
        if margin < config.ambiguity_margin_threshold and not best_confirmed:
            ambiguity_note = (
                f"Multiple matches exist for '{mention.surface_form}'; "
                f"ranked ahead of '{second_cand.display_name[:120]}'."
            )
            best_score = min(best_score, 0.46)

    if is_known_ambiguous and not best_confirmed:
        best_score = min(best_score, 0.46)
        if ambiguity_note is None:
            ambiguity_note = (
                f"Ambiguous toponym '{mention.surface_form}' lacked disambiguating "
                "country or administrative context."
            )

    best_score = round(max(0.0, min(0.99, best_score)), 4)
    if best_score < config.min_resolution_confidence:
        return UnresolvedLocationMention(
            surface_form=mention.surface_form,
            entity_type=mention.entity_type,
            provenance=mention.provenance,
            reason="ambiguous_low_confidence",
        )

    return ResolvedLocation(
        surface_form=mention.surface_form,
        resolved_name=best_cand.display_name[:500],
        entity_type=mention.entity_type,
        provenance=mention.provenance,
        latitude=best_cand.latitude,
        longitude=best_cand.longitude,
        country_code=best_cand.country_code,
        admin_level=best_cand.admin_level,
        provider=provider,
        confidence=best_score,
        context_snippet=mention.context_snippet,
        ambiguity_note=ambiguity_note[:500] if ambiguity_note else None,
    )


def detect_exif_coordinate_conflict(
    exif_location: ResolvedLocation,
    text_locations: Sequence[ResolvedLocation],
    *,
    threshold_km: float = 250.0,
) -> tuple[bool, str | None]:
    """Flag when EXIF GPS coordinates are far outside every resolved text/OCR place."""
    if not text_locations:
        return False, None

    distances = [
        (
            loc,
            geodesic_distance_km(
                exif_location.latitude,
                exif_location.longitude,
                loc.latitude,
                loc.longitude,
            ),
        )
        for loc in text_locations
    ]
    closest_loc, min_dist_km = min(distances, key=lambda pair: pair[1])
    if min_dist_km <= threshold_km:
        return False, None

    summary = (
        f"EXIF GPS ({exif_location.latitude:.2f}, {exif_location.longitude:.2f}) is "
        f"{min_dist_km:.0f} km from closest text location "
        f"'{closest_loc.resolved_name[:120]}'."
    )
    return True, summary[:500]
