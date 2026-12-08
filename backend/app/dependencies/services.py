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
from app.services.rag_retrieval import NLIStancePredictorProtocol
from shared.interfaces import (
    FusionServiceProtocol,
    GeolocationServiceProtocol,
    NLPServiceProtocol,
    OCRServiceProtocol,
    VideoFrameSamplerProtocol,
    VisionServiceProtocol,
)

_service_lock = Lock()
_cached_nlp: tuple[str, NLPServiceProtocol] | None = None
_cached_vision: tuple[str, VisionServiceProtocol] | None = None
_cached_ocr: tuple[str, OCRServiceProtocol] | None = None
_cached_geo: tuple[tuple[str, str, float, bool], GeolocationServiceProtocol] | None = None
_cached_fusion: FusionServiceProtocol | None = None
_cached_sampler: VideoFrameSamplerProtocol | None = None
_cached_nli_stance: tuple[tuple[str, int | None], NLIStancePredictorProtocol | None] | None = None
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
    key = str(reg_path)
    with _service_lock:
        if _cached_nlp is not None and _cached_nlp[0] == key:
            return _cached_nlp[1]
        from ai.nlp.config import NLPConfig
        from ai.nlp.inference.service import NLPService

        instance = NLPService(NLPConfig(registry_path=reg_path))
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
    key = (str(reg_path), settings.geocoder_user_agent, delay, settings.geocoder_allow_live)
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


def get_nli_stance_classifier(settings: SettingsDep) -> NLIStancePredictorProtocol | None:
    """Lazily initialize the optional local NLI cross-encoder when registered."""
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
        from ai.nlp.inference.nli_stance import TransformersNLIStanceClassifier

        registry = ModelRegistry.load(reg_path)
        entry = registry.get("verification_nli")
        instance = None
        if entry is not None:
            instance = TransformersNLIStanceClassifier(
                model_dir=registry.resolve_path(entry),
                expected_sha256=entry.weights_sha256,
                max_length=256,
            )
        _cached_nli_stance = (key, instance)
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
        bool(settings.enable_nli_stance_verification),
        str(reg_path),
        id(nli_classifier),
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
            cache_ttl_seconds=settings.verification_cache_ttl_seconds,
            cache_max_entries=settings.verification_cache_max_entries,
            nli_classifier=nli_classifier,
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
        stance = get_nli_stance_classifier(settings)
        if stance is not None and stance.is_available():
            stance.predict_stance_batch(
                [("The meeting is on Monday.", "The meeting is on Monday.")]
            )
            steps.append(("verification_nli", "warmed"))
    except Exception as exc:
        log.warning(
            "Evidence model warmup skipped/failed.", extra={"error_type": type(exc).__name__}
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
