import type {
  AnalysisStatus,
  InputType,
  ModuleStatus,
  PipelineStage,
} from "./enums";
import type { ErrorDetail } from "./errors";

export interface ModuleStageStatus {
  nlp: ModuleStatus;
  vision: ModuleStatus;
  ocr: ModuleStatus;
  geolocation: ModuleStatus;
  fusion: ModuleStatus;
}

export interface ProcessingStatus {
  schema_version: string;
  analysis_id: string;
  input_type: InputType;
  status: AnalysisStatus;
  stage: PipelineStage;
  progress_percent: number;
  module_statuses: ModuleStageStatus;
  message: string | null;
  poll_after_ms: number;
  created_at: string;
  updated_at: string;
  error: ErrorDetail | null;
}
