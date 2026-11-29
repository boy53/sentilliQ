"""Shared geocoding candidate records and cache protocol contracts."""

from dataclasses import dataclass
from typing import Protocol

from shared.contracts.enums import GeocoderProvider


@dataclass(frozen=True, slots=True)
class GeocodeCandidateRecord:
    """Normalized candidate place returned by a geocoder or cache lookup."""

    name: str
    display_name: str
    latitude: float
    longitude: float
    country_code: str | None = None
    country_name: str | None = None
    state_or_admin: str | None = None
    admin_level: str | None = None
    place_type: str | None = None
    importance: float = 0.5


@dataclass(frozen=True, slots=True)
class CachedGeocodeEntry:
    """Cached positive or negative geocoding lookup result."""

    query_key: str
    candidates: tuple[GeocodeCandidateRecord, ...]
    is_negative_hit: bool = False
    provider: GeocoderProvider = GeocoderProvider.POSTGRES_CACHE


class GeocodingCacheProtocol(Protocol):
    """Cache lookup and persistence contract decoupled from SQLAlchemy/PostgreSQL."""

    def get(self, query_key: str) -> CachedGeocodeEntry | None:
        """Return a non-expired cached entry for query_key, or None."""

    def put(self, entry: CachedGeocodeEntry) -> None:
        """Persist a positive or negative geocoding entry under query_key."""
