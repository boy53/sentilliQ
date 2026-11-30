import { AlertTriangle, BarChart3, RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { DisclaimerBanner } from "../components/common/DisclaimerBanner";
import { PageHeader } from "../components/common/PageHeader";
import {
  Button,
  EmptyState,
  ErrorAlert,
  ErrorState,
  LoadingState,
} from "../components/ui";
import { AnalysisReportView } from "../features/results/AnalysisReportView";
import { useAnalysisSession } from "../hooks";
import { deleteAnalysis, getAnalysis, listAnalyses } from "../services";
import type { AnalysisHistoryItem, AnalysisResponse } from "../types";
import {
  formatTimestamp,
  isRequestCanceled,
  normalizeApiError,
  type NormalizedApiError,
} from "../utils";

export function AnalysisResultsPage() {
  const { analysisId } = useParams<{ analysisId?: string }>();
  const navigate = useNavigate();
  const {
    recentResponses,
    latestResponse,
    getCachedAnalysis,
    recordAnalysis,
    removeCachedAnalysis,
  } = useAnalysisSession();

  const [report, setReport] = useState<AnalysisResponse | null>(() =>
    analysisId ? (getCachedAnalysis(analysisId) ?? null) : latestResponse,
  );
  const [recentItems, setRecentItems] = useState<AnalysisHistoryItem[]>([]);
  const [loading, setLoading] = useState(Boolean(analysisId && !report));
  const [refreshing, setRefreshing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const [deleteError, setDeleteError] = useState<NormalizedApiError | null>(
    null,
  );
  const activeAbortRef = useRef<AbortController | null>(null);

  const fetchById = useCallback(
    (
      targetId: string,
      options?: { signal?: AbortSignal; forceRefresh?: boolean },
    ) => {
      const forceRefresh = options?.forceRefresh ?? false;
      if (!forceRefresh) {
        const cached = getCachedAnalysis(targetId);
        if (cached) {
          setReport(cached);
          setLoading(false);
          setError(null);
          return;
        }
      }

      if (forceRefresh) {
        setRefreshing(true);
      } else {
        setReport(null);
        setLoading(true);
      }
      setError(null);
      setDeleteError(null);

      void (async () => {
        try {
          const data = await getAnalysis(targetId, options?.signal);
          if (!options?.signal?.aborted) {
            recordAnalysis(data);
            setReport(data);
            setLoading(false);
            setRefreshing(false);
          }
        } catch (err: unknown) {
          if (!isRequestCanceled(err) && !options?.signal?.aborted) {
            setError(normalizeApiError(err));
            setLoading(false);
            setRefreshing(false);
          }
        }
      })();
    },
    [getCachedAnalysis, recordAnalysis],
  );

  const loadLatestFromHistory = useCallback(
    (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      setDeleteError(null);

      void (async () => {
        try {
          const history = await listAnalyses(
            { page: 1, page_size: 10 },
            signal,
          );
          if (signal?.aborted) {
            return;
          }
          setRecentItems(history.items);
          if (history.items.length > 0) {
            const first = await getAnalysis(
              history.items[0].analysis_id,
              signal,
            );
            if (!signal?.aborted) {
              recordAnalysis(first);
              setReport(first);
            }
          } else {
            setReport(null);
          }
          setLoading(false);
        } catch (err: unknown) {
          if (!isRequestCanceled(err) && !signal?.aborted) {
            setError(normalizeApiError(err));
            setLoading(false);
          }
        }
      })();
    },
    [recordAnalysis],
  );

  useEffect(() => {
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    if (analysisId) {
      fetchById(analysisId, { signal: controller.signal });
    } else if (latestResponse) {
      setReport(latestResponse);
      setLoading(false);
      setError(null);
    } else {
      loadLatestFromHistory(controller.signal);
    }

    return () => controller.abort();
  }, [analysisId, fetchById, latestResponse, loadLatestFromHistory]);

  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      try {
        const history = await listAnalyses(
          { page: 1, page_size: 10 },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setRecentItems(history.items);
        }
      } catch {
        // Ignore background picker refresh errors when viewing a cached report.
      }
    })();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!confirmingDelete) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !deleting) {
        setConfirmingDelete(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [confirmingDelete, deleting]);

  const handleRefresh = () => {
    const targetId = analysisId ?? report?.analysis_id;
    if (targetId) {
      activeAbortRef.current?.abort();
      const controller = new AbortController();
      activeAbortRef.current = controller;
      fetchById(targetId, { signal: controller.signal, forceRefresh: true });
      return;
    }
    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;
    loadLatestFromHistory(controller.signal);
  };

  const handleConfirmDelete = async () => {
    if (!report) {
      return;
    }
    const targetId = report.analysis_id;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteAnalysis(targetId);
      removeCachedAnalysis(targetId);
      setRecentItems((prev) =>
        prev.filter((item) => item.analysis_id !== targetId),
      );
      setConfirmingDelete(false);
      if (analysisId) {
        navigate("/history");
      } else {
        setReport(null);
      }
    } catch (err: unknown) {
      if (!isRequestCanceled(err)) {
        setDeleteError(normalizeApiError(err));
        setConfirmingDelete(false);
      }
    } finally {
      setDeleting(false);
    }
  };

  const pickerOptions = useMemo(() => {
    const map = new Map<string, string>();
    if (report) {
      map.set(
        report.analysis_id,
        `${report.input_type} · ${report.analysis_id.slice(0, 8)}`,
      );
    }
    for (const r of recentResponses) {
      if (!map.has(r.analysis_id)) {
        map.set(
          r.analysis_id,
          `${r.input_type} · ${r.analysis_id.slice(0, 8)}`,
        );
      }
    }
    for (const item of recentItems) {
      map.set(
        item.analysis_id,
        `${item.input_type} · ${
          item.title_or_snippet
            ? item.title_or_snippet.slice(0, 36)
            : item.analysis_id.slice(0, 8)
        }`,
      );
    }
    return Array.from(map.entries());
  }, [recentItems, recentResponses, report]);

  return (
    <div>
      <PageHeader
        title="Analysis results"
        description="Overall assessment and per-module results."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {pickerOptions.length > 0 && (
              <select
                aria-label="Switch saved analysis report"
                value={report?.analysis_id ?? ""}
                onChange={(e) => {
                  if (e.target.value) {
                    navigate(`/results/${encodeURIComponent(e.target.value)}`);
                  }
                }}
                className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-800 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
              >
                {pickerOptions.map(([id, label]) => (
                  <option key={id} value={id}>
                    {label}
                  </option>
                ))}
              </select>
            )}
            {report && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleRefresh}
                  isLoading={refreshing}
                  disabled={deleting}
                  leftIcon={
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  }
                >
                  Refresh
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete report ${report.analysis_id}`}
                  onClick={() => setConfirmingDelete(true)}
                  disabled={refreshing || deleting}
                  leftIcon={
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  }
                >
                  Delete
                </Button>
              </>
            )}
          </div>
        }
      />

      {deleteError && (
        <ErrorAlert
          title="Couldn't delete analysis"
          error={deleteError}
          className="mb-4"
        />
      )}

      {loading && <LoadingState title="Loading analysis results" />}

      {!loading && error && (
        <ErrorState
          title="Couldn't load analysis results"
          error={error}
          onRetry={handleRefresh}
        />
      )}

      {!loading && !error && !report && (
        <EmptyState
          title="No analysis selected"
          description="Run an analysis or open one from History."
          icon={<BarChart3 className="h-5 w-5" aria-hidden="true" />}
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Link
                to="/analyze/text"
                className="inline-flex h-8 items-center rounded-md bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
              >
                Analyze text
              </Link>
              <Link
                to="/analyze/image"
                className="inline-flex h-8 items-center rounded-md border border-slate-300 px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Analyze image
              </Link>
              <Link
                to="/history"
                className="inline-flex h-8 items-center rounded-md border border-slate-300 px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Open history
              </Link>
            </div>
          }
        />
      )}

      {!loading && !error && report && (
        <>
          <DisclaimerBanner className="mb-6 rounded-lg border" />
          <AnalysisReportView response={report} />
        </>
      )}

      {confirmingDelete && report && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
          role="presentation"
        >
          <div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="confirm-report-delete-title"
            aria-describedby="confirm-report-delete-desc"
            className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-lg dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400"
                aria-hidden="true"
              />
              <div className="min-w-0 space-y-2">
                <h4
                  id="confirm-report-delete-title"
                  className="text-sm font-semibold text-slate-900 dark:text-slate-100"
                >
                  Delete analysis report?
                </h4>
                <p
                  id="confirm-report-delete-desc"
                  className="text-xs leading-relaxed text-slate-600 dark:text-slate-400"
                >
                  This will permanently remove report{" "}
                  <span className="font-mono font-medium text-slate-800 dark:text-slate-200">
                    {report.analysis_id}
                  </span>{" "}
                  ({report.input_type} ·{" "}
                  {formatTimestamp(report.completed_at ?? report.created_at)}).
                </p>
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={deleting}
                onClick={() => setConfirmingDelete(false)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                isLoading={deleting}
                onClick={() => void handleConfirmDelete()}
              >
                Confirm delete
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
