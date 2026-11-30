import axios, { AxiosHeaders, type InternalAxiosRequestConfig } from "axios";

export const API_TIMEOUTS = {
  DEFAULT: 30_000,
  HEALTH: 10_000,
  TEXT_ANALYSIS: 95_000,
  IMAGE_ANALYSIS: 125_000,
  VIDEO_ANALYSIS: 190_000,
  URL_ANALYSIS: 125_000,
} as const;

export function resolveApiBaseUrl(rawUrl?: string): string {
  const trimmed = rawUrl?.trim();
  if (!trimmed) {
    return "/api/v1";
  }
  const normalized = trimmed.replace(/\/+$/, "");
  return normalized || "/";
}

export function resolveDefaultTimeoutMs(rawTimeout?: string): number {
  const trimmed = rawTimeout?.trim();
  if (!trimmed) {
    return API_TIMEOUTS.DEFAULT;
  }
  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return API_TIMEOUTS.DEFAULT;
  }
  return Math.trunc(parsed);
}

export function generateRequestId(): string {
  if (
    typeof globalThis.crypto !== "undefined" &&
    typeof globalThis.crypto.randomUUID === "function"
  ) {
    return globalThis.crypto.randomUUID();
  }
  const randomPart = Math.random().toString(16).slice(2, 10);
  return `req_${Date.now().toString(16)}_${randomPart}`;
}

export const API_BASE_URL = resolveApiBaseUrl(
  import.meta.env.VITE_API_BASE_URL,
);

export const httpClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: resolveDefaultTimeoutMs(import.meta.env.VITE_API_TIMEOUT_MS),
  transitional: {
    clarifyTimeoutError: true,
  },
  headers: {
    Accept: "application/json",
  },
});

function isPlainJsonPayload(data: unknown): boolean {
  if (data === null || typeof data !== "object") {
    return false;
  }
  if (typeof FormData !== "undefined" && data instanceof FormData) {
    return false;
  }
  if (
    typeof URLSearchParams !== "undefined" &&
    data instanceof URLSearchParams
  ) {
    return false;
  }
  if (typeof Blob !== "undefined" && data instanceof Blob) {
    return false;
  }
  if (typeof ArrayBuffer !== "undefined" && data instanceof ArrayBuffer) {
    return false;
  }
  return true;
}

httpClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const headers = AxiosHeaders.from(config.headers);

  if (!headers.has("X-Request-ID")) {
    headers.set("X-Request-ID", generateRequestId());
  }

  if (typeof FormData !== "undefined" && config.data instanceof FormData) {
    // Allow the browser/XHR adapter to set the multipart boundary automatically.
    headers.delete("Content-Type");
  } else if (isPlainJsonPayload(config.data) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  config.headers = headers;
  return config;
});
