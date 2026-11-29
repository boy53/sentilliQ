"""Thread-safe L1 LRU+TTL cache and L1/L2 tiered geocoding cache."""

import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock

from shared.interfaces.geocoder import CachedGeocodeEntry, GeocodingCacheProtocol


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Operational telemetry counters for InMemoryGeocodingCache."""

    hits: int
    misses: int
    negative_hits: int
    evictions: int
    size: int


class InMemoryGeocodingCache:
    """Thread-safe LRU + TTL in-memory cache supporting positive and negative hits."""

    def __init__(
        self,
        *,
        max_entries: int = 2048,
        ttl_seconds: int = 604_800,
        negative_ttl_seconds: int = 3600,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries must be positive.")
        if ttl_seconds <= 0 or negative_ttl_seconds <= 0:
            raise ValueError("TTL values must be positive.")

        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._negative_ttl_seconds = negative_ttl_seconds
        self._clock = clock or time.monotonic
        self._lock = RLock()
        self._store: OrderedDict[str, tuple[float, CachedGeocodeEntry]] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._negative_hits = 0
        self._evictions = 0

    def get(self, query_key: str) -> CachedGeocodeEntry | None:
        """Return a non-expired cached entry for query_key, or None on miss/expiry."""
        with self._lock:
            item = self._store.get(query_key)
            if item is None:
                self._misses += 1
                return None

            expires_at, entry = item
            if self._clock() >= expires_at:
                del self._store[query_key]
                self._misses += 1
                return None

            self._store.move_to_end(query_key)
            self._hits += 1
            if entry.is_negative_hit:
                self._negative_hits += 1
            return entry

    def put(self, entry: CachedGeocodeEntry) -> None:
        """Insert or refresh an entry with positive or negative TTL and LRU eviction."""
        ttl = self._negative_ttl_seconds if entry.is_negative_hit else self._ttl_seconds
        expires_at = self._clock() + float(ttl)
        with self._lock:
            if entry.query_key in self._store:
                self._store.move_to_end(entry.query_key)
            self._store[entry.query_key] = (expires_at, entry)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)
                self._evictions += 1

    def clear(self) -> None:
        """Remove all cached entries and reset telemetry counters."""
        with self._lock:
            self._store.clear()
            self._hits = 0
            self._misses = 0
            self._negative_hits = 0
            self._evictions = 0

    def stats(self) -> CacheStats:
        """Return a snapshot of cache hit, miss, eviction, and size metrics."""
        with self._lock:
            return CacheStats(
                hits=self._hits,
                misses=self._misses,
                negative_hits=self._negative_hits,
                evictions=self._evictions,
                size=len(self._store),
            )


class TieredGeocodingCache:
    """Two-tier cache checking L1 in-memory LRU before L2 durable cache."""

    def __init__(
        self,
        l1: InMemoryGeocodingCache,
        l2: GeocodingCacheProtocol | None = None,
    ) -> None:
        self._l1 = l1
        self._l2 = l2

    def get(self, query_key: str) -> CachedGeocodeEntry | None:
        """Fetch from L1 memory cache, falling back to L2 cache and backfilling L1."""
        hit = self._l1.get(query_key)
        if hit is not None:
            return hit
        if self._l2 is None:
            return None
        l2_hit = self._l2.get(query_key)
        if l2_hit is not None:
            self._l1.put(l2_hit)
        return l2_hit

    def put(self, entry: CachedGeocodeEntry) -> None:
        """Write through to L1 cache and optional L2 durable cache."""
        self._l1.put(entry)
        if self._l2 is not None:
            self._l2.put(entry)
