import type { AnalysisStatus, InputType } from "./enums";
import type { ErrorDetail } from "./errors";
import type { FusionResult } from "./fusion";
import type { GeolocationResult } from "./geolocation";
import type { NLPResult } from "./nlp";
import type { OCRResult } from "./ocr";
import type {
  EvidenceVerificationResult,
  UrlExtractionSummary,
} from "./verification";
import type { VisionResult } from "./vision";

export type ImageInputSubtype = "image" | "meme" | "screenshot";

export interface TextAnalysisCreateRequest {
  schema_version?: string;
  input_type?: "text";
  text: string;
  source_context?: string | null;
  skip_cache?: boolean;
}

export interface UrlAnalysisCreateRequest {
  schema_version?: string;
  input_type?: "url";
  url: string;
  source_context?: string | null;
  skip_cache?: boolean;
}

export interface ImageAnalysisFormFields {
  file: File;
  input_type?: ImageInputSubtype;
  text?: string;
  source_context?: string;
  skip_cache?: boolean;
}

export interface VideoAnalysisFormFields {
  file: File;
  text?: string;
  source_context?: string;
  skip_cache?: boolean;
}

export interface MediaInputMetadata {
  filename: string;
  mime_type: string;
  size_bytes: number;
  duration_seconds: number | null;
  sha256: string | null;
}

export interface AnalysisRequest {
  schema_version?: string;
  input_type: InputType;
  text: string | null;
  url?: string | null;
  media: MediaInputMetadata | null;
  source_context?: string | null;
  skip_cache?: boolean;
}

export interface AnalysisResults {
  nlp: NLPResult | null;
  vision: VisionResult | null;
  ocr: OCRResult | null;
  geolocation: GeolocationResult | null;
  url_extraction?: UrlExtractionSummary | null;
  verification?: EvidenceVerificationResult | null;
}

export interface AnalysisResponse {
  schema_version: string;
  analysis_id: string;
  input_type: InputType;
  status: AnalysisStatus;
  results: AnalysisResults;
  final_result: FusionResult | null;
  created_at: string;
  completed_at: string | null;
  processing_ms: number | null;
  cached: boolean;
  content_sha256: string | null;
  error: ErrorDetail | null;
}
