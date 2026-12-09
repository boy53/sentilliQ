import type { AxiosProgressEvent } from "axios";
import {
  SCHEMA_VERSION,
  type AnalysisHistory,
  type AnalysisHistoryQuery,
  type AnalysisResponse,
  type FactVerifyRequest,
  type FactVerifyResponse,
  type ImageAnalysisFormFields,
  type ImageInputSubtype,
  type TextAnalysisCreateRequest,
  type UrlAnalysisCreateRequest,
  type VideoAnalysisFormFields,
} from "../types";
import { API_TIMEOUTS, httpClient } from "./http";

export type AnalyzeTextPayload = TextAnalysisCreateRequest;
export type AnalyzeUrlPayload = UrlAnalysisCreateRequest;
export type VerifyFactPayload = FactVerifyRequest;

export interface AnalyzeImageParams extends ImageAnalysisFormFields {
  input_type?: ImageInputSubtype;
  onUploadProgress?: (percent: number) => void;
}

export interface AnalyzeVideoParams extends VideoAnalysisFormFields {
  onUploadProgress?: (percent: number) => void;
}

const MAX_SEARCH_QUERY_CHARS = 200;

function handleAxiosUploadProgress(
  callback?: (percent: number) => void,
): ((event: AxiosProgressEvent) => void) | undefined {
  if (!callback) {
    return undefined;
  }
  return (event: AxiosProgressEvent) => {
    const pct =
      event.total && event.total > 0
        ? Math.round((event.loaded * 100) / event.total)
        : 100;
    callback(Math.min(100, Math.max(0, pct)));
  };
}

function normalizeAnalysisId(analysisId: string): string {
  const trimmed = analysisId.trim();
  if (!trimmed) {
    throw new Error("Analysis ID is required.");
  }
  return encodeURIComponent(trimmed);
}

export async function analyzeText(
  payload: AnalyzeTextPayload,
  signal?: AbortSignal,
): Promise<AnalysisResponse> {
  const requestBody: TextAnalysisCreateRequest = {
    schema_version: payload.schema_version ?? SCHEMA_VERSION,
    input_type: "text",
    text: payload.text,
    source_context: payload.source_context ?? null,
    skip_cache: Boolean(payload.skip_cache),
  };

  const { data } = await httpClient.post<AnalysisResponse>(
    "/analyze/text",
    requestBody,
    { signal, timeout: API_TIMEOUTS.TEXT_ANALYSIS },
  );
  return data;
}

export async function analyzeUrl(
  payload: AnalyzeUrlPayload,
  signal?: AbortSignal,
): Promise<AnalysisResponse> {
  const requestBody: UrlAnalysisCreateRequest = {
    schema_version: payload.schema_version ?? SCHEMA_VERSION,
    input_type: "url",
    url: payload.url.trim(),
    source_context: payload.source_context ?? null,
    skip_cache: Boolean(payload.skip_cache),
  };

  const { data } = await httpClient.post<AnalysisResponse>(
    "/analyze/url",
    requestBody,
    { signal, timeout: API_TIMEOUTS.URL_ANALYSIS },
  );
  return data;
}

export async function verifyFact(
  payload: VerifyFactPayload,
  signal?: AbortSignal,
): Promise<FactVerifyResponse> {
  const requestBody: FactVerifyRequest = {
    schema_version: payload.schema_version ?? SCHEMA_VERSION,
    claim: payload.claim.trim(),
    title: payload.title?.trim() || null,
    skip_cache: Boolean(payload.skip_cache),
  };

  const { data } = await httpClient.post<FactVerifyResponse>(
    "/verify",
    requestBody,
    { signal, timeout: API_TIMEOUTS.TEXT_ANALYSIS },
  );
  return data;
}

export async function analyzeImage(
  params: AnalyzeImageParams,
  signal?: AbortSignal,
): Promise<AnalysisResponse> {
  const formData = new FormData();
  formData.append("file", params.file);
  formData.append("input_type", params.input_type ?? "image");

  const trimmedText = params.text?.trim();
  if (trimmedText) {
    formData.append("text", trimmedText);
  }
  const trimmedContext = params.source_context?.trim();
  if (trimmedContext) {
    formData.append("source_context", trimmedContext);
  }
  if (params.skip_cache !== undefined) {
    formData.append("skip_cache", String(Boolean(params.skip_cache)));
  }

  const { data } = await httpClient.post<AnalysisResponse>(
    "/analyze/image",
    formData,
    {
      signal,
      timeout: API_TIMEOUTS.IMAGE_ANALYSIS,
      onUploadProgress: handleAxiosUploadProgress(params.onUploadProgress),
    },
  );
  return data;
}

export async function analyzeVideo(
  params: AnalyzeVideoParams,
  signal?: AbortSignal,
): Promise<AnalysisResponse> {
  const formData = new FormData();
  formData.append("file", params.file);

  const trimmedText = params.text?.trim();
  if (trimmedText) {
    formData.append("text", trimmedText);
  }
  const trimmedContext = params.source_context?.trim();
  if (trimmedContext) {
    formData.append("source_context", trimmedContext);
  }
  if (params.skip_cache !== undefined) {
    formData.append("skip_cache", String(Boolean(params.skip_cache)));
  }

  const { data } = await httpClient.post<AnalysisResponse>(
    "/analyze/video",
    formData,
    {
      signal,
      timeout: API_TIMEOUTS.VIDEO_ANALYSIS,
      onUploadProgress: handleAxiosUploadProgress(params.onUploadProgress),
    },
  );
  return data;
}

export async function listAnalyses(
  query?: AnalysisHistoryQuery,
  signal?: AbortSignal,
): Promise<AnalysisHistory> {
  const params: Record<string, string | number> = {};
  if (query?.page !== undefined && Number.isFinite(query.page)) {
    params.page = Math.max(1, Math.trunc(query.page));
  }
  if (query?.page_size !== undefined && Number.isFinite(query.page_size)) {
    params.page_size = Math.min(100, Math.max(1, Math.trunc(query.page_size)));
  }
  if (query?.input_type) {
    params.input_type = query.input_type;
  }
  if (query?.status) {
    params.status = query.status;
  }
  if (query?.risk_tier) {
    params.risk_tier = query.risk_tier;
  }
  const trimmedSearch = query?.search?.trim();
  if (trimmedSearch) {
    params.search = trimmedSearch.slice(0, MAX_SEARCH_QUERY_CHARS);
  }

  const { data } = await httpClient.get<AnalysisHistory>("/analyses", {
    params,
    signal,
  });
  return data;
}

export async function getAnalysis(
  analysisId: string,
  signal?: AbortSignal,
): Promise<AnalysisResponse> {
  const encodedId = normalizeAnalysisId(analysisId);
  const { data } = await httpClient.get<AnalysisResponse>(
    `/analyses/${encodedId}`,
    { signal },
  );
  return data;
}

export async function deleteAnalysis(
  analysisId: string,
  signal?: AbortSignal,
): Promise<void> {
  const encodedId = normalizeAnalysisId(analysisId);
  await httpClient.delete(`/analyses/${encodedId}`, {
    signal,
  });
}
