import { ArrowRight, Globe, Link2, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorAlert,
  LoadingState,
} from "../../components/ui";
import { useAnalysisSession } from "../../hooks";
import { analyzeUrl } from "../../services";
import type { AnalysisResponse } from "../../types";
import {
  MAX_SOURCE_CONTEXT_CHARS,
  MAX_URL_CHARS,
  isRequestCanceled,
  normalizeApiError,
  validateUrlSubmission,
  type NormalizedApiError,
} from "../../utils";
import { AnalysisReportView } from "../results/AnalysisReportView";

function resolveErrorAlertTitle(
  err: NormalizedApiError,
  fallbackTitle: string,
): string {
  if (err.isTimeout) {
    return "URL analysis timed out";
  }
  if (err.isNetworkError) {
    return "Cannot reach backend";
  }
  if (err.isValidationError) {
    return "Validation error";
  }
  return fallbackTitle;
}

export function UrlAnalysisFeature() {
  const { recordAnalysis } = useAnalysisSession();
  const [url, setUrl] = useState("");
  const [sourceContext, setSourceContext] = useState("");
  const [skipCache, setSkipCache] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<NormalizedApiError | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const validation = validateUrlSubmission(url, sourceContext);
    if (validation) {
      setValidationError(validation);
      return;
    }

    setValidationError(null);
    setApiError(null);
    setResult(null);
    setSubmitting(true);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await analyzeUrl(
        {
          url: url.trim(),
          source_context: sourceContext.trim() || null,
          skip_cache: skipCache,
        },
        controller.signal,
      );
      if (!controller.signal.aborted) {
        recordAnalysis(response);
        setResult(response);
        setSubmitting(false);
      }
    } catch (err: unknown) {
      if (!isRequestCanceled(err) && !controller.signal.aborted) {
        setApiError(normalizeApiError(err));
        setSubmitting(false);
      }
    }
  };

  const handleCancel = () => {
    abortRef.current?.abort();
    setSubmitting(false);
  };

  const handleClear = () => {
    setUrl("");
    setSourceContext("");
    setValidationError(null);
    setApiError(null);
    setResult(null);
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Analyze webpage URL</CardTitle>
            <CardDescription>
              Fetches public HTTP/HTTPS HTML articles, inspects extracted prose
              and embedded images, and queries external verification evidence.
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="url-analysis-input"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Article or webpage URL
              </label>
              <div className="relative">
                <Link2
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  id="url-analysis-input"
                  aria-label="Article or webpage URL"
                  type="url"
                  maxLength={MAX_URL_CHARS}
                  value={url}
                  onChange={(e) => {
                    setUrl(e.target.value);
                    if (validationError) {
                      setValidationError(null);
                    }
                  }}
                  disabled={submitting}
                  placeholder="https://example.com/news/article"
                  className="h-10 w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none disabled:opacity-60 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-400"
                />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Accepts public http:// or https:// HTML articles up to 2 MB.
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label
                  htmlFor="url-source-context"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Source context (optional)
                </label>
                <input
                  id="url-source-context"
                  type="text"
                  maxLength={MAX_SOURCE_CONTEXT_CHARS}
                  value={sourceContext}
                  onChange={(e) => setSourceContext(e.target.value)}
                  disabled={submitting}
                  placeholder="Shared via social feed, wire outlet, or note"
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-400"
                />
              </div>

              <div className="flex items-end pb-1.5">
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={skipCache}
                    onChange={(e) => setSkipCache(e.target.checked)}
                    disabled={submitting}
                    className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-500 dark:border-slate-700 dark:text-slate-100"
                  />
                  Re-fetch even if analyzed before
                </label>
              </div>
            </div>

            {validationError && (
              <ErrorAlert title="Check input" message={validationError} />
            )}

            {apiError && (
              <ErrorAlert
                title={resolveErrorAlertTitle(apiError, "URL analysis failed")}
                error={apiError}
                onRetry={
                  apiError.retryable
                    ? () =>
                        void handleSubmit({
                          preventDefault: () => {},
                        } as FormEvent)
                    : undefined
                }
              />
            )}

            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <Button
                type="submit"
                variant="primary"
                isLoading={submitting}
                leftIcon={<Globe className="h-4 w-4" aria-hidden="true" />}
              >
                Analyze URL
              </Button>

              {submitting ? (
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleCancel}
                  leftIcon={<X className="h-4 w-4" aria-hidden="true" />}
                >
                  Cancel
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="ghost"
                  onClick={handleClear}
                  disabled={!url && !sourceContext && !result}
                >
                  Clear
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      {submitting && (
        <LoadingState
          title="Fetching and analyzing URL"
          description="Extracting article text and images, running AI models, and checking verification sources."
        />
      )}

      {!submitting && result && (
        <section aria-labelledby="url-results-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h3
                id="url-results-heading"
                className="text-sm font-semibold text-slate-900 dark:text-slate-100"
              >
                Analysis results
              </h3>
              {result.status === "partial" && (
                <Badge variant="warning">Partial</Badge>
              )}
            </div>
            <Link
              to={`/results/${encodeURIComponent(result.analysis_id)}`}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-sky-700 hover:underline dark:text-sky-400"
            >
              Open full results report
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
          <AnalysisReportView response={result} />
        </section>
      )}
    </div>
  );
}
