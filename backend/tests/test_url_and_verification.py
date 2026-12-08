"""Tests for POST /api/v1/analyze/url, URL fetcher SSRF/HTML/size guards, and verification APIs."""

import io
import json
import socket
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from app.core.config import Settings
from app.core.exceptions import AppError, PayloadTooLargeError, UnsupportedMediaTypeError
from app.db.models import Analysis, Base, ModuleResult, UploadedFileMetadata
from app.db.session import dispose_engine, get_engine
from app.dependencies import (
    get_fusion_service,
    get_geolocation_service,
    get_nlp_service,
    get_ocr_service,
    get_url_fetcher_service,
    get_verification_service,
    get_vision_service,
)
from app.main import create_app
from app.services.url_fetcher import UrlFetcherService, validate_and_normalize_url
from app.services.verification_service import EvidenceVerificationService
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from shared.contracts.common import ModelMetadata
from shared.contracts.enums import (
    ErrorCode,
    GeocoderProvider,
    InputType,
    LocationEntityType,
    LocationProvenance,
    ModelRuntime,
    ModuleStatus,
    RiskTier,
)
from shared.contracts.geolocation import GeolocationResult, ResolvedLocation
from shared.contracts.nlp import CredibilityPrediction, NamedEntity, NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import ELAArtifact, ManipulationPrediction, VisionResult


def _make_jpeg_bytes(size: tuple[int, int] = (128, 128)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (48, 112, 168)).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _public_resolver(*_args: object, **_kwargs: object) -> list[tuple[object, ...]]:
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]


class _StubNLP:
    def analyze(self, *, user_text: str | None = None, ocr_text: str | None = None) -> NLPResult:
        combined = (user_text or ocr_text or "").strip()
        tokens = combined.split()
        entities = [
            NamedEntity(
                text="Geneva",
                label="GPE",
                start_char=0,
                end_char=6,
                source="user_text",
                is_geographic=True,
                location_entity_type=LocationEntityType.GPE,
                confidence=0.92,
            )
        ]
        return NLPResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.84,
            model_meta=ModelMetadata(
                model_id="stub-tinybert",
                model_version="1.0.0",
                runtime=ModelRuntime.PYTORCH,
                calibrated=True,
            ),
            alphabetic_token_count=max(20, len(tokens)),
            verdict="potentially_fake",
            predicted_label="misleading",
            label_probabilities={"misleading": 0.72, "reliable": 0.28},
            credibility=CredibilityPrediction(
                risk_score=0.72,
                risk_tier=RiskTier.HIGH,
                confidence=0.84,
            ),
            entities=entities,
        )


class _StubVision:
    def analyze(
        self,
        media_path: str | Path,
        *,
        input_type: InputType = InputType.IMAGE,
        declared_mime_type: str | None = None,
        shared_frames: object | None = None,
        artifact_output_dir: Path | None = None,
        artifact_url_prefix: str | None = None,
    ) -> VisionResult:
        del media_path, input_type, declared_mime_type, shared_frames
        ela_url: str | None = None
        if artifact_output_dir is not None:
            ela_path = Path(artifact_output_dir) / "hero_ela.png"
            ela_path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (32, 32), (210, 50, 50)).save(ela_path, format="PNG")
            ela_url = (
                f"{artifact_url_prefix}/hero_ela.png" if artifact_url_prefix else str(ela_path)
            )
        return VisionResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.81,
            model_meta=ModelMetadata(
                model_id="stub-dinov2",
                model_version="1.0.0",
                runtime=ModelRuntime.PYTORCH,
                is_baseline=True,
            ),
            sampled_frame_count=1,
            visual_risk_score=0.64,
            ela=ELAArtifact(
                status=ModuleStatus.SUCCESS,
                anomaly_score=0.42,
                artifact_url=ela_url,
            ),
            manipulation=ManipulationPrediction(
                status=ModuleStatus.SUCCESS,
                manipulation_score=0.64,
                risk_tier=RiskTier.MODERATE,
                confidence=0.81,
                is_synthetic_suspected=True,
            ),
        )


class _StubOCR:
    def extract(
        self,
        media_path: str | Path,
        *,
        input_type: InputType = InputType.IMAGE,
        declared_mime_type: str | None = None,
        shared_frames: object | None = None,
        languages: tuple[str, ...] | None = None,
    ) -> OCRResult:
        del media_path, input_type, declared_mime_type, shared_frames, languages
        return OCRResult(
            status=ModuleStatus.MISSING_RESULTS,
            status_reason="No text overlays present in hero photo.",
            frames_sampled=1,
        )


class _StubGeo:
    def analyze(
        self,
        *,
        entities: list[NamedEntity] | None = None,
        user_text: str | None = None,
        ocr_text: str | None = None,
        exif_gps: object | None = None,
    ) -> GeolocationResult:
        del entities, user_text, ocr_text, exif_gps
        return GeolocationResult(
            status=ModuleStatus.SUCCESS,
            confidence=0.90,
            locations=[
                ResolvedLocation(
                    surface_form="Geneva",
                    resolved_name="Geneva, Switzerland",
                    entity_type=LocationEntityType.GPE,
                    provenance=LocationProvenance.USER_TEXT,
                    latitude=46.2044,
                    longitude=6.1432,
                    country_code="CH",
                    admin_level="city",
                    provider=GeocoderProvider.GEONAMESCACHE,
                    confidence=0.90,
                )
            ],
        )


def test_url_validator_blocks_bad_schemes_and_private_ssrf_targets() -> None:
    """Bad schemes, embedded credentials, loopback IPs, and private DNS targets raise 422."""
    for bad in [
        "",
        "   ",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "https://user:pass@example.com/article",
        "http://127.0.0.1/secret",
        "http://localhost:8000/internal",
        "https://169.254.169.254/latest/meta-data",
    ]:
        with pytest.raises(AppError) as exc_info:
            validate_and_normalize_url(bad)
        assert exc_info.value.status_code == 422

    def _private_dns(*_args: object, **_kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 443))]

    with pytest.raises(AppError) as dns_exc:
        validate_and_normalize_url("https://internal.corp.example/news", resolver=_private_dns)
    assert dns_exc.value.status_code == 422


def test_url_fetcher_extracts_html_text_and_hero_image_and_enforces_limits() -> None:
    """UrlFetcher rejects non-HTML and oversized payloads while extracting article prose/image."""
    jpeg_bytes = _make_jpeg_bytes()
    html_doc = (
        "<!doctype html><html><head>"
        "<title>Geneva Officials Deny Viral Bridge Rumor</title>"
        '<meta property="og:image" content="/images/hero.jpg">'
        "<script>window.__secret = 'ignored script code';</script>"
        "</head><body>"
        "<nav>Home | World | Login</nav>"
        "<article>"
        "<p>Transport authorities in Geneva issued a detailed public bulletin today rejecting "
        "viral social posts that falsely claimed central commuter bridges collapsed overnight.</p>"
        "<p>Inspectors confirmed regular morning rail service resumed on schedule across every "
        "route.</p>"
        '<img src="/images/icon.svg" alt="icon"/>'
        "</article>"
        "<footer>Copyright Example Media</footer>"
        "</body></html>"
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/pdf":
            return httpx.Response(
                200,
                content=b"%PDF-1.4...",
                headers={"content-type": "application/pdf"},
            )
        if request.url.path == "/huge":
            return httpx.Response(
                200,
                content=b"<html><body>" + (b"x" * 5000) + b"</body></html>",
                headers={"content-type": "text/html; charset=utf-8"},
            )
        if request.url.path == "/redirect-local":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/private"})
        if request.url.path == "/images/hero.jpg":
            return httpx.Response(200, content=jpeg_bytes, headers={"content-type": "image/jpeg"})
        return httpx.Response(
            200,
            text=html_doc,
            headers={"content-type": "text/html; charset=utf-8"},
        )

    transport = httpx.MockTransport(_handler)
    fetcher = UrlFetcherService(
        max_page_bytes=4096,
        max_images_to_inspect=1,
        resolver=_public_resolver,
        client_factory=lambda: httpx.Client(transport=transport, follow_redirects=False),
    )

    with pytest.raises(UnsupportedMediaTypeError):
        fetcher.fetch("https://news.example.com/pdf")

    with pytest.raises(PayloadTooLargeError):
        fetcher.fetch("https://news.example.com/huge")

    with pytest.raises(AppError) as redir_exc:
        fetcher.fetch("https://news.example.com/redirect-local")
    assert redir_exc.value.status_code == 422

    extracted = fetcher.fetch("https://news.example.com/article#section")
    assert extracted.page_title == "Geneva Officials Deny Viral Bridge Rumor"
    assert "Transport authorities in Geneva" in extracted.extracted_text
    assert "ignored script code" not in extracted.extracted_text
    assert "Copyright Example Media" not in extracted.extracted_text
    assert extracted.images_found == 1
    assert len(extracted.downloaded_images) == 1
    assert extracted.downloaded_images[0].mime_type == "image/jpeg"


def test_verification_service_graceful_missing_keys_toggles_and_mocked_apis() -> None:
    """Missing keys degrade to unavailable; disabled toggles report disabled; live mocks parse."""
    # 1. Missing keys -> no crash, all unavailable
    unconfigured = EvidenceVerificationService()
    unconf_res = unconfigured.verify(text="Geneva authorities confirmed bridges remain open.")
    assert unconf_res.status == "unavailable"
    assert unconf_res.fact_check.status == "unavailable"
    assert unconf_res.claimbuster.status == "unavailable"
    assert unconf_res.news_coverage.status == "unavailable"

    # 2. All three sources enabled + mocked external API responses
    captured_fact_queries: list[str] = []

    def _api_handler(request: httpx.Request) -> httpx.Response:
        if "idir.uta.edu" in request.url.host:
            assert request.headers.get("x-api-key") == "cb-secret"
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"text": "Generic background sentence here.", "index": 0, "score": 0.21},
                        {
                            "text": "The Geneva bridge collapsed overnight after heavy rain.",
                            "index": 1,
                            "score": 0.87,
                        },
                    ]
                },
            )
        if "factchecktools.googleapis.com" in request.url.host:
            captured_fact_queries.append(request.url.params.get("query", ""))
            return httpx.Response(
                200,
                json={
                    "claims": [
                        {
                            "text": "Central Geneva bridge collapsed overnight.",
                            "claimant": "Social media posts",
                            "claimReview": [
                                {
                                    "publisher": {
                                        "name": "Swiss Fact Check",
                                        "site": "factcheck.example",
                                    },
                                    "url": "https://factcheck.example/geneva-bridge",
                                    "title": "No, the Geneva bridge did not collapse",
                                    "reviewDate": "2026-11-29T10:00:00Z",
                                    "textualRating": "False",
                                }
                            ],
                        }
                    ]
                },
            )
        if "newsapi.org" in request.url.host:
            assert request.headers.get("x-api-key") == "news-secret"
            return httpx.Response(
                200,
                json={
                    "totalResults": 2,
                    "articles": [
                        {
                            "title": "Fact Check: Geneva bridge collapse claim is false",
                            "source": {"name": "Geneva Daily"},
                            "author": "Reporter A",
                            "url": "https://news.example/fact-check-bridge",
                            "publishedAt": "2026-11-29T11:00:00Z",
                            "description": (
                                "Officials confirmed the viral photo is manipulated and false."
                            ),
                        },
                        {
                            "title": "Geneva bridge repairs underway after heavy rain collapse",
                            "source": {"name": "Alpine Wire"},
                            "url": "https://wire.example/geneva-bridge-service",
                            "publishedAt": "2026-11-29T09:00:00Z",
                            "description": (
                                "Heavy rain caused structural collapse along "
                                "the Geneva bridge span."
                            ),
                        },
                        {
                            "title": "Geneva bridge morning commuter service operates normally",
                            "source": {"name": "City Bulletin"},
                            "url": "https://bulletin.example/geneva-open",
                            "publishedAt": "2026-11-29T09:30:00Z",
                            "description": "Commuter rail bridge stays open across Geneva.",
                        },
                    ],
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(_api_handler)
    configured = EvidenceVerificationService(
        google_fact_check_api_key="fc-secret-token",
        claimbuster_api_key="cb-secret",
        newsapi_api_key="news-secret",
        client_factory=lambda: httpx.Client(transport=transport),
    )
    live_res = configured.verify(
        text=(
            "Generic background sentence here. The Geneva bridge collapsed overnight "
            "after heavy rain."
        ),
        title="Geneva bridge rumor spreads online",
    )
    assert live_res.status == "completed"
    assert live_res.claimbuster.status == "available"
    assert live_res.claimbuster.max_score == pytest.approx(0.87)
    assert live_res.claimbuster.top_claims[0].sentence.startswith("The Geneva bridge collapsed")
    assert any("Geneva bridge collapsed" in q for q in captured_fact_queries)
    assert live_res.fact_check.status == "available"
    assert live_res.fact_check.matches[0].textual_rating == "False"
    assert live_res.fact_check.matches[0].publisher_name == "Swiss Fact Check"
    assert live_res.news_coverage.status == "available"
    assert live_res.news_coverage.articles[0].stance_hint == "contradicting"
    assert live_res.news_coverage.articles[1].stance_hint == "corroborating"
    assert live_res.news_coverage.articles[2].stance_hint == "contradicting"
    assert live_res.overall_verdict == "unverified"
    assert live_res.evidence_passages
    assert live_res.evidence_passages[0].id == "E1"
    assert live_res.grounded_summary is not None
    assert live_res.claims and live_res.claims[0].status == "unverified"
    assert live_res.claims[0].supporting_count > 0
    assert live_res.claims[0].contradicting_count > 0

    # 3. Error isolation + toggle disabling without leaking secrets
    def _error_handler(request: httpx.Request) -> httpx.Response:
        if "factchecktools.googleapis.com" in request.url.host:
            return httpx.Response(503, text="Upstream error")
        return _api_handler(request)

    err_transport = httpx.MockTransport(_error_handler)
    partial_svc = EvidenceVerificationService(
        enable_claimbuster=False,
        claimbuster_api_key="cb-secret",
        google_fact_check_api_key="super-secret-fc-key",
        newsapi_api_key="news-secret",
        client_factory=lambda: httpx.Client(transport=err_transport),
    )
    partial_res = partial_svc.verify(
        text="The Geneva bridge collapsed overnight according to social media posts.",
        title="Geneva bridge rumor",
    )
    assert partial_res.status == "partial"
    assert partial_res.claimbuster.status == "disabled"
    assert partial_res.fact_check.status == "error"
    assert "super-secret-fc-key" not in (partial_res.fact_check.status_reason or "")
    assert partial_res.news_coverage.status == "available"


def test_analyze_url_endpoint_end_to_end_persistence_errors_and_cache(tmp_path: Path) -> None:
    """POST /api/v1/analyze/url fetches article+image, verifies sources, persists, and caches."""
    dispose_engine()
    db_path = tmp_path / "url_e2e.db"
    storage_dir = tmp_path / "media"
    reg_file = tmp_path / "empty_reg.yaml"
    reg_file.write_text("schema_version: '1.0'\nmodels: {}\n", encoding="utf-8")
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{db_path.as_posix()}",
        media_storage_dir=str(storage_dir),
        model_registry_path=str(reg_file),
    )
    Base.metadata.create_all(get_engine(settings))

    jpeg_bytes = _make_jpeg_bytes()

    def _page_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/slow":
            raise httpx.ReadTimeout("page read timed out")
        if request.url.path == "/non-html":
            return httpx.Response(
                200,
                text=json.dumps({"ok": True}),
                headers={"content-type": "application/json"},
            )
        if request.url.path == "/too-big":
            return httpx.Response(
                200,
                content=b"<html><body>" + (b"z" * 10_000) + b"</body></html>",
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/hero.jpg":
            return httpx.Response(200, content=jpeg_bytes, headers={"content-type": "image/jpeg"})
        return httpx.Response(
            200,
            text=(
                "<html><head><title>Geneva transit update</title>"
                '<meta property="og:image" content="https://article.example/hero.jpg"></head>'
                "<body><article><p>Public officials in Geneva released verified commuter rail "
                "inspection records confirming normal daytime operations across every downtown "
                "bridge following unfounded social media speculation overnight.</p>"
                "</article></body></html>"
            ),
            headers={"content-type": "text/html; charset=utf-8"},
        )

    def _verify_handler(request: httpx.Request) -> httpx.Response:
        if "idir.uta.edu" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "text": "Public officials in Geneva released verified records.",
                            "score": 0.78,
                        }
                    ]
                },
            )
        if "factchecktools.googleapis.com" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "claims": [
                        {
                            "text": "Geneva downtown bridge closed permanently",
                            "claimReview": [
                                {
                                    "publisher": {"name": "FactCheck Hub"},
                                    "url": "https://factcheck.example/story",
                                    "textualRating": "False",
                                }
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "totalResults": 1,
                "articles": [
                    {
                        "title": "Geneva commuter bridges open normally",
                        "source": {"name": "Swiss Tribune"},
                        "url": "https://tribune.example/geneva",
                        "publishedAt": "2026-11-30T08:00:00Z",
                    }
                ],
            },
        )

    from ai.fusion.inference.service import FusionService

    app = create_app(settings)
    app.dependency_overrides[get_nlp_service] = lambda: _StubNLP()
    app.dependency_overrides[get_vision_service] = lambda: _StubVision()
    app.dependency_overrides[get_ocr_service] = lambda: _StubOCR()
    app.dependency_overrides[get_geolocation_service] = lambda: _StubGeo()
    app.dependency_overrides[get_fusion_service] = lambda: FusionService()
    app.dependency_overrides[get_url_fetcher_service] = lambda: UrlFetcherService(
        max_page_bytes=4096,
        resolver=_public_resolver,
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(_page_handler)),
    )
    app.dependency_overrides[get_verification_service] = lambda: EvidenceVerificationService(
        google_fact_check_api_key="k1",
        claimbuster_api_key="k2",
        newsapi_api_key="k3",
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(_verify_handler)),
    )

    try:
        with TestClient(app) as client:
            # 1. Error matrix: non-HTML -> 415, huge -> 413, localhost -> 422
            bad_mime = client.post(
                "/api/v1/analyze/url",
                json={"url": "https://article.example/non-html"},
            )
            assert bad_mime.status_code == 415
            assert bad_mime.json()["error"]["code"] == ErrorCode.UNSUPPORTED_MEDIA_TYPE.value

            too_big = client.post(
                "/api/v1/analyze/url",
                json={"url": "https://article.example/too-big"},
            )
            assert too_big.status_code == 413
            assert too_big.json()["error"]["code"] == ErrorCode.PAYLOAD_TOO_LARGE.value

            ssrf = client.post("/api/v1/analyze/url", json={"url": "http://127.0.0.1/secret"})
            assert ssrf.status_code == 422
            assert ssrf.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR.value

            # 2. Valid article URL analysis -> completed + persisted + ELA + verification evidence
            ok_resp = client.post(
                "/api/v1/analyze/url",
                json={"url": "https://article.example/news/geneva"},
            )
            assert ok_resp.status_code == 200, ok_resp.text
            body = ok_resp.json()
            aid = UUID(body["analysis_id"])
            assert body["input_type"] == "url"
            assert body["status"] == "completed"
            assert body["final_result"]["overall_risk_score"] is not None
            assert body["results"]["nlp"]["status"] == "success"
            assert body["results"]["vision"]["status"] == "success"
            locs = body["results"]["geolocation"]["locations"]
            assert locs[0]["resolved_name"] == "Geneva, Switzerland"
            assert body["results"]["url_extraction"]["page_title"] == "Geneva transit update"
            assert body["results"]["url_extraction"]["images_analyzed"] == 1
            ver = body["results"]["verification"]
            assert ver["status"] == "completed"
            assert ver["fact_check"]["matches"][0]["textual_rating"] == "False"
            assert ver["claimbuster"]["max_score"] == pytest.approx(0.78)
            assert ver["news_coverage"]["articles"][0]["source_name"] == "Swiss Tribune"

            ela_url = body["results"]["vision"]["ela"]["artifact_url"]
            assert ela_url == f"/media/ela/{aid}.png"
            assert client.get(ela_url).status_code == 200

            # 3. History filtering and DB rows verified
            hist = client.get("/api/v1/analyses?input_type=url")
            assert hist.status_code == 200
            assert any(item["analysis_id"] == str(aid) for item in hist.json()["items"])

            with Session(get_engine(settings)) as session:
                row = session.get(Analysis, aid)
                file_row = session.query(UploadedFileMetadata).filter_by(analysis_id=aid).one()
                mods = session.scalars(
                    select(ModuleResult).where(ModuleResult.analysis_id == aid)
                ).all()
                assert row is not None and row.input_type == InputType.URL
                assert file_row.ela_storage_key == f"ela/{aid}.png"
                assert len(mods) == 4

            # 4. Cache hit on repeat URL
            cached_resp = client.post(
                "/api/v1/analyze/url",
                json={"url": "https://article.example/news/geneva"},
            )
            assert cached_resp.status_code == 200
            assert cached_resp.json()["cached"] is True
            assert cached_resp.json()["analysis_id"] == str(aid)
            # Claim checks use the same persisted history and result detail as text analysis.
            verified = client.post(
                "/api/v1/verify",
                json={"claim": "Geneva downtown bridge closed permanently"},
            )
            assert verified.status_code == 200, verified.text
            proof = verified.json()
            assert proof["verification"]["overall_verdict"] == "refuted"
            assert proof["verification"]["verdict"] == "FAKE"
            assert proof["verification"]["evidence_confidence"] > 0.75
            verify_id = proof["analysis"]["analysis_id"]
            history = client.get("/api/v1/analyses?input_type=text").json()
            assert history["total"] == 1
            assert history["items"][0]["analysis_id"] == verify_id
            assert client.get(f"/api/v1/analyses/{verify_id}").json() == proof["analysis"]

            timed_out = client.post(
                "/api/v1/analyze/url", json={"url": "https://article.example/slow"}
            )
            assert timed_out.status_code == 200, timed_out.text
            assert timed_out.json()["status"] == "partial"
            assert timed_out.json()["error"]["code"] == ErrorCode.INFERENCE_TIMEOUT.value
    finally:
        dispose_engine()


def test_rag_keyless_wikipedia_gdelt_rss_fallback_bm25_and_ttl_cache() -> None:
    """Keyless Wikipedia + GDELT work out of the box, fallback to RSS on 429, and cache hits."""
    from app.services.verification_service import build_verification_key_findings

    calls: list[str] = []
    mode = {"rss_status": 200, "rss_malicious": False}

    def _rag_handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if "en.wikipedia.org" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": [
                            {
                                "index": 1,
                                "title": "Pont du Mont-Blanc",
                                "canonicalurl": "https://en.wikipedia.org/wiki/Pont_du_Mont-Blanc",
                                "extract": (
                                    "The Pont du Mont-Blanc spans Lake Geneva at the outlet "
                                    "of the Rhone river in central Geneva. "
                                    "It serves daily municipal bus, bicycle, and "
                                    "pedestrian transit."
                                ),
                            }
                        ]
                    }
                },
            )
        if "api.gdeltproject.org" in request.url.host:
            return httpx.Response(
                200,
                json={
                    "articles": [
                        {
                            "url": "https://swissinfo.ch/geneva-transit-update",
                            "title": "Geneva bridge morning commuter service operates normally",
                            "seendate": "20261130T091500Z",
                            "domain": "swissinfo.ch",
                            "language": "English",
                        }
                    ]
                },
            )
        if "news.google.com" in request.url.host:
            if mode["rss_status"] != 200:
                return httpx.Response(mode["rss_status"], text="Rate limit")
            if mode["rss_malicious"]:
                return httpx.Response(
                    200,
                    text=(
                        '<?xml version="1.0"?>'
                        '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
                        "<rss><channel></channel></rss>"
                    ),
                )
            return httpx.Response(
                200,
                text=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    "<rss><channel>"
                    "<item>"
                    "<title>Geneva bridge morning commuter service operates normally</title>"
                    "<link>https://reuters.example/geneva-storm</link>"
                    '<source url="https://reuters.example">Reuters Example</source>'
                    "<pubDate>Mon, 30 Nov 2026 10:30:00 GMT</pubDate>"
                    "<description>&lt;p&gt;Inspectors confirmed Geneva bridge commuter service "
                    "operates normally.&lt;/p&gt;</description>"
                    "</item>"
                    "</channel></rss>"
                ),
            )
        return httpx.Response(404)

    svc = EvidenceVerificationService(
        enable_wikipedia_rag=True,
        enable_open_news_rag=True,
        cache_ttl_seconds=300,
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(_rag_handler)),
    )

    first = svc.verify(
        text=(
            "Welcome to our newsletter. The Mont-Blanc bridge in Geneva collapsed overnight "
            "after heavy rain on November 30."
        ),
        entities=[
            NamedEntity(
                text="Geneva",
                label="GPE",
                start_char=52,
                end_char=58,
                source="user_text",
                is_geographic=True,
                location_entity_type=LocationEntityType.GPE,
            )
        ],
    )
    assert first.status == "completed"
    assert first.cache_hit is False
    assert first.knowledge_base is not None
    assert first.knowledge_base.status == "available"
    assert first.knowledge_base.articles[0].title == "Pont du Mont-Blanc"
    assert first.news_coverage.status == "available"
    assert first.news_coverage.provider == "google_news_rss"
    assert first.news_coverage.articles[0].source_name == "Reuters Example"
    # A generic operations headline and a bridge description cannot refute
    # a dated report of a collapse by themselves.
    assert first.overall_verdict == "unverified"
    assert first.evidence_passages and first.evidence_passages[0].id == "E1"
    assert first.grounded_summary is not None and "[E1]" in first.grounded_summary
    assert any("Live RAG verification" in line for line in build_verification_key_findings(first))

    # Second identical call must serve from TTL cache without extra HTTP calls.
    calls_before_cache = len(calls)
    second = svc.verify(
        text=(
            "Welcome to our newsletter. The Mont-Blanc bridge in Geneva collapsed overnight "
            "after heavy rain on November 30."
        ),
        entities=[
            NamedEntity(
                text="Geneva",
                label="GPE",
                start_char=52,
                end_char=58,
                source="user_text",
                is_geographic=True,
                location_entity_type=LocationEntityType.GPE,
            )
        ],
    )
    assert second.cache_hit is True
    assert len(calls) == calls_before_cache

    # Rate-limited RSS triggers GDELT Doc 2.0 fallback cleanly.
    mode["rss_status"] = 429
    gdelt_res = svc.verify(
        text="Heavy rain triggered temporary lane closures near Lake Geneva today."
    )
    assert gdelt_res.status == "completed"
    assert gdelt_res.news_coverage.provider == "gdelt"
    assert gdelt_res.news_coverage.articles[0].published_at == "2026-11-30T09:15:00Z"

    # Malicious XML DTD / ENTITY declarations in RSS feed are rejected safely.
    mode["rss_status"] = 200
    mode["rss_malicious"] = True
    dtd_res = svc.verify(
        text="Geneva municipal crews inspected Lake Geneva bridge guardrails this week."
    )
    assert dtd_res.news_coverage.status == "error"
    assert "DTD/ENTITY" in (dtd_res.news_coverage.status_reason or "")
    assert dtd_res.status == "partial"


def test_rag_claim_extraction_bm25_and_mmr_dedup() -> None:
    """Claim prioritization favors factual assertions and MMR suppresses duplicate snippets."""
    from app.services.rag_retrieval import (
        RawCandidatePassage,
        classify_stance,
        extract_prioritized_claims,
        rerank_evidence_passages,
    )

    claims = extract_prioritized_claims(
        "Subscribe to our newsletter for daily updates! What do you think? "
        "The World Health Organization approved the new malaria vaccine in 2024.",
        limit=2,
    )
    assert claims[0][0].startswith("The World Health Organization approved")
    assert claims[0][1] > claims[1][1]

    # Negation guard: "not false" should not flip to "contradicting".
    assert (
        classify_stance(
            "Geneva ministry report announced vaccine rollout in 2024",
            "Fact-check review confirms Geneva ministry report is not false.",
        )
        == "corroborating"
    )
    # Unrelated match sharing only generic words ('leaked'/'scientists') must not corroborate.
    assert (
        classify_stance(
            "SHOCKING LEAKED CURE: Scientists confirm lemon peels cure cancer in 48 hours.",
            "3I/ATLAS new photo allegedly leaked from NASA makes scientists rethink comet.",
        )
        == "related"
    )
    # Multi-year baseline ('1991 to 2020') must not block corroboration of a 2025 WMO report.
    assert (
        classify_stance(
            "World Meteorological Organization confirmed global surface temperatures "
            "exceeded the 1991 to 2020 baseline.",
            "WMO 2025 climate report confirms record-high global surface temperatures.",
        )
        == "corroborating"
    )

    passages = rerank_evidence_passages(
        claims,
        [
            RawCandidatePassage(
                source_type="news",
                provider="Wire A",
                title="WHO approves malaria vaccine rollout across 14 countries in 2024",
                snippet="The World Health Organization approved a broad vaccine rollout in 2024.",
                url="https://wire-a.example/1",
                publisher="Wire A",
                published_at="2026-01-01T00:00:00Z",
            ),
            RawCandidatePassage(
                source_type="news",
                provider="Wire B",
                title="WHO approves malaria vaccine rollout across 14 countries in 2024",
                snippet="The World Health Organization approved a broad vaccine rollout in 2024.",
                url="https://wire-b.example/2",
                publisher="Wire B",
                published_at="2026-01-01T01:00:00Z",
            ),
            RawCandidatePassage(
                source_type="wikipedia",
                provider="Wikipedia",
                title="Malaria vaccine history",
                snippet="RTS,S and R21 vaccines reduce severe malaria cases in children.",
                url="https://en.wikipedia.org/wiki/Malaria_vaccine",
                publisher="Wikipedia",
                published_at=None,
            ),
        ],
    )
    # Near-duplicate wire headlines are deduplicated by MMR while preserving diverse sources.
    assert len(passages) == 2
    assert passages[0].id == "E1"
    assert passages[0].relevance_score >= passages[1].relevance_score


def test_rag_nli_stance_refinement_fallback_and_registry_wiring(tmp_path: Path) -> None:
    """NLI cross-encoder refines stance on non-explicit passages and falls back cleanly."""
    from dataclasses import dataclass

    from app.dependencies.services import get_nli_stance_classifier
    from app.services.rag_retrieval import RawCandidatePassage, rerank_evidence_passages

    from ai.base.fetch import ModelChecksumError
    from ai.base.registry import RegistryEntry, register_model
    from ai.nlp.inference.nli_stance import TransformersNLIStanceClassifier

    @dataclass(frozen=True)
    class _FakeNLIScore:
        stance: str

    class _StubNLI:
        def __init__(self, *, available: bool = True, fail: Exception | None = None) -> None:
            self.available = available
            self.fail = fail
            self.calls: list[list[tuple[str, str]]] = []

        def is_available(self) -> bool:
            return self.available

        def predict_stance_batch(self, pairs: list[tuple[str, str]]) -> list[_FakeNLIScore]:
            self.calls.append(list(pairs))
            if self.fail is not None:
                raise self.fail
            return [_FakeNLIScore(stance="contradicting") for _ in pairs]

    claims = [("The Mont-Blanc bridge in Geneva collapsed overnight.", 0.9)]
    candidates = [
        RawCandidatePassage(
            source_type="fact_check",
            provider="Google Fact Check",
            title="Fact check on Geneva bridge collapse",
            snippet="Rated False.",
            url="https://fc.example/1",
            publisher="Check",
            published_at=None,
            explicit_stance="contradicting",
        ),
        RawCandidatePassage(
            source_type="news",
            provider="Swiss Info",
            title="Mont-Blanc cable car maintenance update in Geneva",
            snippet="Mont-Blanc summer cable car inspection scheduled in Geneva.",
            url="https://news.example/2",
            publisher="Swiss Info",
            published_at=None,
        ),
    ]

    # 1. NLI refines semantic contradiction on non-explicit passages while skipping explicit ones.
    nli_stub = _StubNLI(available=True)
    refined = rerank_evidence_passages(claims, candidates, nli_classifier=nli_stub)
    assert len(nli_stub.calls) == 1
    assert len(nli_stub.calls[0]) == 1  # Only the news passage, not fact_check with explicit_stance
    news_passage = next(p for p in refined if p.source_type == "news")
    assert news_passage.stance == "contradicting"

    # 2. Unavailable NLI or non-checksum runtime error falls back cleanly to heuristic stance.
    unavailable_stub = _StubNLI(available=False)
    fallback_unavail = rerank_evidence_passages(claims, candidates, nli_classifier=unavailable_stub)
    assert unavailable_stub.calls == []
    assert next(p for p in fallback_unavail if p.source_type == "news").stance == "related"

    runtime_err_stub = _StubNLI(available=True, fail=RuntimeError("transient failure"))
    fallback_err = rerank_evidence_passages(claims, candidates, nli_classifier=runtime_err_stub)
    assert next(p for p in fallback_err if p.source_type == "news").stance == "related"

    # 3. ModelChecksumError must propagate rather than silently bypassing integrity checks.
    tampered_stub = _StubNLI(available=True, fail=ModelChecksumError("SHA-256 mismatch"))
    with pytest.raises(ModelChecksumError, match="SHA-256 mismatch"):
        rerank_evidence_passages(claims, candidates, nli_classifier=tampered_stub)

    # 4. Dependency provider resolves verification_nli from registry.yaml when registered.
    reg_path = tmp_path / "model_artifacts" / "registry.yaml"
    assert (
        get_nli_stance_classifier(Settings(_env_file=None, model_registry_path=str(reg_path)))
        is None
    )

    register_model(
        reg_path,
        "verification_nli",
        RegistryEntry(
            model_id="nli-deberta-v3-xsmall",
            version="1.0.0",
            task="nli_stance",
            runtime="pytorch",
            path="nlp/nli-stance-verifier",
            weights_sha256="a" * 64,
            base_model="cross-encoder/nli-deberta-v3-xsmall",
        ),
    )
    resolved = get_nli_stance_classifier(
        Settings(_env_file=None, model_registry_path=str(reg_path))
    )
    assert isinstance(resolved, TransformersNLIStanceClassifier)
    assert (
        get_nli_stance_classifier(
            Settings(
                _env_file=None,
                model_registry_path=str(reg_path),
                enable_nli_stance_verification=False,
            )
        )
        is None
    )


def test_prior_award_edition_cannot_supply_a_contradicting_stance() -> None:
    from datetime import UTC, datetime

    from app.services.rag_retrieval import RawCandidatePassage, rerank_evidence_passages

    year = datetime.now(UTC).year
    claim = f"The {year} festival awards were announced in December with River leading."
    current = RawCandidatePassage(
        source_type="news",
        provider="News",
        title=f"{year} festival awards announced in December with River leading",
        snippet="River led the festival awards this year.",
        url="https://current.example/awards",
        publisher="Current coverage",
        published_at=f"{year}-12-03",
    )
    previous = RawCandidatePassage(
        source_type="news",
        provider="News",
        title=f"River did not lead the festival awards announced in December {year - 5}",
        snippet=claim,
        url="https://archive.example/awards",
        publisher="Archive",
        published_at=f"{year - 5}-12-03",
        explicit_stance="contradicting",
    )
    ranked = rerank_evidence_passages([(claim, 0.9)], [previous, current])
    assert ranked[0].url == current.url
    assert all(p.stance == "related" for p in ranked if p.url == previous.url)
