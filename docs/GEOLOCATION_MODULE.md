# Geospatial Intelligence Module (`ai/geolocation/`)

Domain-isolated geoparsing, toponym normalization, context-aware disambiguation, and policy-compliant geocoding service returning the shared [`GeolocationResult`](../shared/contracts/geolocation.py) contract.

---

## 1. Architecture & Data Flow

```mermaid
flowchart LR
    IN["user_text / ocr_text / NamedEntity[] / exif_gps"] --> EXT["SpacyGeoExtractor & filter_named_entities (GPE, LOC, FAC only)"]
    EXT --> NORM["normalize_place_name & is_plausible_location_mention"]
    NORM --> CACHE["TieredGeocodingCache (L1 In-Memory LRU+TTL + L2 SQLite/DB Protocol)"]
    CACHE -->|"Cache Miss (< 10/call)"| NOM["NominatimGeocoderClient (GeoPy + >=1.1s Rate Limit)"]
    CACHE -->|"Cache Hit"| DIS["disambiguate_candidates & DocumentGeoContext"]
    NOM --> DIS
    DIS -->|"Clear Match"| LOC["ResolvedLocation"]
    DIS -->|"Near-Tied Ambiguity / Offline / Rate Limit"| UNR["UnresolvedLocationMention (No Guessing)"]
    LOC --> EXIF["EXIF GPS Merge & detect_exif_coordinate_conflict"]
    UNR --> OUT["Validated GeolocationResult"]
    EXIF --> OUT
```

### Dependency Isolation & Lazy Imports
- `ai/geolocation/` never imports `ai.nlp`, `ai.vision`, `ai.ocr`, `ai.fusion`, `backend`, `app`, or `sqlalchemy`.
- `spacy` and `geopy` are imported lazily inside functions/methods so `import ai.geolocation.inference.service` loads zero heavy ML or GIS packages at backend startup.
- External database caching is decoupled behind `GeocodingCacheProtocol` in [`shared/interfaces/geocoder.py`](../shared/interfaces/geocoder.py).

---

## 2. Directory Layout

```text
ai/geolocation/
├── __init__.py
├── config.py                       # Frozen GeolocationConfig & Nominatim policy validators
├── extraction/
│   ├── normalizer.py               # Unicode/possessive cleanup, abbrev expansion, stopword rejection
│   └── ner.py                      # SpacyGeoExtractor (en_core_web_sm fallback) & entity filtering
├── caching/
│   ├── memory_cache.py             # Thread-safe LRU + TTL L1 cache & TieredGeocodingCache
│   └── sqlite_cache.py             # Persistent stdlib sqlite3 L2 cache (positive & negative TTLs)
├── geocoding/
│   └── nominatim_client.py         # GeoPy Nominatim client, global lock, >=1.0s rate limit, error map
├── resolution/
│   └── disambiguator.py            # Context-aware disambiguation, tie refusal & EXIF conflict check
├── evaluation/
│   └── metrics.py                  # geodesic_error_km & accuracy_at_km (25km / 161km)
├── inference/
│   └── service.py                  # GeolocationService implementing GeolocationServiceProtocol
└── tests/                          # Offline deterministic tests (zero live Nominatim calls)
```

---

## 3. Non-Location Rejection, Ambiguity & No-Guessing Guardrails

1. **Strict Entity Filtering**: `filter_named_entities` and `SpacyGeoExtractor` accept only `GPE`, `LOC`, and `FAC` entities (rejecting `PERSON`, `ORG`, `NORP`, `DATE`, etc.). `is_plausible_location_mention` additionally discards URLs, `@handles`, `#hashtags`, numeric/clock/percent tokens, and generic social-UI stopwords.
2. **Place Normalization & Paired Qualifiers**: `normalize_place_name` strips possessives (`"Geneva's"` -> `"Geneva"`), leading `"the "`, and expands abbreviations (`"U.S.A."` -> `"United States"`, `"Washington D.C."` -> `"Washington, D.C."`), while `extract_paired_qualifier` captures immediate administrative qualifiers (`"Springfield, Illinois"` -> `paired_qualifier="Illinois"`).
3. **Context-Aware Disambiguation**: `extract_document_context` aggregates unambiguous co-occurring countries, US states, and regional city cues (e.g., `"Tbilisi"` -> `GE`, `"Atlanta"` -> `US`/`Georgia`) to score ambiguous candidates.
4. **Refusal to Guess Coordinates**:
   - Near-tied distinct places without disambiguating context (`margin < tie_refusal_margin`) are refused as `UnresolvedLocationMention(reason="ambiguous_low_confidence")`.
   - Failed, rate-limited, or disabled lookups are recorded explicitly under `unresolved_mentions` (`"no_match"`, `"rate_limited"`, `"geocoder_offline"`) and omitted from `locations`.
   - Clear primary candidates for known ambiguous names lacking confirmation (`"Springfield"`, `"Georgia"`, etc.) are capped below `0.50` (`ModuleStatus.LOW_CONFIDENCE`) with an explicit `ambiguity_note`.
5. **EXIF GPS Integration & Conflict Check**: Validated `GPSCoordinates` from visual EXIF metadata are attached with `provenance="exif_gps"` and `provider="exif_metadata"`. When all resolved text/OCR locations lie beyond `conflict_distance_km` (`250.0 km`), `coordinate_conflict_detected=True` is raised alongside a human-readable `conflict_summary`.
