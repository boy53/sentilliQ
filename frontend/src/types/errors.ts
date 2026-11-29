import type { ErrorCode } from "./enums";

export interface ValidationIssue {
  field: string;
  message: string;
  code: string;
}

export interface ErrorDetail {
  code: ErrorCode;
  message: string;
  retryable: boolean;
  details: Record<string, string | number | boolean | null> | null;
}

export interface ErrorResponse {
  schema_version: string;
  error: ErrorDetail;
  issues: ValidationIssue[];
  request_id: string | null;
  analysis_id: string | null;
  timestamp: string;
}
