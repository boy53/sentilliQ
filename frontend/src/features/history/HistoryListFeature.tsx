import {
  AlertTriangle,
  Clock,
  MapPin,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Button,
  Card,
  CardSkeleton,
  EmptyState,
  ErrorAlert,
  ErrorState,
  RiskSpectrumBar,
  RiskTierBadge,
} from "../../components/ui";
import { useAnalysisSession } from "../../hooks";
import { deleteAnalysis, listAnalyses } from "../../services";
import type {
  AnalysisHistory,
  AnalysisHistoryItem,
  AnalysisStatus,
  InputType,
  RiskTier,
} from "../../types";
import {
  deriveHistoryAssessmentLabel,
  formatScorePercent,
  formatTimestamp,
  isRequestCanceled,
  normalizeApiError,
  type NormalizedApiError,
} from "../../utils";

function buildPageWindow(currentPage: number, totalPages: number): number[] {
  if (totalPages <= 5) {
    return Array.from({ length: totalPages }, (_, idx) => idx + 1);
  }
  let start = Math.max(1, currentPage - 2);
  const end = Math.min(totalPages, start + 4);
  if (end - start < 4) {
    start = Math.max(1, end - 4);
  }
  return Array.from({ length: end - start + 1 }, (_, idx) => start + idx);
}

export function HistoryListFeature() {
  const { removeCachedAnalysis } = useAnalysisSession();
  const [history, setHistory] = useState<AnalysisHistory | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const [deleteError, setDeleteError] = useState<NormalizedApiError | null>(
    null,
  );
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [pendingDeleteItem, setPendingDeleteItem] =
    useState<AnalysisHistoryItem | null>(null);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(12);
  const [inputType, setInputType] = useState<InputType | "">("");
  const [statusFilter, setStatusFilter] = useState<AnalysisStatus | "">("");
  const [riskTier, setRiskTier] = useState<RiskTier | "">("");
  const [search, setSearch] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const loadHistory = useCallback(() => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    void (async () => {
      try {
        const result = await listAnalyses(
          {
            page,
            page_size: pageSize,
            input_type: inputType || undefined,
            status: statusFilter || undefined,
            risk_tier: riskTier || undefined,
            search: search.trim() || undefined,
          },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          if (
            result.items.length === 0 &&
            result.total > 0 &&
            result.total_pages > 0 &&
            page > result.total_pages
          ) {
            setPage(Math.max(1, result.total_pages));
            return;
          }
          setHistory(result);
          setLoading(false);
        }
      } catch (err: unknown) {
        if (!isRequestCanceled(err) && !controller.signal.aborted) {
          setError(normalizeApiError(err));
          setLoading(false);
        }
      }
    })();
  }, [inputType, page, pageSize, riskTier, search, statusFilter]);

  useEffect(() => {
    loadHistory();
    return () => {
      abortRef.current?.abort();
    };
  }, [loadHistory]);

  useEffect(() => {
    if (!pendingDeleteItem) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && deletingId === null) {
        setPendingDeleteItem(null);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [deletingId, pendingDeleteItem]);

  const handleConfirmDelete = async () => {
    if (!pendingDeleteItem) {
      return;
    }
    const analysisId = pendingDeleteItem.analysis_id;
    setDeletingId(analysisId);
    setDeleteError(null);
    try {
      await deleteAnalysis(analysisId);
      removeCachedAnalysis(analysisId);
      setPendingDeleteItem(null);
      loadHistory();
    } catch (err: unknown) {
      if (!isRequestCanceled(err)) {
        setDeleteError(normalizeApiError(err));
        setPendingDeleteItem(null);
      }
    } finally {
      setDeletingId(null);
    }
  };

  const hasActiveFilters =
    Boolean(inputType) ||
    Boolean(statusFilter) ||
    Boolean(riskTier) ||
    search.trim().length > 0;

  const handleResetFilters = () => {
    setPage(1);
    setInputType("");
    setStatusFilter("");
    setRiskTier("");
    setSearch("");
  };

  const pageWindow = useMemo(
    () => (history ? buildPageWindow(history.page, history.total_pages) : []),
    [history],
  );

  const rangeStart =
    history && history.total > 0
      ? (history.page - 1) * history.page_size + 1
      : 0;
  const rangeEnd =
    history && history.total > 0 ? rangeStart + history.items.length - 1 : 0;

  return (
    <section aria-labelledby="history-ledger-heading" className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative min-w-[200px] flex-1">
          <span className="sr-only">Search analyses</span>
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            maxLength={200}
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search"
            className="h-9 w-full rounded-md border border-slate-200 bg-white pl-8 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
          />
        </label>

        <select
          aria-label="Filter by input type"
          value={inputType}
          onChange={(e) => {
            setPage(1);
            setInputType(e.target.value as InputType | "");
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-700 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:focus:border-slate-400"
        >
          <option value="">All types</option>
          <option value="text">Text</option>
          <option value="url">URL</option>
          <option value="image">Image</option>
          <option value="meme">Meme</option>
          <option value="screenshot">Screenshot</option>
          <option value="video">Video</option>
        </select>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setPage(1);
            setStatusFilter(e.target.value as AnalysisStatus | "");
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-700 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:focus:border-slate-400"
        >
          <option value="">All statuses</option>
          <option value="completed">Completed</option>
          <option value="partial">Partial</option>
          <option value="processing">Processing</option>
          <option value="queued">Queued</option>
          <option value="failed">Failed</option>
        </select>

        <select
          aria-label="Filter by risk level"
          value={riskTier}
          onChange={(e) => {
            setPage(1);
            setRiskTier(e.target.value as RiskTier | "");
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-700 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:focus:border-slate-400"
        >
          <option value="">All risk levels</option>
          <option value="low">Low</option>
          <option value="moderate">Moderate</option>
          <option value="high">High</option>
          <option value="inconclusive">Inconclusive</option>
        </select>

        <select
          aria-label="Items per page"
          value={String(pageSize)}
          onChange={(e) => {
            setPage(1);
            setPageSize(Number(e.target.value));
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-700 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:focus:border-slate-400"
        >
          <option value="12">12 / page</option>
          <option value="24">24 / page</option>
          <option value="48">48 / page</option>
        </select>

        {hasActiveFilters && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={handleResetFilters}
            leftIcon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Clear filters
          </Button>
        )}

        <Button
          variant="ghost"
          size="sm"
          onClick={loadHistory}
          isLoading={loading}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          Refresh
        </Button>
      </div>

      <h3 id="history-ledger-heading" className="sr-only">
        Stored analyses
      </h3>

      {deleteError && (
        <ErrorAlert title="Couldn't delete analysis" error={deleteError} />
      )}

      {loading && (
        <div className="grid gap-4 md:grid-cols-2" aria-label="Loading history">
          <CardSkeleton lines={3} />
          <CardSkeleton lines={3} />
        </div>
      )}

      {!loading && error && (
        <ErrorState
          title="Couldn't load history"
          error={error}
          onRetry={loadHistory}
        />
      )}

      {!loading && !error && history && history.items.length === 0 && (
        <EmptyState
          title={hasActiveFilters ? "No matching analyses" : "No analyses yet"}
          description={
            hasActiveFilters
              ? "No analyses match your current filters."
              : "Analyses you run will show up here."
          }
          icon={<Clock className="h-5 w-5" aria-hidden="true" />}
          action={
            hasActiveFilters ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleResetFilters}
              >
                Clear filters
              </Button>
            ) : undefined
          }
        />
      )}

      {!loading && !error && history && history.items.length > 0 && (
        <div className="space-y-4">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Showing {rangeStart}–{rangeEnd} of {history.total}{" "}
            {history.total === 1 ? "analysis" : "analyses"}
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {history.items.map((item) => {
              const assessment = deriveHistoryAssessmentLabel(
                item.risk_tier,
                item.status,
              );
              const credibilityScore =
                item.overall_risk_score !== null
                  ? Math.max(0, Math.min(1, 1 - item.overall_risk_score))
                  : null;

              return (
                <Card key={item.analysis_id} variant="interactive">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline" className="capitalize">
                        {item.input_type}
                      </Badge>
                      <Badge variant="outline" className="capitalize">
                        {item.status}
                      </Badge>
                    </div>
                    <RiskTierBadge tier={item.risk_tier} />
                  </div>

                  <Link
                    to={`/results/${encodeURIComponent(item.analysis_id)}`}
                    className="mt-3 line-clamp-2 block text-sm font-medium text-slate-900 hover:text-sky-700 dark:text-slate-100 dark:hover:text-sky-400"
                  >
                    {item.title_or_snippet || "Untitled"}
                  </Link>

                  <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
                    Assessment:{" "}
                    <span className="font-medium text-slate-900 dark:text-slate-100">
                      {assessment}
                    </span>{" "}
                    · Credibility{" "}
                    <span className="tabular-nums font-medium">
                      {credibilityScore !== null
                        ? formatScorePercent(credibilityScore)
                        : "Unavailable"}
                    </span>
                  </p>

                  <RiskSpectrumBar
                    score={item.overall_risk_score}
                    riskTier={item.risk_tier}
                    label="Risk score"
                    className="mt-3"
                  />

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                    <span className="tabular-nums">
                      Confidence {formatScorePercent(item.confidence)} ·{" "}
                      {item.location_count} places ·{" "}
                      <time dateTime={item.created_at}>
                        {formatTimestamp(item.created_at)}
                      </time>
                    </span>

                    <div className="flex items-center gap-3">
                      {item.location_count > 0 && (
                        <Link
                          to={`/map?analysisId=${encodeURIComponent(item.analysis_id)}`}
                          className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-sky-700 dark:text-slate-300 dark:hover:text-sky-400"
                        >
                          <MapPin className="h-3 w-3" aria-hidden="true" />
                          Map
                        </Link>
                      )}
                      <Link
                        to={`/results/${encodeURIComponent(item.analysis_id)}`}
                        className="font-medium text-sky-700 hover:underline dark:text-sky-400"
                      >
                        View report
                      </Link>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete analysis ${item.analysis_id}`}
                        disabled={deletingId !== null}
                        onClick={() => setPendingDeleteItem(item)}
                        leftIcon={
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        }
                      >
                        Delete
                      </Button>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          {history.total_pages > 1 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <span>
                Page {history.page} of {history.total_pages}
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={history.page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                {pageWindow.map((pageNum) => (
                  <Button
                    key={pageNum}
                    variant={pageNum === history.page ? "primary" : "outline"}
                    size="sm"
                    aria-label={`Page ${pageNum}`}
                    aria-current={pageNum === history.page ? "page" : undefined}
                    onClick={() => setPage(pageNum)}
                  >
                    {pageNum}
                  </Button>
                ))}
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!history.has_next}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      {pendingDeleteItem && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
          role="presentation"
        >
          <div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="confirm-delete-dialog-title"
            aria-describedby="confirm-delete-dialog-desc"
            className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-lg dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400"
                aria-hidden="true"
              />
              <div className="min-w-0 space-y-2">
                <h4
                  id="confirm-delete-dialog-title"
                  className="text-sm font-semibold text-slate-900 dark:text-slate-100"
                >
                  Delete analysis record?
                </h4>
                <p
                  id="confirm-delete-dialog-desc"
                  className="text-xs leading-relaxed text-slate-600 dark:text-slate-400"
                >
                  This permanently deletes the report and extracted locations
                  for{" "}
                  <span className="font-medium text-slate-800 dark:text-slate-200">
                    {pendingDeleteItem.title_or_snippet ||
                      pendingDeleteItem.analysis_id}
                  </span>{" "}
                  ({pendingDeleteItem.input_type} ·{" "}
                  {formatTimestamp(pendingDeleteItem.created_at)}).
                </p>
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={deletingId !== null}
                onClick={() => setPendingDeleteItem(null)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                isLoading={deletingId === pendingDeleteItem.analysis_id}
                onClick={() => void handleConfirmDelete()}
              >
                Confirm delete
              </Button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
