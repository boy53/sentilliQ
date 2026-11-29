# OSM Nominatim Geocoding Usage Policy & Caching Compliance

All OpenStreetMap **Nominatim** usage in `ai/geolocation/` enforces the OpenStreetMap Foundation Nominatim Usage Policy programmatically in [`GeolocationConfig`](../ai/geolocation/config.py), [`NominatimGeocoderClient`](../ai/geolocation/geocoding/nominatim_client.py), and [`GeolocationService`](../ai/geolocation/inference/service.py).

---

## 1. Mandatory Policy Controls

| Requirement | Implementation Guardrail | Location |
| :--- | :--- | :--- |
| **Custom `User-Agent`** | Rejects missing/short (`< 8` chars) strings and generic prefixes (`geopy`, `python-requests`, `urllib`, `mozilla`, `curl`); appends optional `contact_email`. | `GeolocationConfig._validate_user_agent` |
| **Rate Limit (`>= 1 req/sec`)** | `min_delay_seconds` defaults to `1.1s` and enforces a strict lower bound `ge=1.0`; enforced across threads via `_GLOBAL_NOMINATIM_LOCK` plus GeoPy `RateLimiter`. | `NominatimGeocoderClient` |
| **No Automated Retry Storms** | `max_retries_on_error` defaults to `0` (`le=1`); HTTP `429` / quota / timeout failures surface immediately as typed `GeocoderRateLimitedError` or `GeocoderOfflineError`. | `NominatimGeocoderClient.geocode_candidates` |
| **Per-Job Online Query Budget** | `max_online_queries_per_call` defaults to `10`; repeated mentions deduplicate cleanly and excess cache-miss entities stop with `reason="rate_limited"`. | `GeolocationService._lookup_candidates` |
| **HTTPS & Address Details** | Uses `https://nominatim.openstreetmap.org` (`addressdetails=True`, `exactly_one=False`, `limit <= 5`) and validates WGS-84 coordinates and uppercase ISO-2 `country_code`. | `NominatimGeocoderClient._location_to_candidate` |

---

## 2. Caching Strategy (L1 In-Memory + L2 Durable Cache)

To prevent duplicate queries against Nominatim:
1. **Intra-request & Cross-request Keying**: Queries are keyed deterministically via `make_geocode_cache_key(normalized_name, qualifier, country_bias)` so identical places across `user_text` and `ocr_text` trigger at most one external lookup.
2. **L1 `InMemoryGeocodingCache`**: Thread-safe LRU cache bounded by `cache_max_entries=2048`, storing positive matches for `cache_ttl_seconds=604800` (7 days) and `"no_match"` negative results for `negative_cache_ttl_seconds=3600` (1 hour).
3. **L2 Durable Cache (`GeocodingCacheProtocol`)**: `SQLiteGeocodingCache` provides zero-PostgreSQL local persistence when `sqlite_cache_path` is set, and FastAPI/backend deployments can inject a PostgreSQL-backed `GeocodingCacheProtocol` adapter without modifying `ai/geolocation/`.
4. **Transient Errors Are Never Cached**: `GeocoderRateLimitedError` and `GeocoderOfflineError` bypass cache insertion so transient outages recover immediately once connectivity returns.

---

## 3. Offline CI & Testing Policy

- **Zero Live Nominatim Calls in Automated Tests**: All unit and integration tests under `ai/geolocation/tests/` use `FakeGeocoderClient`, `FakeGeopyNominatim`, or `allow_live_nominatim=False`.
- Run standalone geolocation tests:

```powershell
$VenvPython = "$env:LOCALAPPDATA\multimodal-misinfo-fyp\backend-venv\Scripts\python.exe"
Push-Location backend
& $VenvPython -m pytest ../ai/geolocation/tests -v
Pop-Location
```
