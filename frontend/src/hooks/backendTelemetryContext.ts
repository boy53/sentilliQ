import { createContext, useContext } from "react";
import type { BackendHealthState } from "./useBackendHealth";

export const BackendTelemetryContext = createContext<BackendHealthState | null>(
  null,
);

export function useDashboardTelemetry(): BackendHealthState | null {
  return useContext(BackendTelemetryContext);
}
