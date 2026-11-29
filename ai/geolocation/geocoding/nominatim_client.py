"""GeoPy Nominatim client enforcing User-Agent, rate limiting, and bounds checks."""

import math
import time
from collections.abc import Callable
from threading import Lock
from typing import Any, Protocol

from ai.geolocation.config import GeolocationConfig
from shared.exceptions import DomainError, ServiceUnavailableError
from shared.interfaces.geocoder import GeocodeCandidateRecord

_GLOBAL_NOMINATIM_LOCK = Lock()
_LAST_NOMINATIM_CALL_MONOTONIC: float = 0.0


class GeocoderError(DomainError):
    """Base error raised for geocoder configuration or runtime failures."""


class GeocoderPolicyError(GeocoderError):
    """Raised when Nominatim usage policy guardrails are violated."""


class GeocoderRateLimitedError(GeocoderError):
    """Raised when Nominatim rejects requests with HTTP 429 or quota errors."""


class GeocoderOfflineError(ServiceUnavailableError):
    """Raised when live Nominatim is disabled, unreachable, or times out."""


class GeocoderClientProtocol(Protocol):
    """Protocol implemented by NominatimGeocoderClient and deterministic test doubles."""

    def geocode_candidates(
        self,
        query: str,
        *,
        country_codes: str | None = None,
    ) -> list[GeocodeCandidateRecord]:
        """Return candidate geocoding matches sorted by provider relevance."""


def _normalize_iso2_country(raw_code: Any) -> str | None:
    if not isinstance(raw_code, str):
        return None
    cleaned = raw_code.strip().upper()
    if len(cleaned) == 2 and cleaned.isascii() and cleaned.isalpha():
        return cleaned
    return None


def _parse_importance(raw_payload: dict[str, Any]) -> float:
    val = raw_payload.get("importance")
    if val is None:
        return 0.5
    try:
        parsed = float(val)
    except (TypeError, ValueError):
        return 0.5
    if not math.isfinite(parsed):
        return 0.5
    return max(0.0, min(1.0, parsed))


def _location_to_candidate(loc: Any, *, fallback_name: str) -> GeocodeCandidateRecord | None:
    try:
        lat = float(loc.latitude)
        lon = float(loc.longitude)
    except (AttributeError, TypeError, ValueError):
        return None

    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None

    raw = getattr(loc, "raw", None)
    raw_dict = raw if isinstance(raw, dict) else {}
    address = raw_dict.get("address")
    addr_dict = address if isinstance(address, dict) else {}

    display_name = str(getattr(loc, "address", "") or raw_dict.get("display_name") or "").strip()
    if not display_name:
        display_name = fallback_name

    name_val = str(
        raw_dict.get("name")
        or addr_dict.get("city")
        or addr_dict.get("town")
        or addr_dict.get("state")
        or addr_dict.get("country")
        or display_name.split(",", 1)[0]
    ).strip()
    if not name_val:
        name_val = fallback_name

    state_or_admin = (
        addr_dict.get("state")
        or addr_dict.get("region")
        or addr_dict.get("province")
        or addr_dict.get("county")
    )
    place_type = raw_dict.get("addresstype") or raw_dict.get("type") or raw_dict.get("class")
    admin_level = raw_dict.get("addresstype") or raw_dict.get("type")

    return GeocodeCandidateRecord(
        name=name_val[:255],
        display_name=display_name[:500],
        latitude=round(lat, 6),
        longitude=round(lon, 6),
        country_code=_normalize_iso2_country(addr_dict.get("country_code")),
        country_name=str(addr_dict["country"]).strip() if addr_dict.get("country") else None,
        state_or_admin=str(state_or_admin).strip() if state_or_admin else None,
        admin_level=str(admin_level).strip()[:100] if admin_level else None,
        place_type=str(place_type).strip().lower() if place_type else None,
        importance=_parse_importance(raw_dict),
    )


class NominatimGeocoderClient:
    """Rate-limited, policy-compliant OSM Nominatim client wrapping GeoPy."""

    def __init__(
        self,
        config: GeolocationConfig | None = None,
        *,
        geopy_geocoder: Any | None = None,
        sleep_fn: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._config = config or GeolocationConfig()
        if self._config.min_delay_seconds < 1.0:
            raise GeocoderPolicyError("Nominatim min_delay_seconds must be >= 1.0 second.")

        self._injected_geocoder = geopy_geocoder
        self._has_custom_clock = clock is not None
        self._sleep = sleep_fn or time.sleep
        self._clock = clock or time.monotonic
        self._instance_lock = Lock()
        self._instance_last_call: float = 0.0
        self._geocoder: Any | None = geopy_geocoder
        self._rate_limited_call: Any | None = None

    def _ensure_geocoder(self) -> Any:
        if self._rate_limited_call is not None:
            return self._rate_limited_call

        if self._geocoder is None:
            if not self._config.allow_live_nominatim:
                raise GeocoderOfflineError(
                    "Live Nominatim geocoding is disabled by GeolocationConfig."
                )
            from geopy.geocoders import Nominatim

            self._geocoder = Nominatim(
                user_agent=self._config.effective_user_agent(),
                domain=self._config.nominatim_domain,
                scheme=self._config.nominatim_scheme,
                timeout=self._config.timeout_seconds,
            )

        from geopy.extra.rate_limiter import RateLimiter

        # Disable duplicate RateLimiter sleeping when a custom injected client/clock
        # is tested via _enforce_global_rate_limit(sleep_fn).
        limiter_delay = (
            0.0 if self._injected_geocoder is not None else (self._config.min_delay_seconds)
        )
        self._rate_limited_call = RateLimiter(
            self._geocoder.geocode,
            min_delay_seconds=limiter_delay,
            max_retries=self._config.max_retries_on_error,
            error_wait_seconds=self._config.min_delay_seconds,
            swallow_exceptions=False,
            return_value_on_exception=None,
        )
        return self._rate_limited_call

    def _enforce_global_rate_limit(self) -> None:
        global _LAST_NOMINATIM_CALL_MONOTONIC
        if self._has_custom_clock or self._injected_geocoder is not None:
            with self._instance_lock:
                now = self._clock()
                elapsed = now - self._instance_last_call
                if self._instance_last_call > 0.0 and elapsed < self._config.min_delay_seconds:
                    wait_for = self._config.min_delay_seconds - elapsed
                    self._sleep(wait_for)
                self._instance_last_call = self._clock()
            return

        with _GLOBAL_NOMINATIM_LOCK:
            now = self._clock()
            elapsed = now - _LAST_NOMINATIM_CALL_MONOTONIC
            if _LAST_NOMINATIM_CALL_MONOTONIC > 0.0 and elapsed < self._config.min_delay_seconds:
                wait_for = self._config.min_delay_seconds - elapsed
                self._sleep(wait_for)
            _LAST_NOMINATIM_CALL_MONOTONIC = self._clock()

    def geocode_candidates(
        self,
        query: str,
        *,
        country_codes: str | None = None,
    ) -> list[GeocodeCandidateRecord]:
        """Query Nominatim (or injected GeoPy client) and return validated candidates."""
        cleaned_query = " ".join(query.strip().split())
        if not cleaned_query:
            return []

        from geopy.exc import (
            GeocoderQuotaExceeded,
            GeocoderRateLimited,
            GeocoderServiceError,
            GeocoderTimedOut,
            GeocoderUnavailable,
            GeopyError,
        )

        geocode_fn = self._ensure_geocoder()
        self._enforce_global_rate_limit()

        kwargs: dict[str, Any] = {
            "exactly_one": False,
            "limit": self._config.max_candidates_per_query,
            "addressdetails": True,
            "language": self._config.nominatim_language,
        }
        if country_codes:
            kwargs["country_codes"] = country_codes.lower()

        try:
            raw_results = geocode_fn(cleaned_query, **kwargs)
        except (GeocoderRateLimited, GeocoderQuotaExceeded) as exc:
            raise GeocoderRateLimitedError(
                f"Nominatim rate-limited query '{cleaned_query}': {exc}"
            ) from exc
        except (GeocoderTimedOut, GeocoderUnavailable, GeocoderServiceError, OSError) as exc:
            msg = str(exc)
            if "429" in msg or "rate" in msg.lower():
                raise GeocoderRateLimitedError(
                    f"Nominatim rate-limited query '{cleaned_query}': {exc}"
                ) from exc
            raise GeocoderOfflineError(
                f"Nominatim unavailable for query '{cleaned_query}': {exc}"
            ) from exc
        except GeopyError as exc:
            raise GeocoderOfflineError(f"GeoPy error for query '{cleaned_query}': {exc}") from exc

        if raw_results is None:
            return []
        if not isinstance(raw_results, list | tuple):
            raw_results = [raw_results]

        candidates: list[GeocodeCandidateRecord] = []
        for item in raw_results:
            cand = _location_to_candidate(item, fallback_name=cleaned_query)
            if cand is not None:
                candidates.append(cand)
        return candidates
