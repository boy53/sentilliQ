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
                            "title": "Geneva bridge morning commuter service operates normally",
                            "source": {"name": "Alpine Wire"},
                            "url": "https://wire.example/geneva-bridge-service",
                            "publishedAt": "2026-11-29T09:00:00Z",
                            "description": "Geneva transit bridge inspection completed smoothly.",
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
    finally:
        dispose_engine()
