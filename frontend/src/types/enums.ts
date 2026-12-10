export const INPUT_TYPES = [
  "text",
  "image",
  "meme",
  "screenshot",
  "video",
  "url",
] as const;
export type InputType = (typeof INPUT_TYPES)[number];

export const ANALYSIS_STATUSES = [
  "queued",
  "processing",
  "completed",
  "partial",
  "failed",
] as const;
export type AnalysisStatus = (typeof ANALYSIS_STATUSES)[number];

export const PIPELINE_STAGES = [
  "queued",
  "validating",
  "processing_cv_ocr",
  "processing_nlp_geo",
  "fusing_report",
  "completed",
  "failed",
] as const;
export type PipelineStage = (typeof PIPELINE_STAGES)[number];

export const MODULE_STATUSES = [
  "success",
  "failure",
  "processing",
  "unavailable_model",
  "insufficient_input",
  "low_confidence",
  "missing_results",
] as const;
export type ModuleStatus = (typeof MODULE_STATUSES)[number];

export const NON_PREDICTIVE_MODULE_STATUSES: readonly ModuleStatus[] = [
  "processing",
  "unavailable_model",
  "insufficient_input",
  "missing_results",
  "failure",
] as const;

export function isPredictiveModuleStatus(status: ModuleStatus): boolean {
  return status === "success" || status === "low_confidence";
}

export const CONFIDENCE_LEVELS = ["low", "medium", "high"] as const;
export type ConfidenceLevel = (typeof CONFIDENCE_LEVELS)[number];

export const RISK_TIERS = ["low", "moderate", "high", "inconclusive"] as const;
export type RiskTier = (typeof RISK_TIERS)[number];

export const BIAS_SLANTS = ["left", "center", "right"] as const;
export type BiasSlant = (typeof BIAS_SLANTS)[number];

export const MODEL_RUNTIMES = [
  "onnx",
  "pytorch",
  "spacy",
  "paddle",
  "easyocr",
  "deterministic",
  "hybrid",
] as const;
export type ModelRuntime = (typeof MODEL_RUNTIMES)[number];

export const LOCATION_ENTITY_TYPES = ["GPE", "LOC", "FAC", "EXIF_GPS"] as const;
export type LocationEntityType = (typeof LOCATION_ENTITY_TYPES)[number];

export const LOCATION_PROVENANCES = [
  "user_text",
  "ocr_text",
  "exif_gps",
] as const;
export type LocationProvenance = (typeof LOCATION_PROVENANCES)[number];

export const GEOCODER_PROVIDERS = [
  "postgres_cache",
  "geonamescache",
  "nominatim",
  "exif_metadata",
  "unresolved",
] as const;
export type GeocoderProvider = (typeof GEOCODER_PROVIDERS)[number];

export const MODALITY_NAMES = [
  "nlp",
  "verification",
  "vision",
  "ocr",
  "geolocation",
  "cross_modal",
] as const;
export type ModalityName = (typeof MODALITY_NAMES)[number];

export const ERROR_CODES = [
  "VALIDATION_ERROR",
  "INVALID_INPUT_TYPE",
  "TEXT_TOO_SHORT",
  "TEXT_TOO_LONG",
  "PAYLOAD_TOO_LARGE",
  "UNSUPPORTED_MEDIA_TYPE",
  "MEDIA_SIGNATURE_MISMATCH",
  "VIDEO_DURATION_EXCEEDED",
  "ANALYSIS_NOT_FOUND",
  "AUTHENTICATION_REQUIRED",
  "ACCESS_DENIED",
  "CONFLICT",
  "MODEL_UNAVAILABLE",
  "INFERENCE_TIMEOUT",
  "INFERENCE_FAILURE",
  "GEOCODER_RATE_LIMITED",
  "STORAGE_ERROR",
  "DATABASE_ERROR",
  "RATE_LIMIT_EXCEEDED",
  "INTERNAL_ERROR",
] as const;
export type ErrorCode = (typeof ERROR_CODES)[number];
