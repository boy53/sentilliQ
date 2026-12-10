"""Canonical enumerations shared across backend, AI modules, and frontend."""

from enum import StrEnum


class InputType(StrEnum):
    """Supported submission modalities."""

    TEXT = "text"
    IMAGE = "image"
    MEME = "meme"
    SCREENSHOT = "screenshot"
    VIDEO = "video"
    URL = "url"


class AnalysisStatus(StrEnum):
    """Top-level lifecycle status of an analysis job."""

    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class PipelineStage(StrEnum):
    """Granular execution stage surfaced during async polling."""

    QUEUED = "queued"
    VALIDATING = "validating"
    PROCESSING_CV_OCR = "processing_cv_ocr"
    PROCESSING_NLP_GEO = "processing_nlp_geo"
    FUSING_REPORT = "fusing_report"
    COMPLETED = "completed"
    FAILED = "failed"


class ModuleStatus(StrEnum):
    """Uniform module-level execution and outcome states."""

    SUCCESS = "success"
    FAILURE = "failure"
    PROCESSING = "processing"
    UNAVAILABLE_MODEL = "unavailable_model"
    INSUFFICIENT_INPUT = "insufficient_input"
    LOW_CONFIDENCE = "low_confidence"
    MISSING_RESULTS = "missing_results"


NON_PREDICTIVE_MODULE_STATUSES: frozenset[ModuleStatus] = frozenset(
    {
        ModuleStatus.PROCESSING,
        ModuleStatus.UNAVAILABLE_MODEL,
        ModuleStatus.INSUFFICIENT_INPUT,
        ModuleStatus.MISSING_RESULTS,
        ModuleStatus.FAILURE,
    }
)


class ConfidenceLevel(StrEnum):
    """Discrete confidence bands mapped from [0.0, 1.0] confidence scores."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskTier(StrEnum):
    """Categorical risk indicator levels."""

    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    INCONCLUSIVE = "inconclusive"


class BiasSlant(StrEnum):
    """Three-class political/ideological framing slant."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class ModelRuntime(StrEnum):
    """Supported inference execution backends."""

    ONNX = "onnx"
    PYTORCH = "pytorch"
    SPACY = "spacy"
    PADDLE = "paddle"
    EASYOCR = "easyocr"
    DETERMINISTIC = "deterministic"
    HYBRID = "hybrid"


class LocationEntityType(StrEnum):
    """Geospatial entity classifications."""

    GPE = "GPE"
    LOC = "LOC"
    FAC = "FAC"
    EXIF_GPS = "EXIF_GPS"


class LocationProvenance(StrEnum):
    """Source stream that originated a geospatial reference."""

    USER_TEXT = "user_text"
    OCR_TEXT = "ocr_text"
    EXIF_GPS = "exif_gps"


class GeocoderProvider(StrEnum):
    """Resolution backend that produced coordinates."""

    POSTGRES_CACHE = "postgres_cache"
    GEONAMESCACHE = "geonamescache"
    NOMINATIM = "nominatim"
    EXIF_METADATA = "exif_metadata"
    UNRESOLVED = "unresolved"


class ModalityName(StrEnum):
    """Analytical sub-modules tracked by multimodal fusion."""

    NLP = "nlp"
    VERIFICATION = "verification"
    VISION = "vision"
    OCR = "ocr"
    GEOLOCATION = "geolocation"
    CROSS_MODAL = "cross_modal"


class ErrorCode(StrEnum):
    """Standard machine-readable API and module error codes."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_INPUT_TYPE = "INVALID_INPUT_TYPE"
    TEXT_TOO_SHORT = "TEXT_TOO_SHORT"
    TEXT_TOO_LONG = "TEXT_TOO_LONG"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    MEDIA_SIGNATURE_MISMATCH = "MEDIA_SIGNATURE_MISMATCH"
    VIDEO_DURATION_EXCEEDED = "VIDEO_DURATION_EXCEEDED"
    ANALYSIS_NOT_FOUND = "ANALYSIS_NOT_FOUND"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    ACCESS_DENIED = "ACCESS_DENIED"
    CONFLICT = "CONFLICT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    INFERENCE_TIMEOUT = "INFERENCE_TIMEOUT"
    INFERENCE_FAILURE = "INFERENCE_FAILURE"
    GEOCODER_RATE_LIMITED = "GEOCODER_RATE_LIMITED"
    STORAGE_ERROR = "STORAGE_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
