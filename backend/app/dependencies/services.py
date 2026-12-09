"""Repository, lazy AI singleton, and orchestrator dependency providers."""

from threading import Lock
from typing import Annotated

from fastapi import Depends

from app.core.config import Settings
from app.core.logging import get_logger
from app.dependencies.settings import SettingsDep
from app.repositories import HealthRepository, HealthRepositoryProtocol
from app.services import (
    AnalysisOrchestrator,
    EvidenceVerificationService,
    HealthService,
    UrlFetcherService,
)
from app.services.news_scraper import PublisherNewsScraper
from shared.interfaces import (
    FusionServiceProtocol,
    GeolocationServiceProtocol,
    NLPServiceProtocol,
    OCRServiceProtocol,
    VideoFrameSamplerProtocol,
    VisionServiceProtocol,
)

_service_lock = Lock()
_cached_nlp: tuple[tuple[str, bool], NLPServiceProtocol] | None = None
_cached_vision: tuple[str, VisionServiceProtocol] | None = None
_cached_ocr: tuple[str, OCRServiceProtocol] | None = None
_cached_geo: tuple[tuple[str, str, str, float, bool], GeolocationServiceProtocol] | None = None
_cached_fusion: FusionServiceProtocol | None = None
_cached_sampler: VideoFrameSamplerProtocol | None = None
_cached_nli_stance: tuple[tuple[str, int | None], object] | None = None
_cached_reranker: tuple[tuple[str, int | None], object | None] | None = None
_cached_sentence_embedder: tuple[tuple[str, int | None, str], object | None] | None = None
_cached_verification: tuple[tuple[object, ...], EvidenceVerificationService] | None = None


def get_health_repository(settings: SettingsDep) -> HealthRepositoryProtocol:
    """Construct a HealthRepository bound to runtime settings."""
    return HealthRepository(settings=settings)


HealthRepositoryDep = Annotated[HealthRepositoryProtocol, Depends(get_health_repository)]


def get_health_service(
    settings: SettingsDep,
    health_repository: HealthRepositoryDep,
) -> HealthService:
    """Construct a HealthService instance for health/readiness routes."""
    return HealthService(settings=settings, health_repository=health_repository)


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]


def get_nlp_service(settings: SettingsDep) -> NLPServiceProtocol:
    """Lazily initialize and cache the real NLPService without boot-time ML imports."""
    global _cached_nlp
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    commercial = settings.app_env in {"production", "staging"}
    key = (str(reg_path), commercial)
    with _service_lock:
        if _cached_nlp is not None and _cached_nlp[0] == key:
            return _cached_nlp[1]
        from ai.nlp.config import NLPConfig
        from ai.nlp.inference.service import NLPService

        instance = NLPService(
            NLPConfig(registry_path=reg_path, require_commercial_classifiers=commercial)
        )
        _cached_nlp = (key, instance)
        return instance


def get_vision_service(settings: SettingsDep) -> VisionServiceProtocol:
    """Lazily initialize and cache the real VisionService without boot-time ML imports."""
    global _cached_vision
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    key = str(reg_path)
    with _service_lock:
        if _cached_vision is not None and _cached_vision[0] == key:
            return _cached_vision[1]
        from ai.vision.config import VisionConfig
        from ai.vision.inference.service import VisionService

        instance = VisionService(VisionConfig(registry_path=reg_path))
        _cached_vision = (key, instance)
        return instance


def get_ocr_service(settings: SettingsDep) -> OCRServiceProtocol:
    """Lazily initialize and cache the real OCRService without boot-time ML imports."""
    global _cached_ocr
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    key = str(reg_path)
    with _service_lock:
        if _cached_ocr is not None and _cached_ocr[0] == key:
            return _cached_ocr[1]
        from ai.ocr.config import OCRConfig
        from ai.ocr.inference.service import OCRService

        instance = OCRService(OCRConfig(registry_path=reg_path))
        _cached_ocr = (key, instance)
        return instance


def get_geolocation_service(settings: SettingsDep) -> GeolocationServiceProtocol:
    """Lazily initialize GeolocationService using env-configured Nominatim policy."""
    global _cached_geo
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    delay = max(1.0, float(settings.geocoder_rate_limit_seconds))
    cache_path = (
        settings.resolve_repo_path(settings.geocoder_cache_path)
        if settings.geocoder_cache_path
        else settings.resolve_repo_path(settings.media_storage_dir) / "geocoding-cache.sqlite3"
    )
    key = (
        str(reg_path),
        str(cache_path),
        settings.geocoder_user_agent,
        delay,
        settings.geocoder_allow_live,
    )
    with _service_lock:
        if _cached_geo is not None and _cached_geo[0] == key:
            return _cached_geo[1]
        from ai.geolocation.config import GeolocationConfig
        from ai.geolocation.inference.service import GeolocationService

        instance = GeolocationService(
            GeolocationConfig(
                registry_path=reg_path,
                user_agent=settings.geocoder_user_agent,
                min_delay_seconds=delay,
                allow_live_nominatim=settings.geocoder_allow_live,
                sqlite_cache_path=cache_path,
            )
        )
        _cached_geo = (key, instance)
        return instance


def get_fusion_service() -> FusionServiceProtocol:
    """Lazily construct the stateless configurable FusionService."""
    global _cached_fusion
    with _service_lock:
        if _cached_fusion is None:
            from ai.fusion.inference.service import FusionService

            _cached_fusion = FusionService()
        return _cached_fusion


def get_video_frame_sampler() -> VideoFrameSamplerProtocol:
    """Lazily construct OpenCVVideoFrameSampler without importing cv2 at startup."""
    global _cached_sampler
    with _service_lock:
        if _cached_sampler is None:
            from ai.vision.video.sampler_service import OpenCVVideoFrameSampler

            _cached_sampler = OpenCVVideoFrameSampler()
        return _cached_sampler


def get_url_fetcher_service(settings: SettingsDep) -> UrlFetcherService:
    """Build UrlFetcherService configured from runtime Settings."""
    return UrlFetcherService(
        timeout_seconds=settings.url_fetch_timeout_seconds,
        max_page_bytes=settings.max_url_page_bytes,
        max_image_bytes=settings.max_image_upload_bytes,
        max_images_to_inspect=settings.max_url_images_to_inspect,
        allow_private_targets=settings.allow_private_url_targets,
    )


def get_nli_stance_classifier(settings: SettingsDep) -> object | None:
    """Lazily initialize the optional local NLI cross-encoder (cascaded when fast+base exist)."""
    global _cached_nli_stance
    if not settings.enable_nli_stance_verification:
        return None
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    mtime_ns = reg_path.stat().st_mtime_ns if reg_path.exists() else None
    key = (str(reg_path), mtime_ns)
    with _service_lock:
        if _cached_nli_stance is not None and _cached_nli_stance[0] == key:
            return _cached_nli_stance[1]
        from ai.base.registry import ModelRegistry
        from ai.nlp.inference.nli_stance import (
            CascadedNLIStanceClassifier,
            TransformersNLIStanceClassifier,
        )

        registry = ModelRegistry.load(reg_path)
        entry = registry.get("verification_nli")
        fast_entry = registry.get("verification_nli_fast")
        instance: object | None = None
        if entry is not None and fast_entry is not None:
            strong = TransformersNLIStanceClassifier(
                model_dir=registry.resolve_path(entry),
                expected_sha256=entry.weights_sha256,
                max_length=192,
                batch_size=8,
            )
            fast = TransformersNLIStanceClassifier(
                model_dir=registry.resolve_path(fast_entry),
                expected_sha256=fast_entry.weights_sha256,
                max_length=256,
                batch_size=8,
            )
            if fast.is_available() and strong.is_available():
                instance = CascadedNLIStanceClassifier(
                    fast_classifier=fast,
                    strong_classifier=strong,
                    neutral_skip_threshold=0.90,
                )
            elif strong.is_available():
                instance = strong
            else:
                instance = fast
        elif entry is not None:
            instance = TransformersNLIStanceClassifier(
                model_dir=registry.resolve_path(entry),
                expected_sha256=entry.weights_sha256,
            )
        _cached_nli_stance = (key, instance)
        return instance


def get_cross_encoder_reranker(settings: SettingsDep) -> object | None:
    """Lazily initialize the optional local MS-MARCO cross-encoder passage reranker."""
    global _cached_reranker
    if not settings.enable_cross_encoder_reranking:
        return None
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    mtime_ns = reg_path.stat().st_mtime_ns if reg_path.exists() else None
    key = (str(reg_path), mtime_ns)
    with _service_lock:
        if _cached_reranker is not None and _cached_reranker[0] == key:
            return _cached_reranker[1]
        from ai.base.registry import ModelRegistry
        from ai.nlp.inference.cross_encoder import TransformersCrossEncoderReranker

        registry = ModelRegistry.load(reg_path)
        entry = registry.get("verification_reranker")
        instance: object | None = None
        if entry is not None:
            candidate = TransformersCrossEncoderReranker(
                model_dir=registry.resolve_path(entry),
                expected_sha256=entry.weights_sha256,
            )
            if candidate.is_available():
                instance = candidate
        _cached_reranker = (key, instance)
        return instance


def get_sentence_embedder(settings: SettingsDep) -> object | None:
    """Lazily initialize and cache the local BERT sentence embedder when weights exist."""
    global _cached_sentence_embedder
    if not settings.enable_bert_sentence_embeddings:
        return None
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    mtime_ns = reg_path.stat().st_mtime_ns if reg_path.exists() else None
    model_id = (
        settings.sentence_embedding_model_id or ""
    ).strip() or "sentence-transformers/all-MiniLM-L6-v2"
    key = (str(reg_path), mtime_ns, model_id)
    with _service_lock:
        if _cached_sentence_embedder is not None and _cached_sentence_embedder[0] == key:
            return _cached_sentence_embedder[1]
        from ai.base.registry import ModelRegistry
        from ai.nlp.inference.sentence_embedding import TransformersSentenceEmbedder

        registry = ModelRegistry.load(reg_path)
        entry = registry.get("verification_embedder")
        if entry is not None:
            candidate = TransformersSentenceEmbedder(
                model_dir=registry.resolve_path(entry),
                model_id=entry.base_model or model_id,
                expected_sha256=entry.weights_sha256,
            )
        else:
            candidate = TransformersSentenceEmbedder(model_id=model_id)

        instance: object | None = candidate if candidate.is_available() else None
        _cached_sentence_embedder = (key, instance)
        return instance


def get_verification_service(settings: SettingsDep) -> EvidenceVerificationService:
    """Lazily initialize and share a cached EvidenceVerificationService instance."""
    global _cached_verification
    fc_key = (
        settings.google_fact_check_api_key.get_secret_value()
        if settings.google_fact_check_api_key is not None
        else None
    )
    cb_key = (
        settings.claimbuster_api_key.get_secret_value()
        if settings.claimbuster_api_key is not None
        else None
    )
    news_key = (
        settings.newsapi_api_key.get_secret_value()
        if settings.newsapi_api_key is not None
        else None
    )
    wiki_enabled = bool(settings.verification_allow_live and settings.enable_wikipedia_rag)
    open_news_enabled = bool(settings.verification_allow_live and settings.enable_open_news_rag)
    nli_classifier = get_nli_stance_classifier(settings)
    cross_encoder_reranker = get_cross_encoder_reranker(settings)
    sentence_embedder = get_sentence_embedder(settings)
    reg_path = settings.resolve_repo_path(settings.model_registry_path)
    cache_key: tuple[object, ...] = (
        float(settings.verification_timeout_seconds),
        bool(settings.enable_google_fact_check),
        fc_key,
        bool(settings.enable_claimbuster),
        cb_key,
        bool(settings.enable_newsapi),
        news_key,
        wiki_enabled,
        open_news_enabled,
        settings.decisive_verification_allowed,
        bool(settings.enable_nli_stance_verification),
        bool(settings.enable_cross_encoder_reranking),
        bool(settings.enable_bert_sentence_embeddings),
        str(reg_path),
        id(nli_classifier),
        id(cross_encoder_reranker),
        id(sentence_embedder),
        int(settings.verification_cache_ttl_seconds),
        int(settings.verification_cache_max_entries),
    )
    with _service_lock:
        if _cached_verification is not None and _cached_verification[0] == cache_key:
            return _cached_verification[1]
        instance = EvidenceVerificationService(
            timeout_seconds=settings.verification_timeout_seconds,
            enable_google_fact_check=settings.enable_google_fact_check,
            google_fact_check_api_key=fc_key,
            enable_claimbuster=settings.enable_claimbuster,
            claimbuster_api_key=cb_key,
            enable_newsapi=settings.enable_newsapi,
            newsapi_api_key=news_key,
            enable_wikipedia_rag=wiki_enabled,
            enable_open_news_rag=open_news_enabled,
            enable_adaptive_news=open_news_enabled,
            enable_decisive_verdicts=settings.decisive_verification_allowed,
            cache_ttl_seconds=settings.verification_cache_ttl_seconds,
            cache_max_entries=settings.verification_cache_max_entries,
            nli_classifier=nli_classifier,  # type: ignore[arg-type]
            sentence_embedder=sentence_embedder,  # type: ignore[arg-type]
            cross_encoder_reranker=cross_encoder_reranker,  # type: ignore[arg-type]
            publisher_scraper=(
                PublisherNewsScraper(
                    timeout_seconds=settings.verification_timeout_seconds,
                    sentence_embedder=sentence_embedder,
                )
                if open_news_enabled
                else None
            ),
        )
        _cached_verification = (cache_key, instance)
        return instance


NLPServiceDep = Annotated[NLPServiceProtocol, Depends(get_nlp_service)]
VisionServiceDep = Annotated[VisionServiceProtocol, Depends(get_vision_service)]
OCRServiceDep = Annotated[OCRServiceProtocol, Depends(get_ocr_service)]
GeolocationServiceDep = Annotated[
    GeolocationServiceProtocol,
    Depends(get_geolocation_service),
]
FusionServiceDep = Annotated[FusionServiceProtocol, Depends(get_fusion_service)]
VideoSamplerDep = Annotated[VideoFrameSamplerProtocol, Depends(get_video_frame_sampler)]
UrlFetcherDep = Annotated[UrlFetcherService, Depends(get_url_fetcher_service)]
VerificationServiceDep = Annotated[
    EvidenceVerificationService,
    Depends(get_verification_service),
]


def get_analysis_orchestrator(
    settings: SettingsDep,
    nlp_service: NLPServiceDep,
    vision_service: VisionServiceDep,
    ocr_service: OCRServiceDep,
    geolocation_service: GeolocationServiceDep,
    fusion_service: FusionServiceDep,
    video_sampler: VideoSamplerDep,
    url_fetcher: UrlFetcherDep,
    verification_service: VerificationServiceDep,
) -> AnalysisOrchestrator:
    """Construct an AnalysisOrchestrator wired to protocol-typed AI domain services."""
    return AnalysisOrchestrator(
        settings=settings,
        nlp_service=nlp_service,
        vision_service=vision_service,
        ocr_service=ocr_service,
        geolocation_service=geolocation_service,
        fusion_service=fusion_service,
        video_sampler=video_sampler,
        url_fetcher=url_fetcher,
        verification_service=verification_service,
    )


AnalysisOrchestratorDep = Annotated[
    AnalysisOrchestrator,
    Depends(get_analysis_orchestrator),
]


def warm_up_services(settings: Settings) -> None:
    """Preload heavy ML libraries and registered model artifacts cleanly in background."""
    log = get_logger(__name__)
    steps: list[tuple[str, object]] = []
    try:
        nlp = get_nlp_service(settings)
        if hasattr(nlp, "describe_models"):
            nlp.describe_models()
        if hasattr(nlp, "analyze"):
            nlp.analyze(
                user_text=(
                    "Warmup check statement confirming regional infrastructure "
                    "operations continue normally in Geneva today."
                ),
                ocr_text=None,
            )
        steps.append(("nlp", "warmed"))
    except Exception as exc:
        log.warning("NLP warmup skipped/failed.", extra={"error_type": type(exc).__name__})

    try:
        nli = get_nli_stance_classifier(settings)
        if nli is not None and hasattr(nli, "is_available") and nli.is_available():
            nli.predict_stance_batch(
                [("Water boils at 100 degrees Celsius.", "Water boils at 100 C.")]
            )
            steps.append(("verification_nli", "warmed"))
    except Exception as exc:
        log.warning(
            "Verification NLI warmup skipped/failed.",
            extra={"error_type": type(exc).__name__},
        )

    try:
        reranker = get_cross_encoder_reranker(settings)
        if reranker is not None and hasattr(reranker, "is_available") and reranker.is_available():
            reranker.score_pairs(
                [("Water boiling point", "Water boils at 100 degrees Celsius.")]
            )
            steps.append(("verification_reranker", "warmed"))
    except Exception as exc:
        log.warning(
            "Verification reranker warmup skipped/failed.",
            extra={"error_type": type(exc).__name__},
        )

    try:
        embedder = get_sentence_embedder(settings)
        if (
            embedder is not None
            and hasattr(embedder, "is_available")
            and embedder.is_available()
            and hasattr(embedder, "embed_texts")
        ):
            embedder.embed_texts(["Warmup sentence for semantic RAG embeddings."])
            steps.append(("verification_embedder", "warmed"))
    except Exception as exc:
        log.warning(
            "Verification BERT embedder warmup skipped/failed.",
            extra={"error_type": type(exc).__name__},
        )

    try:
        vision = get_vision_service(settings)
        if hasattr(vision, "describe_models"):
            vision.describe_models()
        steps.append(("vision", "warmed"))
    except Exception as exc:
        log.warning("Vision warmup skipped/failed.", extra={"error_type": type(exc).__name__})

    try:
        ocr = get_ocr_service(settings)
        if hasattr(ocr, "_resolve_engine") and hasattr(ocr, "config"):
            ocr._resolve_engine(ocr.config.languages)
        elif hasattr(ocr, "describe_engine"):
            ocr.describe_engine()
        steps.append(("ocr", "warmed"))
    except Exception as exc:
        log.warning("OCR warmup skipped/failed.", extra={"error_type": type(exc).__name__})

    try:
        geo = get_geolocation_service(settings)
        if hasattr(geo, "_ensure_initialized"):
            geo._ensure_initialized()
        steps.append(("geolocation", "warmed"))
    except Exception as exc:
        log.warning("Geolocation warmup skipped/failed.", extra={"error_type": type(exc).__name__})

    try:
        get_fusion_service()
        get_video_frame_sampler()
        steps.append(("fusion_video_sampler", "warmed"))
    except Exception as exc:
        log.warning(
            "Fusion/Sampler warmup skipped/failed.",
            extra={"error_type": type(exc).__name__},
        )

    log.info("Background ML service warmup completed", extra={"steps": dict(steps)})
