import axios, { type AxiosError } from "axios";
import type { ErrorCode, ErrorResponse, ValidationIssue } from "../types";

export interface NormalizedApiError {
  code: string;
  message: string;
  retryable: boolean;
  requestId: string | null;
  analysisId: string | null;
  details: Record<string, string | number | boolean | null> | null;
  issues: ValidationIssue[];
  isNetworkError: boolean;
  isTimeout: boolean;
  isValidationError: boolean;
  isCanceled: boolean;
  status: number | null;
}

const VALIDATION_ERROR_CODES: ReadonlySet<string> = new Set<ErrorCode>([
  "VALIDATION_ERROR",
  "INVALID_INPUT_TYPE",
  "TEXT_TOO_SHORT",
  "TEXT_TOO_LONG",
  "PAYLOAD_TOO_LARGE",
  "UNSUPPORTED_MEDIA_TYPE",
  "MEDIA_SIGNATURE_MISMATCH",
  "VIDEO_DURATION_EXCEEDED",
]);

const VALIDATION_HTTP_STATUSES = new Set([400, 413, 415, 422]);

function isErrorResponsePayload(data: unknown): data is ErrorResponse {
  if (!data || typeof data !== "object") {
    return false;
  }
  const candidate = data as Partial<ErrorResponse>;
  return (
    typeof candidate.error === "object" &&
    candidate.error !== null &&
    typeof candidate.error.message === "string"
  );
}

interface RawFastApiValidationItem {
  loc?: unknown;
  msg?: unknown;
  type?: unknown;
}

function parseFastApiDetailFallback(
  data: unknown,
): { message: string; issues: ValidationIssue[] } | null {
  if (!data || typeof data !== "object" || !("detail" in data)) {
    return null;
  }
  const detail = (data as { detail: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) {
    return { message: detail, issues: [] };
  }
  if (Array.isArray(detail)) {
    const issues: ValidationIssue[] = detail
      .filter(
        (item): item is RawFastApiValidationItem =>
          typeof item === "object" && item !== null,
      )
      .map((item) => {
        const field = Array.isArray(item.loc)
          ? item.loc.map(String).join(".")
          : "body";
        const message =
          typeof item.msg === "string" ? item.msg : "Invalid value.";
        const code =
          typeof item.type === "string" ? item.type : "validation_error";
        return {
          field: field || "body",
          message,
          code,
        };
      });
    return {
      message: "Request validation failed.",
      issues,
    };
  }
  return null;
}

function extractHeaderRequestId(err: AxiosError): string | null {
  const headers = err.response?.headers;
  if (!headers || typeof headers !== "object") {
    return null;
  }
  const rawRecord = headers as Record<string, unknown>;
  const value = rawRecord["x-request-id"] ?? rawRecord["X-Request-ID"];
  if (typeof value === "string" && value.trim()) {
    return value.trim();
  }
  return null;
}

function isTimeoutAxiosError(err: AxiosError): boolean {
  if (err.code === "ECONNABORTED" || err.code === "ETIMEDOUT") {
    return true;
  }
  return !err.response && /\btimeout\b/i.test(err.message);
}

export function isRequestCanceled(err: unknown): boolean {
  if (axios.isCancel(err)) {
    return true;
  }
  if (axios.isAxiosError(err) && err.code === "ERR_CANCELED") {
    return true;
  }
  return err instanceof DOMException && err.name === "AbortError";
}

export function normalizeApiError(err: unknown): NormalizedApiError {
  if (isRequestCanceled(err)) {
    return {
      code: "REQUEST_CANCELED",
      message: "Request was canceled.",
      retryable: true,
      requestId: null,
      analysisId: null,
      details: null,
      issues: [],
      isNetworkError: false,
      isTimeout: false,
      isValidationError: false,
      isCanceled: true,
      status: null,
    };
  }

  if (axios.isAxiosError(err)) {
    const status = err.response?.status ?? null;
    const responseData = err.response?.data;
    const headerRequestId = extractHeaderRequestId(err);

    if (isErrorResponsePayload(responseData)) {
      const code = responseData.error.code;
      const isTimeout =
        code === "INFERENCE_TIMEOUT" || status === 504 || status === 408;
      const isValidationError =
        VALIDATION_ERROR_CODES.has(code) ||
        (status !== null && VALIDATION_HTTP_STATUSES.has(status));

      return {
        code,
        message: responseData.error.message,
        retryable: responseData.error.retryable,
        requestId: responseData.request_id ?? headerRequestId,
        analysisId: responseData.analysis_id ?? null,
        details: responseData.error.details ?? null,
        issues: Array.isArray(responseData.issues) ? responseData.issues : [],
        isNetworkError: false,
        isTimeout,
        isValidationError,
        isCanceled: false,
        status,
      };
    }

    if (!err.response) {
      const timedOut = isTimeoutAxiosError(err);
      return {
        code: timedOut ? "REQUEST_TIMEOUT" : "NETWORK_UNREACHABLE",
        message: timedOut
          ? "The request timed out before the server responded."
          : "Can't reach the backend server.",
        retryable: true,
        requestId: null,
        analysisId: null,
        details: null,
        issues: [],
        isNetworkError: true,
        isTimeout: timedOut,
        isValidationError: false,
        isCanceled: false,
        status: null,
      };
    }

    if (status === 502) {
      return {
        code: "BACKEND_UNAVAILABLE",
        message: "Backend server is unreachable through the API proxy.",
        retryable: true,
        requestId: headerRequestId,
        analysisId: null,
        details: null,
        issues: [],
        isNetworkError: true,
        isTimeout: false,
        isValidationError: false,
        isCanceled: false,
        status,
      };
    }

    const detailFallback = parseFastApiDetailFallback(responseData);
    const isValidationError =
      status !== null && VALIDATION_HTTP_STATUSES.has(status);
    const isTimeout = status === 504 || status === 408;

    return {
      code: isTimeout
        ? "INFERENCE_TIMEOUT"
        : isValidationError
          ? "VALIDATION_ERROR"
          : `HTTP_${status ?? "ERROR"}`,
      message:
        detailFallback?.message ??
        (err.message || "Unexpected server response."),
      retryable: isTimeout || (status !== null && status >= 500),
      requestId: headerRequestId,
      analysisId: null,
      details: null,
      issues: detailFallback?.issues ?? [],
      isNetworkError: false,
      isTimeout,
      isValidationError,
      isCanceled: false,
      status,
    };
  }

  if (err instanceof Error) {
    return {
      code: "CLIENT_ERROR",
      message: err.message,
      retryable: false,
      requestId: null,
      analysisId: null,
      details: null,
      issues: [],
      isNetworkError: false,
      isTimeout: false,
      isValidationError: false,
      isCanceled: false,
      status: null,
    };
  }

  return {
    code: "UNKNOWN_ERROR",
    message: "An unexpected error occurred.",
    retryable: false,
    requestId: null,
    analysisId: null,
    details: null,
    issues: [],
    isNetworkError: false,
    isTimeout: false,
    isValidationError: false,
    isCanceled: false,
    status: null,
  };
}
