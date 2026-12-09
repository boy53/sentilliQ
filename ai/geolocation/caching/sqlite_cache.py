"""Persistent stdlib sqlite3 geocoding cache decoupled from SQLAlchemy/PostgreSQL."""

import json
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from threading import Lock

from shared.contracts.enums import GeocoderProvider
from shared.interfaces.geocoder import CachedGeocodeEntry, GeocodeCandidateRecord


class SQLiteGeocodingCache:
    """Durable file-backed geocoding cache storing positive and negative hits."""

    def __init__(
        self,
        db_path: Path,
        *,
        ttl_seconds: int = 604_800,
        negative_ttl_seconds: int = 3600,
        provider: GeocoderProvider = GeocoderProvider.POSTGRES_CACHE,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ttl_seconds = ttl_seconds
        self._negative_ttl_seconds = negative_ttl_seconds
        self._provider = provider
        self._clock = clock or time.time
        self._lock = Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self._db_path), timeout=5.0)

    def _init_schema(self) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS geocoding_cache (
                    query_key TEXT PRIMARY KEY,
                    candidates_json TEXT NOT NULL,
                    is_negative_hit INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def get(self, query_key: str) -> CachedGeocodeEntry | None:
        """Fetch non-expired CachedGeocodeEntry from SQLite, purging expired rows."""
        now = self._clock()
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT candidates_json, is_negative_hit, provider, expires_at
                FROM geocoding_cache
                WHERE query_key = ?
                """,
                (query_key,),
            ).fetchone()
            if row is None:
                return None

            candidates_json, is_neg_int, provider_str, expires_at = row
            if now >= float(expires_at):
                conn.execute(
                    "DELETE FROM geocoding_cache WHERE query_key = ? AND expires_at <= ?",
                    (query_key, now),
                )
                conn.commit()
                return None

        raw_list = json.loads(candidates_json)
        candidates = tuple(GeocodeCandidateRecord(**item) for item in raw_list)
        try:
            resolved_provider = GeocoderProvider(provider_str)
        except ValueError:
            resolved_provider = self._provider
        return CachedGeocodeEntry(
            query_key=query_key,
            candidates=candidates,
            is_negative_hit=bool(is_neg_int),
            provider=resolved_provider,
        )

    def put(self, entry: CachedGeocodeEntry) -> None:
        """Insert or update a CachedGeocodeEntry row in SQLite."""
        ttl = self._negative_ttl_seconds if entry.is_negative_hit else self._ttl_seconds
        expires_at = self._clock() + float(ttl)
        payload = json.dumps([asdict(cand) for cand in entry.candidates])
        provider_val = (
            self._provider.value
            if entry.provider == GeocoderProvider.NOMINATIM
            else (entry.provider.value)
        )
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO geocoding_cache (
                    query_key, candidates_json, is_negative_hit, provider, expires_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(query_key) DO UPDATE SET
                    candidates_json = excluded.candidates_json,
                    is_negative_hit = excluded.is_negative_hit,
                    provider = excluded.provider,
                    expires_at = excluded.expires_at
                """,
                (
                    entry.query_key,
                    payload,
                    1 if entry.is_negative_hit else 0,
                    provider_val,
                    expires_at,
                ),
            )
            conn.commit()
