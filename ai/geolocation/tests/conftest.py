"""Shared offline geocoder test doubles and canonical GeoPy/Nominatim fixtures."""

from dataclasses import dataclass
from typing import Any

from ai.geolocation.geocoding.nominatim_client import (
    GeocoderOfflineError,
    GeocoderRateLimitedError,
)
from shared.interfaces.geocoder import GeocodeCandidateRecord


@dataclass
class FakeGeopyLocation:
    """Duck-type mimicking a geopy.location.Location object for offline tests."""

    latitude: float
    longitude: float
    address: str
    raw: dict[str, Any]


class FakeGeopyNominatim:
    """Deterministic duck-type replacing geopy.geocoders.Nominatim."""

    def __init__(
        self,
        responses: dict[str, list[FakeGeopyLocation] | Exception],
    ) -> None:
        self._responses = responses
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def geocode(self, query: str, **kwargs: Any) -> list[FakeGeopyLocation] | None:
        self.calls.append((query, dict(kwargs)))
        outcome = self._responses.get(query)
        if outcome is None:
            return None
        if isinstance(outcome, Exception):
            raise outcome
        return list(outcome)


class FakeGeocoderClient:
    """Deterministic GeocoderClientProtocol stub tracking live lookup counts."""

    def __init__(
        self,
        catalog: dict[str, list[GeocodeCandidateRecord] | Exception] | None = None,
    ) -> None:
        self._catalog: dict[str, list[GeocodeCandidateRecord] | Exception] = {
            (k.lower()): v for k, v in (catalog or {}).items()
        }
        self.calls: list[tuple[str, str | None]] = []

    def geocode_candidates(
        self,
        query: str,
        *,
        country_codes: str | None = None,
    ) -> list[GeocodeCandidateRecord]:
        self.calls.append((query, country_codes))
        key = query.strip().lower()
        outcome = self._catalog.get(key)
        if outcome is None and "," in key:
            outcome = self._catalog.get(key.split(",", 1)[0].strip())
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is None:
            return []
        return list(outcome)


def canonical_catalog() -> dict[str, list[GeocodeCandidateRecord] | Exception]:
    """Reusable multi-country and ambiguous-toponym test catalog (zero live network)."""
    return {
        "geneva": [
            GeocodeCandidateRecord(
                name="Geneva",
                display_name="Geneva, Switzerland",
                latitude=46.204391,
                longitude=6.143158,
                country_code="CH",
                country_name="Switzerland",
                state_or_admin="Geneva",
                admin_level="city",
                place_type="city",
                importance=0.86,
            )
        ],
        "switzerland": [
            GeocodeCandidateRecord(
                name="Switzerland",
                display_name="Switzerland",
                latitude=46.798562,
                longitude=8.231974,
                country_code="CH",
                country_name="Switzerland",
                state_or_admin=None,
                admin_level="country",
                place_type="country",
                importance=0.92,
            )
        ],
        "springfield": [
            GeocodeCandidateRecord(
                name="Springfield",
                display_name="Springfield, Sangamon County, Illinois, United States",
                latitude=39.799017,
                longitude=-89.643957,
                country_code="US",
                country_name="United States",
                state_or_admin="Illinois",
                admin_level="city",
                place_type="city",
                importance=0.66,
            ),
            GeocodeCandidateRecord(
                name="Springfield",
                display_name="Springfield, Clark County, Ohio, United States",
                latitude=39.924227,
                longitude=-83.808817,
                country_code="US",
                country_name="United States",
                state_or_admin="Ohio",
                admin_level="city",
                place_type="city",
                importance=0.65,
            ),
        ],
        "springfield, illinois": [
            GeocodeCandidateRecord(
                name="Springfield",
                display_name="Springfield, Sangamon County, Illinois, United States",
                latitude=39.799017,
                longitude=-89.643957,
                country_code="US",
                country_name="United States",
                state_or_admin="Illinois",
                admin_level="city",
                place_type="city",
                importance=0.66,
            ),
            GeocodeCandidateRecord(
                name="Springfield",
                display_name="Springfield, Clark County, Ohio, United States",
                latitude=39.924227,
                longitude=-83.808817,
                country_code="US",
                country_name="United States",
                state_or_admin="Ohio",
                admin_level="city",
                place_type="city",
                importance=0.65,
            ),
        ],
        "georgia": [
            GeocodeCandidateRecord(
                name="Georgia",
                display_name="Georgia",
                latitude=42.315407,
                longitude=43.356892,
                country_code="GE",
                country_name="Georgia",
                state_or_admin=None,
                admin_level="country",
                place_type="country",
                importance=0.72,
            ),
            GeocodeCandidateRecord(
                name="Georgia",
                display_name="Georgia, United States",
                latitude=32.329381,
                longitude=-83.113737,
                country_code="US",
                country_name="United States",
                state_or_admin="Georgia",
                admin_level="state",
                place_type="state",
                importance=0.71,
            ),
        ],
        "tbilisi": [
            GeocodeCandidateRecord(
                name="Tbilisi",
                display_name="Tbilisi, Georgia",
                latitude=41.693459,
                longitude=44.801449,
                country_code="GE",
                country_name="Georgia",
                state_or_admin="Tbilisi",
                admin_level="city",
                place_type="city",
                importance=0.81,
            )
        ],
        "atlanta": [
            GeocodeCandidateRecord(
                name="Atlanta",
                display_name="Atlanta, Fulton County, Georgia, United States",
                latitude=33.748992,
                longitude=-84.390264,
                country_code="US",
                country_name="United States",
                state_or_admin="Georgia",
                admin_level="city",
                place_type="city",
                importance=0.82,
            )
        ],
        "tokyo": [
            GeocodeCandidateRecord(
                name="Tokyo",
                display_name="Tokyo, Japan",
                latitude=35.682839,
                longitude=139.759455,
                country_code="JP",
                country_name="Japan",
                state_or_admin="Tokyo",
                admin_level="city",
                place_type="city",
                importance=0.90,
            )
        ],
        "rate_limited_city": GeocoderRateLimitedError("HTTP 429 from Nominatim"),
        "offline_city": GeocoderOfflineError("DNS failure"),
    }
