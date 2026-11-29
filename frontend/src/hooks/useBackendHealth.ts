import { useCallback, useEffect, useRef, useState } from "react";
import { fetchHealthStatus, fetchReadinessStatus } from "../services";
import type { HealthStatusResponse, ReadinessResponse } from "../types";
import {
  isRequestCanceled,
  normalizeApiError,
  type NormalizedApiError,
} from "../utils";

export type BackendConnectionState =
  "checking" | "online" | "degraded" | "offline";

export interface BackendHealthState {
  connectionState: BackendConnectionState;
  health: HealthStatusResponse | null;
  readiness: ReadinessResponse | null;
  error: NormalizedApiError | null;
  lastCheckedAt: string | null;
  refresh: () => void;
}

export function useBackendHealth(): BackendHealthState {
  const [connectionState, setConnectionState] =
    useState<BackendConnectionState>("checking");
  const [health, setHealth] = useState<HealthStatusResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);

  const checkHealth = useCallback(() => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    setConnectionState("checking");

    void (async () => {
      try {
        const [healthResult, readinessResult] = await Promise.allSettled([
          fetchHealthStatus(controller.signal),
          fetchReadinessStatus(controller.signal),
        ]);

        if (controller.signal.aborted) {
          return;
        }

        const healthRejectedCanceled =
          healthResult.status === "rejected" &&
          isRequestCanceled(healthResult.reason);
        const readinessRejectedCanceled =
          readinessResult.status === "rejected" &&
          isRequestCanceled(readinessResult.reason);

        if (healthRejectedCanceled || readinessRejectedCanceled) {
          return;
        }

        const nowIso = new Date().toISOString();
        setLastCheckedAt(nowIso);

        if (healthResult.status === "fulfilled") {
          setHealth(healthResult.value);
          setError(null);

          if (readinessResult.status === "fulfilled") {
            setReadiness(readinessResult.value);
            setConnectionState(
              readinessResult.value.status === "ready" ? "online" : "degraded",
            );
          } else {
            setReadiness(null);
            setConnectionState("degraded");
          }
          return;
        }

        setHealth(null);
        setReadiness(null);
        setError(normalizeApiError(healthResult.reason));
        setConnectionState("offline");
      } catch (err: unknown) {
        if (!isRequestCanceled(err) && !controller.signal.aborted) {
          setHealth(null);
          setReadiness(null);
          setError(normalizeApiError(err));
          setConnectionState("offline");
          setLastCheckedAt(new Date().toISOString());
        }
      }
    })();
  }, []);

  useEffect(() => {
    checkHealth();
    return () => {
      abortControllerRef.current?.abort();
    };
  }, [checkHealth]);

  return {
    connectionState,
    health,
    readiness,
    error,
    lastCheckedAt,
    refresh: checkHealth,
  };
}
