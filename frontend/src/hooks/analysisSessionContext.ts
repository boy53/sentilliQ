import { createContext, useContext } from "react";
import type { AnalysisResponse } from "../types";

export interface AnalysisSessionContextValue {
  recentResponses: AnalysisResponse[];
  latestResponse: AnalysisResponse | null;
  recordAnalysis: (response: AnalysisResponse) => void;
  getCachedAnalysis: (analysisId: string) => AnalysisResponse | undefined;
  removeCachedAnalysis: (analysisId: string) => void;
  clearAnalysisSession?: () => void;
}

export const AnalysisSessionContext =
  createContext<AnalysisSessionContextValue | null>(null);

export function useAnalysisSession(): AnalysisSessionContextValue {
  const ctx = useContext(AnalysisSessionContext);
  if (ctx) {
    return ctx;
  }
  return {
    recentResponses: [],
    latestResponse: null,
    recordAnalysis: () => undefined,
    getCachedAnalysis: () => undefined,
    removeCachedAnalysis: () => undefined,
  };
}
