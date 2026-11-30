import {
  AxiosError,
  AxiosHeaders,
  type AxiosAdapter,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from "axios";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  API_BASE_URL,
  API_TIMEOUTS,
  analyzeImage,
  analyzeText,
  analyzeUrl,
  analyzeVideo,
  deleteAnalysis,
  fetchDatabaseHealth,
  fetchHealthStatus,
  fetchLivenessStatus,
  fetchReadinessStatus,
  getAnalysis,
  httpClient,
  listAnalyses,
  resolveApiBaseUrl,
  resolveDefaultTimeoutMs,
} from "../src/services";
import { SCHEMA_VERSION, type AnalysisResponse } from "../src/types";
import { normalizeApiError } from "../src/utils";

function makeSampleResponse(
  overrides?: Partial<AnalysisResponse>,
): AnalysisResponse {
  return {
    schema_version: SCHEMA_VERSION,
    analysis_id: "11111111-2222-4333-8444-555555555555",
    input_type: "text",
    status: "partial",
    results: {
      nlp: {
        schema_version: SCHEMA_VERSION,
        status: "unavailable_model",
        status_reason: "Model not loaded.",
        confidence: null,
        confidence_level: null,
        model_meta: null,
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 1,
        alphabetic_token_count: 16,
        verdict: null,
        predicted_label: null,
        label_probabilities: {},
        credibility: null,
        bias: null,
        sensationalism_score: null,
        evidence_spans: [],
        entities: [],
      },
      vision: null,
      ocr: null,
      geolocation: {
        schema_version: SCHEMA_VERSION,
        status: "missing_results",
        status_reason: "No places detected.",
        confidence: null,
        confidence_level: null,
        model_meta: null,
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 2,
        locations: [],
        unresolved_mentions: [],
        exif_gps_present: false,
        coordinate_conflict_detected: false,
        conflict_summary: null,
      },
    },
    final_result: {
      schema_version: SCHEMA_VERSION,
      status: "unavailable_model",
      status_reason: "No predictive modality available.",
      confidence: null,
      confidence_level: null,
      model_meta: null,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 1,
      overall_risk_score: null,
      risk_tier: "inconclusive",
      assessment_label: "insufficient_evidence",
      summary: "No predictive module could evaluate this submission.",
      disclaimer:
        "Outputs represent probabilistic linguistic and forensic indicators and do not constitute definitive real-world fact verification.",
      cross_modal: null,
      contributions: [],
      evaluated_modalities: [],
      unavailable_modalities: ["nlp", "geolocation"],
      key_findings: [],
    },
    created_at: "2026-11-28T10:00:00Z",
    completed_at: "2026-11-28T10:00:01Z",
    processing_ms: 42,
    cached: false,
    content_sha256: null,
    error: null,
    ...overrides,
  };
}

function buildAxiosResponse<T>(
  config: InternalAxiosRequestConfig,
  data: T,
  status = 200,
): AxiosResponse<T> {
  return {
    data,
    status,
    statusText: status === 204 ? "No Content" : "OK",
    headers: new AxiosHeaders({ "X-Request-ID": "srv-req-001" }),
    config,
  };
}

describe("API service layer and Axios client", () => {
  let originalAdapter: AxiosAdapter | typeof httpClient.defaults.adapter;

  beforeEach(() => {
    originalAdapter = httpClient.defaults.adapter;
  });

  afterEach(() => {
    httpClient.defaults.adapter = originalAdapter;
  });

  it("normalizes base URL and default timeout configuration", () => {
    expect(API_BASE_URL).toBe("/api/v1");
    expect(resolveApiBaseUrl()).toBe("/api/v1");
    expect(resolveApiBaseUrl("  /api/v1///  ")).toBe("/api/v1");
    expect(resolveApiBaseUrl("http://127.0.0.1:8000/api/v1/")).toBe(
      "http://127.0.0.1:8000/api/v1",
    );
    expect(resolveDefaultTimeoutMs()).toBe(API_TIMEOUTS.DEFAULT);
    expect(resolveDefaultTimeoutMs("45000")).toBe(45000);
    expect(resolveDefaultTimeoutMs("-5")).toBe(API_TIMEOUTS.DEFAULT);
  });

  it("sends strict TextAnalysisCreateRequest JSON with X-Request-ID and timeout", async () => {
    let capturedConfig: InternalAxiosRequestConfig | null = null;
    const expected = makeSampleResponse();

    httpClient.defaults.adapter = async (config) => {
      capturedConfig = config;
      return buildAxiosResponse(config, expected);
    };

    const res = await analyzeText({
      text: "Officials in Geneva confirmed scheduled maintenance across central substations today.",
      source_context: "wire",
      skip_cache: true,
    });

    expect(res.analysis_id).toBe(expected.analysis_id);
    expect(capturedConfig).not.toBeNull();
    expect(capturedConfig!.method).toBe("post");
    expect(capturedConfig!.url).toBe("/analyze/text");
    expect(capturedConfig!.baseURL).toBe(API_BASE_URL);
    expect(capturedConfig!.timeout).toBe(API_TIMEOUTS.TEXT_ANALYSIS);
    expect(capturedConfig!.headers.get("X-Request-ID")).toBeTruthy();
    expect(capturedConfig!.headers.get("Content-Type")).toBe(
      "application/json",
    );
    expect(JSON.parse(capturedConfig!.data as string)).toEqual({
      schema_version: SCHEMA_VERSION,
      input_type: "text",
      text: "Officials in Geneva confirmed scheduled maintenance across central substations today.",
      source_context: "wire",
      skip_cache: true,
    });
  });

  it("submits URL analysis request cleanly to POST /analyze/url", async () => {
    let capturedConfig: InternalAxiosRequestConfig | null = null;
    const expected = makeSampleResponse({ input_type: "url" });
    httpClient.defaults.adapter = async (config) => {
      capturedConfig = config;
      return buildAxiosResponse(config, expected);
    };

    const res = await analyzeUrl({
      url: "  https://news.example.com/geneva  ",
      source_context: "wire",
      skip_cache: false,
    });

    expect(res.input_type).toBe("url");
    expect(capturedConfig!.method).toBe("post");
    expect(capturedConfig!.url).toBe("/analyze/url");
    expect(capturedConfig!.timeout).toBe(API_TIMEOUTS.URL_ANALYSIS);
    expect(JSON.parse(capturedConfig!.data as string)).toEqual({
      schema_version: SCHEMA_VERSION,
      input_type: "url",
      url: "https://news.example.com/geneva",
      source_context: "wire",
      skip_cache: false,
    });
  });

  it("uploads image FormData without overriding multipart Content-Type and reports progress", async () => {
    let capturedConfig: InternalAxiosRequestConfig | null = null;
    const progressValues: number[] = [];

    httpClient.defaults.adapter = async (config) => {
      capturedConfig = config;
      config.onUploadProgress?.({
        loaded: 50,
        total: 100,
        bytes: 50,
        lengthComputable: true,
      });
      config.onUploadProgress?.({
        loaded: 100,
        total: 100,
        bytes: 50,
        lengthComputable: true,
      });
      return buildAxiosResponse(
        config,
        makeSampleResponse({ input_type: "meme" }),
      );
    };

    const file = new File(["png-data"], "claim.png", { type: "image/png" });
    const res = await analyzeImage({
      file,
      input_type: "meme",
      text: "  Meme caption  ",
      source_context: "  social post ",
      skip_cache: true,
      onUploadProgress: (pct) => progressValues.push(pct),
    });

    expect(res.input_type).toBe("meme");
    expect(progressValues).toEqual([50, 100]);
    expect(capturedConfig!.url).toBe("/analyze/image");
    expect(capturedConfig!.timeout).toBe(API_TIMEOUTS.IMAGE_ANALYSIS);
    expect(
      String(capturedConfig!.headers.get("Content-Type") ?? ""),
    ).not.toContain("application/json");

    const sentForm = capturedConfig!.data as FormData;
    expect(sentForm).toBeInstanceOf(FormData);
    expect(sentForm.get("file")).toBe(file);
    expect(sentForm.get("input_type")).toBe("meme");
    expect(sentForm.get("text")).toBe("Meme caption");
    expect(sentForm.get("source_context")).toBe("social post");
    expect(sentForm.get("skip_cache")).toBe("true");
  });

  it("uploads video FormData without extra input_type field and clamps query params", async () => {
    const configs: InternalAxiosRequestConfig[] = [];

    httpClient.defaults.adapter = async (config) => {
      configs.push(config);
      if (config.url === "/analyze/video") {
        return buildAxiosResponse(
          config,
          makeSampleResponse({ input_type: "video" }),
        );
      }
      if (config.url === "/analyses") {
        return buildAxiosResponse(config, {
          schema_version: SCHEMA_VERSION,
          items: [],
          total: 0,
          page: 1,
          page_size: 100,
          total_pages: 0,
          has_next: false,
        });
      }
      if (config.method === "delete") {
        return buildAxiosResponse(config, undefined, 204);
      }
      return buildAxiosResponse(config, makeSampleResponse());
    };

    const videoFile = new File(["mp4"], "clip.mp4", { type: "video/mp4" });
    await analyzeVideo({ file: videoFile, skip_cache: false });
    await listAnalyses({
      page: 0,
      page_size: 500,
      input_type: "video",
      status: "partial",
      risk_tier: "inconclusive",
      search: `  ${"a".repeat(250)}  `,
    });
    await getAnalysis("  11111111-2222-4333-8444-555555555555 ");
    await deleteAnalysis("11111111-2222-4333-8444-555555555555");

    const videoForm = configs[0].data as FormData;
    expect(configs[0].url).toBe("/analyze/video");
    expect(configs[0].timeout).toBe(API_TIMEOUTS.VIDEO_ANALYSIS);
    expect(videoForm.get("file")).toBe(videoFile);
    expect(videoForm.get("input_type")).toBeNull();
    expect(videoForm.get("skip_cache")).toBe("false");

    expect(configs[1].url).toBe("/analyses");
    expect(configs[1].params).toEqual({
      page: 1,
      page_size: 100,
      input_type: "video",
      status: "partial",
      risk_tier: "inconclusive",
      search: "a".repeat(200),
    });

    expect(configs[2].url).toBe(
      "/analyses/11111111-2222-4333-8444-555555555555",
    );
    expect(configs[2].method).toBe("get");
    expect(configs[3].url).toBe(
      "/analyses/11111111-2222-4333-8444-555555555555",
    );
    expect(configs[3].method).toBe("delete");
  });

  it("calls all health endpoints with the health timeout", async () => {
    const requestedUrls: string[] = [];
    const timeouts: number[] = [];

    httpClient.defaults.adapter = async (config) => {
      requestedUrls.push(config.url ?? "");
      timeouts.push(config.timeout ?? 0);
      return buildAxiosResponse(config, {
        status: "ok",
        service: "api",
        version: "0.1.0",
        environment: "test",
        timestamp: "2026-11-28T12:00:00Z",
      });
    };

    await fetchHealthStatus();
    await fetchReadinessStatus();
    await fetchLivenessStatus();
    await fetchDatabaseHealth();

    expect(requestedUrls).toEqual([
      "/health",
      "/health/ready",
      "/health/live",
      "/health/db",
    ]);
    expect(timeouts.every((t) => t === API_TIMEOUTS.HEALTH)).toBe(true);
  });

  it("normalizes network errors, timeouts, validation errors, and 502 proxy failures", () => {
    const networkErr = new AxiosError("Network Error", "ERR_NETWORK");
    const normNetwork = normalizeApiError(networkErr);
    expect(normNetwork.code).toBe("NETWORK_UNREACHABLE");
    expect(normNetwork.isNetworkError).toBe(true);
    expect(normNetwork.isTimeout).toBe(false);
    expect(normNetwork.retryable).toBe(true);

    const clientTimeoutErr = new AxiosError(
      "timeout of 35000ms exceeded",
      "ECONNABORTED",
    );
    const normClientTimeout = normalizeApiError(clientTimeoutErr);
    expect(normClientTimeout.code).toBe("REQUEST_TIMEOUT");
    expect(normClientTimeout.isTimeout).toBe(true);
    expect(normClientTimeout.isNetworkError).toBe(true);

    const serverTimeoutErr = new AxiosError(
      "Gateway Timeout",
      "ERR_BAD_RESPONSE",
      undefined,
      undefined,
      {
        status: 504,
        statusText: "Gateway Timeout",
        headers: new AxiosHeaders({ "x-request-id": "hdr-timeout-1" }),
        config: { headers: new AxiosHeaders() },
        data: {
          schema_version: SCHEMA_VERSION,
          error: {
            code: "INFERENCE_TIMEOUT",
            message: "Text analysis exceeded configured timeout.",
            retryable: true,
            details: null,
          },
          issues: [],
          request_id: null,
          analysis_id: "99999999-2222-4333-8444-555555555555",
          timestamp: "2026-11-28T12:00:00Z",
        },
      },
    );
    const normServerTimeout = normalizeApiError(serverTimeoutErr);
    expect(normServerTimeout.code).toBe("INFERENCE_TIMEOUT");
    expect(normServerTimeout.isTimeout).toBe(true);
    expect(normServerTimeout.retryable).toBe(true);
    expect(normServerTimeout.requestId).toBe("hdr-timeout-1");
    expect(normServerTimeout.analysisId).toBe(
      "99999999-2222-4333-8444-555555555555",
    );

    const payloadTooLargeErr = new AxiosError(
      "Payload Too Large",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 413,
        statusText: "Payload Too Large",
        headers: new AxiosHeaders(),
        config: { headers: new AxiosHeaders() },
        data: {
          schema_version: SCHEMA_VERSION,
          error: {
            code: "PAYLOAD_TOO_LARGE",
            message: "Image exceeds 10 MB limit.",
            retryable: false,
            details: { max_bytes: 10485760, received_bytes: 12000000 },
          },
          issues: [],
          request_id: "req-413",
          analysis_id: null,
          timestamp: "2026-11-28T12:00:00Z",
        },
      },
    );
    const norm413 = normalizeApiError(payloadTooLargeErr);
    expect(norm413.isValidationError).toBe(true);
    expect(norm413.isTimeout).toBe(false);
    expect(norm413.details).toEqual({
      max_bytes: 10485760,
      received_bytes: 12000000,
    });

    const proxy502 = new AxiosError(
      "Bad Gateway",
      "ERR_BAD_RESPONSE",
      undefined,
      undefined,
      {
        status: 502,
        statusText: "Bad Gateway",
        headers: new AxiosHeaders(),
        config: { headers: new AxiosHeaders() },
        data: "Bad Gateway",
      },
    );
    const norm502 = normalizeApiError(proxy502);
    expect(norm502.code).toBe("BACKEND_UNAVAILABLE");
    expect(norm502.isNetworkError).toBe(true);
    expect(norm502.retryable).toBe(true);
  });

  it("rejects blank analysis IDs before issuing network calls", async () => {
    await expect(getAnalysis("   ")).rejects.toThrow(/Analysis ID/i);
    await expect(deleteAnalysis("")).rejects.toThrow(/Analysis ID/i);
  });

  it("rejects 200 HTML SPA fallback responses from unreachable API routes", async () => {
    httpClient.defaults.adapter = async (config) => ({
      data: "<!doctype html><html><body>SPA Fallback</body></html>",
      status: 200,
      statusText: "OK",
      headers: new AxiosHeaders({ "content-type": "text/html; charset=utf-8" }),
      config,
    });

    await expect(fetchHealthStatus()).rejects.toMatchObject({
      isAxiosError: true,
      response: { status: 503 },
    });
  });
});
