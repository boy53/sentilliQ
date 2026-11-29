"""End-to-end GeolocationService, caching budget, offline handling, and DAG tests."""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

from ai.geolocation.config import GeolocationConfig
from ai.geolocation.inference.service import GeolocationService
from ai.geolocation.tests.conftest import FakeGeocoderClient, canonical_catalog
from shared.contracts.enums import LocationEntityType, LocationProvenance, ModuleStatus
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NamedEntity
from shared.contracts.vision import GPSCoordinates

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_service_resolves_text_and_caches_repeated_queries() -> None:
    """Repeated location lookups reuse cache without issuing duplicate Nominatim queries."""
    geocoder = FakeGeocoderClient(canonical_catalog())
    service = GeolocationService(GeolocationConfig(), geocoder=geocoder)

    res1 = service.analyze(
        user_text="Authorities in Geneva briefed diplomats on Monday.",
        ocr_text="GENEVA PRESS BRIEFING",
    )
    assert res1.status == ModuleStatus.SUCCESS
    assert len(geocoder.calls) == 1
    assert {loc.provenance for loc in res1.locations} >= {LocationProvenance.USER_TEXT}

    res2 = service.analyze(user_text="Further talks resumed in Geneva today.")
    assert res2.status == ModuleStatus.SUCCESS
    # Second invocation hits L1 cache -> zero extra geocoder queries.
    assert len(geocoder.calls) == 1

    round_tripped = GeolocationResult.model_validate_json(json.dumps(res2.model_dump(mode="json")))
    assert round_tripped.locations[0].country_code == "CH"


def test_service_handles_missing_entities_offline_rate_limit_and_exif_conflict() -> None:
    """Offline, rate-limited, unresolved mentions, and EXIF conflicts degrade cleanly."""
    geocoder = FakeGeocoderClient(canonical_catalog())
    service = GeolocationService(
        GeolocationConfig(max_online_queries_per_call=1),
        geocoder=geocoder,
    )

    empty_res = service.analyze(user_text="Economic figures improved slightly last quarter.")
    assert empty_res.status == ModuleStatus.MISSING_RESULTS
    assert empty_res.confidence is None
    assert empty_res.locations == []

    # Two distinct cities with cap=1 -> first resolves, second hits query budget cap.
    capped_res = service.analyze(
        entities=[
            NamedEntity(
                text="Geneva",
                label="GPE",
                start_char=0,
                end_char=6,
                source="user_text",
                is_geographic=True,
                location_entity_type=LocationEntityType.GPE,
            ),
            NamedEntity(
                text="Tokyo",
                label="GPE",
                start_char=10,
                end_char=15,
                source="user_text",
                is_geographic=True,
                location_entity_type=LocationEntityType.GPE,
            ),
            NamedEntity(
                text="Jeff Bezos",
                label="PERSON",
                start_char=20,
                end_char=30,
                source="user_text",
                is_geographic=False,
            ),
        ],
        exif_gps=GPSCoordinates(latitude=35.6828, longitude=139.7595),
    )
    assert capped_res.status == ModuleStatus.SUCCESS
    assert capped_res.exif_gps_present is True
    assert capped_res.coordinate_conflict_detected is True
    assert any(
        u.surface_form == "Tokyo" and u.reason == "rate_limited"
        for u in capped_res.unresolved_mentions
    )

    # Purely offline failure returns missing_results + unresolved_mention without guessing coords.
    offline_service = GeolocationService(
        GeolocationConfig(),
        geocoder=FakeGeocoderClient(canonical_catalog()),
    )
    off_res = offline_service.analyze(
        entities=[
            NamedEntity(
                text="offline_city",
                label="GPE",
                start_char=0,
                end_char=12,
                source="user_text",
                is_geographic=True,
                location_entity_type=LocationEntityType.GPE,
            )
        ]
    )
    assert off_res.status == ModuleStatus.MISSING_RESULTS
    assert off_res.locations == []
    assert len(off_res.unresolved_mentions) == 1
    assert off_res.unresolved_mentions[0].reason == "geocoder_offline"


def test_geolocation_dag_isolation_and_lazy_imports() -> None:
    """ai/geolocation never imports sibling AI/React/DB packages and lazy-loads heavy deps."""
    geo_root = REPO_ROOT / "ai" / "geolocation"
    forbidden = (
        "ai.nlp",
        "ai.vision",
        "ai.ocr",
        "ai.fusion",
        "backend",
        "app",
        "sqlalchemy",
    )
    for py_file in geo_root.rglob("*.py"):
        if "tests" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden), f"{py_file}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden), f"{py_file}: {node.module}"

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    code = (
        "import sys, ai.geolocation.inference.service; "
        "bad = [m for m in ('spacy', 'geopy', 'torch', 'transformers', 'easyocr', 'cv2') "
        "if m in sys.modules]; "
        "assert not bad, f'Unexpected heavy imports on module import: {bad}'"
    )
    subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT), env=env, check=True)
