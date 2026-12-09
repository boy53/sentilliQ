import { useCallback, useMemo, useState, type ReactNode } from "react";
import { AnalysisSessionContext } from "../hooks/analysisSessionContext";
import type { AnalysisResponse } from "../types";

const MAX_SESSION_ENTRIES = 25;

export function AnalysisSessionProvider({ children }: { children: ReactNode }) {
  const [recentResponses, setRecentResponses] = useState<AnalysisResponse[]>(
    [],
  );

  const recordAnalysis = useCallback((response: AnalysisResponse) => {
    setRecentResponses((prev) => {
      const filtered = prev.filter(
        (item) => item.analysis_id !== response.analysis_id,
      );
      return [response, ...filtered].slice(0, MAX_SESSION_ENTRIES);
    });
  }, []);

  const getCachedAnalysis = useCallback(
    (analysisId: string) =>
      recentResponses.find((item) => item.analysis_id === analysisId),
    [recentResponses],
  );

  const removeCachedAnalysis = useCallback((analysisId: string) => {
    setRecentResponses((prev) =>
      prev.filter((item) => item.analysis_id !== analysisId),
    );
  }, []);
  const clearAnalysisSession = useCallback(() => setRecentResponses([]), []);

  const value = useMemo(
    () => ({
      recentResponses,
      latestResponse: recentResponses[0] ?? null,
      recordAnalysis,
      getCachedAnalysis,
      removeCachedAnalysis,
      clearAnalysisSession,
    }),
    [
      recentResponses,
      recordAnalysis,
      getCachedAnalysis,
      removeCachedAnalysis,
      clearAnalysisSession,
    ],
  );

  return (
    <AnalysisSessionContext.Provider value={value}>
      {children}
    </AnalysisSessionContext.Provider>
  );
}
