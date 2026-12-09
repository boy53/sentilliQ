import { FileText, X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, ErrorAlert, LoadingState } from "../../components/ui";
import { useAnalysisSession } from "../../hooks";
import { analyzeText, verifyFact } from "../../services";
import type { AnalysisResponse, FactVerifyResponse } from "../../types";
import {
  MAX_CLAIM_CHARS,
  MAX_CLAIM_CONTEXT_CHARS,
  MAX_SOURCE_CONTEXT_CHARS,
  MAX_TEXT_CHARS,
  MIN_CLAIM_CHARS,
  MIN_CLAIM_WORDS,
  countAlphabeticTokens,
  isRequestCanceled,
  needsClaimVerification,
  normalizeApiError,
  validateTextSubmission,
  type NormalizedApiError,
} from "../../utils";
import {
  AnalysisComposer,
  AnalysisOptions,
} from "../analysis/AnalysisComposer";
import { InlineAnalysisReport } from "../analysis/InlineAnalysisReport";
import { ClaimVerificationReport } from "./ClaimVerificationReport";

type TextResult =
  | { kind: "analysis"; response: AnalysisResponse }
  | { kind: "claim"; response: FactVerifyResponse };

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
  const [result, setResult] = useState<TextResult | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const trimmedText = text.trim();
  const trimmedLength = trimmedText.length;
  const wordCount = countAlphabeticTokens(trimmedText);
  const shortClaim = needsClaimVerification(trimmedLength, wordCount);
  const maxLength =
    shortClaim && trimmedLength > 0 ? MAX_CLAIM_CHARS : MAX_TEXT_CHARS;
  const isOverLimit = trimmedLength > maxLength;
  const isBelowMinimum =
    trimmedLength > 0 &&
    (trimmedLength < MIN_CLAIM_CHARS || wordCount < MIN_CLAIM_WORDS);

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
      const context = sourceContext.trim() || null;
      if (shortClaim) {
        const response = await verifyFact(
          { claim: trimmedText, title: context, skip_cache: skipCache },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          if (response.analysis) {
            recordAnalysis(response.analysis);
          }
          setResult({ kind: "claim", response });
        }
      } else {
        const response = await analyzeText(
          { text: trimmedText, source_context: context, skip_cache: skipCache },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          recordAnalysis(response);
          setResult({ kind: "analysis", response });
        }
      }
      if (!controller.signal.aborted) {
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
      <AnalysisComposer onSubmit={(event) => void handleSubmit(event)}>
        <div className="space-y-1.5">
          <label
            htmlFor="text-analysis-input"
            className="block text-xs font-medium text-ink-secondary"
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
            rows={5}
            disabled={submitting}
            placeholder="Paste a claim or article excerpt"
            className="w-full rounded-lg border border-border-subtle bg-canvas p-3.5 text-sm leading-relaxed text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none disabled:opacity-60"
          />
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span
              className={
                isOverLimit || isBelowMinimum
                  ? "font-mono tabular-nums text-amber-600 dark:text-amber-400"
                  : "font-mono tabular-nums text-ink-muted"
              }
            >
              {trimmedLength.toLocaleString()} / {maxLength.toLocaleString()}{" "}
              characters · min {MIN_CLAIM_CHARS}
            </span>
            <span className="font-mono tabular-nums text-ink-muted">
              {wordCount} {wordCount === 1 ? "word" : "words"} · min{" "}
              {MIN_CLAIM_WORDS}
            </span>
          </div>
        </div>

        <AnalysisOptions>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label
                htmlFor="text-source-context"
                className="block text-xs font-medium text-ink-secondary"
              >
                Source context (optional)
              </label>
              <input
                id="text-source-context"
                type="text"
                maxLength={
                  shortClaim && trimmedLength > 0
                    ? MAX_CLAIM_CONTEXT_CHARS
                    : MAX_SOURCE_CONTEXT_CHARS
                }
                value={sourceContext}
                onChange={(e) => setSourceContext(e.target.value)}
                disabled={submitting}
                placeholder="Publication, URL, or context note"
                className="h-9 w-full rounded-md border border-border-subtle bg-canvas px-3 text-sm text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </div>

            <div className="flex items-end pb-1.5">
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  checked={skipCache}
                  onChange={(e) => setSkipCache(e.target.checked)}
                  disabled={submitting}
                  className="h-4 w-4 rounded border-border-subtle accent-accent"
                />
                Re-run even if analyzed before
              </label>
            </div>
          </div>
        </AnalysisOptions>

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

        <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-border-subtle pt-4">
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
          <Button
            type="submit"
            variant="primary"
            isLoading={submitting}
            leftIcon={<FileText className="h-4 w-4" aria-hidden="true" />}
          >
            Analyze text
          </Button>
        </div>
      </AnalysisComposer>

      {submitting && (
        <LoadingState
          title={shortClaim ? "Checking cited evidence" : "Analyzing text"}
          description="This usually takes a few seconds."
        />
      )}

      {!submitting && result?.kind === "claim" && (
        <ClaimVerificationReport result={result.response} />
      )}
      {!submitting && result?.kind === "analysis" && (
        <InlineAnalysisReport response={result.response} />
      )}
    </div>
  );
}
