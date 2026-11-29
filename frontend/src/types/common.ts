import type { ConfidenceLevel, ModelRuntime, ModuleStatus } from "./enums";
import type { ErrorDetail } from "./errors";

export const SCHEMA_VERSION = "1.0.0" as const;
export const LOW_CONFIDENCE_THRESHOLD = 0.5;
export const HIGH_CONFIDENCE_THRESHOLD = 0.8;

export function confidenceToLevel(score: number): ConfidenceLevel {
  if (score < LOW_CONFIDENCE_THRESHOLD) {
    return "low";
  }
  if (score < HIGH_CONFIDENCE_THRESHOLD) {
    return "medium";
  }
  return "high";
}

export interface ModelMetadata {
  model_id: string;
  model_version: string;
  runtime: ModelRuntime;
  weights_sha256: string | null;
  calibrated: boolean;
  is_baseline: boolean;
  latency_ms: number | null;
}

export interface ModuleResultBase {
  schema_version: string;
  status: ModuleStatus;
  status_reason: string | null;
  confidence: number | null;
  confidence_level: ConfidenceLevel | null;
  model_meta: ModelMetadata | null;
  sub_models: ModelMetadata[];
  warnings: string[];
  error: ErrorDetail | null;
  processing_ms: number | null;
}
