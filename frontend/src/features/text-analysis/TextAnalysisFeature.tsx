import { ArrowRight, FileText, X } from "lucide-react";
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
import { analyzeText } from "../../services";
import type { AnalysisResponse } from "../../types";
import {
  MAX_SOURCE_CONTEXT_CHARS,
  MAX_TEXT_CHARS,
  MIN_NLP_ALPHA_TOKENS,
  MIN_TEXT_CHARS,
  countAlphabeticTokens,
  isRequestCanceled,
  normalizeApiError,
  validateTextSubmission,
  type NormalizedApiError,
} from "../../utils";
import { AnalysisReportView } from "../results/AnalysisReportView";

function resolveErrorAlertTitle(
  err: NormalizedApiError,
  fallbackTitle: string,
): string {
  if (err.isTimeout) {
    return "Analysis timed out";
  }
  if (err.isNetworkError) {
    return "Cannot reach backend";
  }
  if (err.isValidationError) {
    return "Validation error";
  }
  return fallbackTitle;
}

export function TextAnalysisFeature() {
  const { recordAnalysis } = useAnalysisSession();
  const [text, setText] = useState("");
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

  const trimmedLength = text.trim().length;
  const wordCount = countAlphabeticTokens(text);
  const isOverLimit = trimmedLength > MAX_TEXT_CHARS;
  const isBelowMinimum =
    trimmedLength > 0 &&
    (trimmedLength < MIN_TEXT_CHARS || wordCount < MIN_NLP_ALPHA_TOKENS);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const validation = validateTextSubmission(text, sourceContext);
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
      const response = await analyzeText(
        {
          text: text.trim(),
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
    setText("");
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
            <CardTitle>Submit text</CardTitle>
            <CardDescription>
              English text with at least {MIN_TEXT_CHARS} characters and{" "}
              {MIN_NLP_ALPHA_TOKENS} alphabetic words (max{" "}
              {MAX_TEXT_CHARS.toLocaleString()} characters).
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="text-analysis-input"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Claim or article text
              </label>
              <textarea
                id="text-analysis-input"
                aria-label="Claim or article text"
                value={text}
                onChange={(e) => {
                  setText(e.target.value);
                  if (validationError) {
                    setValidationError(null);
                  }
                }}
                rows={9}
                disabled={submitting}
                placeholder="Paste text here"
                className="w-full rounded-lg border border-slate-200 bg-white p-3.5 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none disabled:opacity-60 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-400"
              />
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span
                  className={
                    isOverLimit || isBelowMinimum
                      ? "text-amber-600 dark:text-amber-400"
                      : "text-slate-500 dark:text-slate-400"
                  }
                >
                  {trimmedLength.toLocaleString()} /{" "}
                  {MAX_TEXT_CHARS.toLocaleString()} characters · min{" "}
                  {MIN_TEXT_CHARS}
                </span>
                <span className="tabular-nums text-slate-500 dark:text-slate-400">
                  {wordCount} {wordCount === 1 ? "word" : "words"} · min{" "}
                  {MIN_NLP_ALPHA_TOKENS}
                </span>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label
                  htmlFor="text-source-context"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Source context (optional)
                </label>
                <input
                  id="text-source-context"
                  type="text"
                  maxLength={MAX_SOURCE_CONTEXT_CHARS}
                  value={sourceContext}
                  onChange={(e) => setSourceContext(e.target.value)}
                  disabled={submitting}
                  placeholder="Publication, URL, or context note"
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
                  Re-run even if analyzed before
                </label>
              </div>
            </div>

            {validationError && (
              <ErrorAlert title="Check input" message={validationError} />
            )}

            {apiError && (
              <ErrorAlert
                title={resolveErrorAlertTitle(apiError, "Text analysis failed")}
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
                leftIcon={<FileText className="h-4 w-4" aria-hidden="true" />}
              >
                Analyze text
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
                  disabled={!text && !sourceContext && !result}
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
          title="Analyzing text"
          description="This usually takes a few seconds."
        />
      )}

      {!submitting && result && (
        <section aria-labelledby="text-results-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h3
                id="text-results-heading"
                className="text-sm font-semibold text-slate-900 dark:text-slate-100"
              >
                Analysis results
              </h3>
              {result.status === "partial" && (
                <Badge variant="warning">Partial</Badge>
              )}
              {result.status === "partial" && (
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Partial result
                </span>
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
