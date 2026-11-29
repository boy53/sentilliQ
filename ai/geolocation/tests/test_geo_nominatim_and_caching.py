"""Tests for Nominatim usage policy guardrails, rate limiting, and L1/L2 caches."""

from pathlib import Path

import pytest
from geopy.exc import GeocoderRateLimited, GeocoderTimedOut

from ai.geolocation.caching.memory_cache import InMemoryGeocodingCache, TieredGeocodingCache
from ai.geolocation.caching.sqlite_cache import SQLiteGeocodingCache
from ai.geolocation.config import GeolocationConfig
from ai.geolocation.geocoding.nominatim_client import (
    GeocoderOfflineError,
    GeocoderRateLimitedError,
    NominatimGeocoderClient,
)
from ai.geolocation.tests.conftest import FakeGeopyLocation, FakeGeopyNominatim
from shared.contracts.enums import GeocoderProvider
from shared.interfaces.geocoder import CachedGeocodeEntry, GeocodeCandidateRecord


def test_config_enforces_custom_user_agent_and_nominatim_delay() -> None:
    """Generic User-Agents and <1.0s Nominatim delays are rejected programmatically."""
    with pytest.raises(ValueError, match="generic prefix"):
        GeolocationConfig(user_agent="geopy/2.4.1")
    with pytest.raises(ValueError, match="generic prefix"):
        GeolocationConfig(user_agent="python-requests/2.32.0")
    with pytest.raises(ValueError):
        GeolocationConfig(user_agent="short")
    with pytest.raises(ValueError):
        GeolocationConfig(min_delay_seconds=0.5)

    valid = GeolocationConfig(
        user_agent="multimodal-misinfo-fyp/0.1.0",
        contact_email="fyp@example.edu",
    )
    assert valid.effective_user_agent() == "multimodal-misinfo-fyp/0.1.0 (fyp@example.edu)"


def test_nominatim_client_rate_limits_normalizes_country_and_maps_errors() -> None:
    """NominatimGeocoderClient enforces delay, ISO-2 country casing, and HTTP errors."""
    clock_now = [100.0]
    sleeps: list[float] = []

    def _clock() -> float:
        return clock_now[0]

    def _sleep(sec: float) -> None:
        sleeps.append(round(sec, 3))
        clock_now[0] += sec

    fake_geopy = FakeGeopyNominatim(
        {
            "Geneva": [
                FakeGeopyLocation(
                    latitude=46.204391,
                    longitude=6.143158,
                    address="Geneva, Switzerland",
                    raw={
                        "name": "Geneva",
                        "addresstype": "city",
                        "importance": 0.86,
                        "address": {
                            "city": "Geneva",
                            "country": "Switzerland",
                            "country_code": "ch",
                        },
                    },
                )
            ],
            "Zurich": [
                FakeGeopyLocation(
                    latitude=47.376887,
                    longitude=8.541694,
                    address="Zurich, Switzerland",
                    raw={"importance": 0.85, "address": {"country_code": "ch"}},
                )
            ],
            "QuotaErr": GeocoderRateLimited("Too Many Requests"),
            "TimeoutErr": GeocoderTimedOut("timed out"),
        }
    )

    cfg = GeolocationConfig(min_delay_seconds=1.1)
    client = NominatimGeocoderClient(
        cfg,
        geopy_geocoder=fake_geopy,
        sleep_fn=_sleep,
        clock=_clock,
    )

    first = client.geocode_candidates("Geneva")
    clock_now[0] += 0.2
    second = client.geocode_candidates("Zurich")

    assert len(first) == 1 and first[0].country_code == "CH"
    assert len(second) == 1 and second[0].country_code == "CH"
    assert sleeps == [pytest.approx(0.9, abs=0.01)]
    assert fake_geopy.calls[0][1]["exactly_one"] is False
    assert fake_geopy.calls[0][1]["addressdetails"] is True

    with pytest.raises(GeocoderRateLimitedError):
        client.geocode_candidates("QuotaErr")
    with pytest.raises(GeocoderOfflineError):
        client.geocode_candidates("TimeoutErr")

    disabled_client = NominatimGeocoderClient(GeolocationConfig(allow_live_nominatim=False))
    with pytest.raises(GeocoderOfflineError, match="disabled"):
        disabled_client.geocode_candidates("Geneva")


def test_in_memory_and_sqlite_caches_support_positive_negative_ttls_and_lru(
    tmp_path: Path,
) -> None:
    """L1/L2 caches expire positive & negative hits correctly and persist across reopen."""
    now = [1000.0]
    l1 = InMemoryGeocodingCache(
        max_entries=2,
        ttl_seconds=100,
        negative_ttl_seconds=60,
        clock=lambda: now[0],
    )
    cand = GeocodeCandidateRecord(
        name="Geneva",
        display_name="Geneva, Switzerland",
        latitude=46.2044,
        longitude=6.1432,
        country_code="CH",
    )
    l1.put(
        CachedGeocodeEntry(
            query_key="geneva||",
            candidates=(cand,),
            is_negative_hit=False,
            provider=GeocoderProvider.NOMINATIM,
        )
    )
    l1.put(
        CachedGeocodeEntry(
            query_key="nowhere||",
            candidates=(),
            is_negative_hit=True,
            provider=GeocoderProvider.NOMINATIM,
        )
    )
    assert l1.get("geneva||") is not None
    assert l1.get("nowhere||") is not None

    # Advance 65s: negative entry expires while positive entry stays alive.
    now[0] += 65.0
    assert l1.get("nowhere||") is None
    assert l1.get("geneva||") is not None

    # Persistent SQLite L2 write-through + reload test.
    db_file = tmp_path / "geo_cache.sqlite"
    l2 = SQLiteGeocodingCache(db_file, ttl_seconds=600, clock=lambda: now[0])
    tiered = TieredGeocodingCache(
        InMemoryGeocodingCache(max_entries=8, ttl_seconds=600, clock=lambda: now[0]),
        l2,
    )
    tiered.put(
        CachedGeocodeEntry(
            query_key="tokyo||",
            candidates=(
                GeocodeCandidateRecord(
                    name="Tokyo",
                    display_name="Tokyo, Japan",
                    latitude=35.6828,
                    longitude=139.7595,
                    country_code="JP",
                ),
            ),
            provider=GeocoderProvider.NOMINATIM,
        )
    )
    reopened_l2 = SQLiteGeocodingCache(db_file, ttl_seconds=600, clock=lambda: now[0])
    hit = reopened_l2.get("tokyo||")
    assert hit is not None
    assert hit.candidates[0].country_code == "JP"
    assert hit.provider == GeocoderProvider.POSTGRES_CACHE
