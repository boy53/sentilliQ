import type {
  DatabaseHealthResponse,
  HealthStatusResponse,
  LivenessResponse,
  ReadinessResponse,
} from "../types";
import { API_TIMEOUTS, httpClient } from "./http";

export async function fetchHealthStatus(
  signal?: AbortSignal,
): Promise<HealthStatusResponse> {
  const { data } = await httpClient.get<HealthStatusResponse>("/health", {
    signal,
    timeout: API_TIMEOUTS.HEALTH,
  });
  return data;
}

export async function fetchReadinessStatus(
  signal?: AbortSignal,
): Promise<ReadinessResponse> {
  const { data } = await httpClient.get<ReadinessResponse>("/health/ready", {
    signal,
    timeout: API_TIMEOUTS.HEALTH,
    validateStatus: (status) => status === 200 || status === 503,
  });
  return data;
}

export async function fetchLivenessStatus(
  signal?: AbortSignal,
): Promise<LivenessResponse> {
  const { data } = await httpClient.get<LivenessResponse>("/health/live", {
    signal,
    timeout: API_TIMEOUTS.HEALTH,
  });
  return data;
}

export async function fetchDatabaseHealth(
  signal?: AbortSignal,
): Promise<DatabaseHealthResponse> {
  const { data } = await httpClient.get<DatabaseHealthResponse>("/health/db", {
    signal,
    timeout: API_TIMEOUTS.HEALTH,
  });
  return data;
}
