import { ArrowRight, Film, Trash2, Upload, X } from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import { Link } from "react-router-dom";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorAlert,
  ProgressBar,
} from "../../components/ui";
import { useAnalysisSession } from "../../hooks";
import { analyzeVideo } from "../../services";
import type { AnalysisResponse } from "../../types";
import {
  MAX_SOURCE_CONTEXT_CHARS,
  MAX_TEXT_CHARS,
  MAX_VIDEO_DURATION_SECONDS,
  MAX_VIDEO_SIZE_BYTES,
  cn,
  formatBytes,
  isRequestCanceled,
  normalizeApiError,
  validateVideoFile,
  type NormalizedApiError,
} from "../../utils";
import { AnalysisReportView } from "../results/AnalysisReportView";

function resolveVideoErrorTitle(err: NormalizedApiError): string {
  if (err.isTimeout) {
    return "Analysis timed out";
  }
  if (err.isNetworkError) {
    return "Cannot reach backend";
  }
  if (err.isValidationError) {
    return "Validation error";
  }
  return "Video analysis failed";
}

export function VideoAnalysisFeature() {
  const { recordAnalysis } = useAnalysisSession();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [durationSeconds, setDurationSeconds] = useState<number | null>(null);
  const [resolution, setResolution] = useState<{
    width: number;
    height: number;
  } | null>(null);
  const [captionText, setCaptionText] = useState("");
  const [sourceContext, setSourceContext] = useState("");
  const [skipCache, setSkipCache] = useState(false);
  const [isDragging, setIsDragging] = useState(false);

  const [validationError, setValidationError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<NormalizedApiError | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<AnalysisResponse | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const applySelectedFile = (candidate: File | null) => {
    setApiError(null);
    setResult(null);
    setUploadProgress(0);
    setDurationSeconds(null);
    setResolution(null);

    if (!candidate) {
      setFile(null);
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
      setPreviewUrl(null);
      return;
    }

    const err = validateVideoFile(candidate, null, captionText, sourceContext);
    if (err) {
      setValidationError(err);
      setFile(null);
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
      setPreviewUrl(null);
      return;
    }

    setValidationError(null);
    setFile(candidate);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setPreviewUrl(URL.createObjectURL(candidate));
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    applySelectedFile(event.target.files?.[0] ?? null);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (submitting) {
      return;
    }
    applySelectedFile(event.dataTransfer.files?.[0] ?? null);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const err = validateVideoFile(
      file,
      durationSeconds,
      captionText,
      sourceContext,
    );
    if (err || !file) {
      setValidationError(err ?? "Select a video file.");
      return;
    }

    setValidationError(null);
    setApiError(null);
    setResult(null);
    setUploadProgress(0);
    setSubmitting(true);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await analyzeVideo(
        {
          file,
          text: captionText.trim() || undefined,
          source_context: sourceContext.trim() || undefined,
          skip_cache: skipCache,
          onUploadProgress: (pct) => setUploadProgress(pct),
        },
        controller.signal,
      );
      if (!controller.signal.aborted) {
        setUploadProgress(100);
        recordAnalysis(response);
        setResult(response);
        setSubmitting(false);
      }
    } catch (errValue: unknown) {
      if (!isRequestCanceled(errValue) && !controller.signal.aborted) {
        setApiError(normalizeApiError(errValue));
        setSubmitting(false);
      }
    }
  };

  const handleRemove = () => {
    applySelectedFile(null);
    setValidationError(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const statusLabel = submitting
    ? uploadProgress < 100
      ? `Uploading video (${uploadProgress}%)`
      : "Analyzing video"
    : apiError
      ? "Processing failed"
      : result
        ? `Completed (${result.status})`
        : file
          ? "Ready to analyze"
          : "Waiting for video";

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Upload video</CardTitle>
            <CardDescription>
              MP4 or WebM clip up to {formatBytes(MAX_VIDEO_SIZE_BYTES)} and{" "}
              {MAX_VIDEO_DURATION_SECONDS} s.
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                if (!submitting) {
                  setIsDragging(true);
                }
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              className={cn(
                "flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition-colors",
                isDragging
                  ? "border-slate-500 bg-slate-100/70 dark:border-slate-400 dark:bg-slate-900/60"
                  : "border-slate-300 bg-slate-50/70 dark:border-slate-700 dark:bg-slate-950/50",
              )}
            >
              <Upload className="h-6 w-6 text-slate-400" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-slate-800 dark:text-slate-200">
                Drag and drop a short video clip here, or choose a file
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                MP4 or WebM · Max {formatBytes(MAX_VIDEO_SIZE_BYTES)} · Max{" "}
                {MAX_VIDEO_DURATION_SECONDS}s
              </p>
              <input
                ref={fileInputRef}
                type="file"
                aria-label="Upload video file"
                accept="video/mp4,video/webm"
                onChange={handleFileChange}
                disabled={submitting}
                className="sr-only"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-4"
                disabled={submitting}
                onClick={() => fileInputRef.current?.click()}
              >
                Select video
              </Button>
            </div>

            {file && previewUrl && (
              <div className="grid gap-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800 lg:grid-cols-[1.2fr_1fr]">
                <video
                  src={previewUrl}
                  controls
                  preload="metadata"
                  aria-label={`Video preview of ${file.name}`}
                  onLoadedMetadata={(e) => {
                    const video = e.currentTarget;
                    const dur = Number.isFinite(video.duration)
                      ? video.duration
                      : null;
                    setDurationSeconds(dur);
                    if (video.videoWidth > 0 && video.videoHeight > 0) {
                      setResolution({
                        width: video.videoWidth,
                        height: video.videoHeight,
                      });
                    }
                    const metaErr = validateVideoFile(
                      file,
                      dur,
                      captionText,
                      sourceContext,
                    );
                    if (metaErr) {
                      setValidationError(metaErr);
                    }
                  }}
                  className="max-h-64 w-full rounded-lg bg-slate-950"
                />

                <div className="flex flex-col justify-between space-y-3 text-xs">
                  <div className="space-y-2">
                    <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      File information
                    </p>
                    <dl className="grid grid-cols-2 gap-2">
                      <div>
                        <dt className="text-slate-500 dark:text-slate-400">
                          File name
                        </dt>
                        <dd className="truncate font-medium text-slate-900 dark:text-slate-100">
                          {file.name}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500 dark:text-slate-400">
                          Format
                        </dt>
                        <dd className="font-medium text-slate-900 dark:text-slate-100">
                          {file.type}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500 dark:text-slate-400">
                          File size
                        </dt>
                        <dd className="tabular-nums font-medium text-slate-900 dark:text-slate-100">
                          {formatBytes(file.size)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500 dark:text-slate-400">
                          Duration
                        </dt>
                        <dd className="tabular-nums font-medium text-slate-900 dark:text-slate-100">
                          {durationSeconds !== null
                            ? `${durationSeconds.toFixed(1)}s`
                            : "—"}
                        </dd>
                      </div>
                      {resolution && (
                        <div>
                          <dt className="text-slate-500 dark:text-slate-400">
                            Resolution
                          </dt>
                          <dd className="tabular-nums font-medium text-slate-900 dark:text-slate-100">
                            {resolution.width} × {resolution.height}
                          </dd>
                        </div>
                      )}
                      <div>
                        <dt className="text-slate-500 dark:text-slate-400">
                          Sampling
                        </dt>
                        <dd className="font-medium text-slate-900 dark:text-slate-100">
                          1 fps (max 30)
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={handleRemove}
                      disabled={submitting}
                      leftIcon={
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      }
                    >
                      Remove video
                    </Button>
                  </div>
                </div>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label
                  htmlFor="video-caption-text"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Accompanying text (optional)
                </label>
                <input
                  id="video-caption-text"
                  type="text"
                  maxLength={MAX_TEXT_CHARS}
                  value={captionText}
                  onChange={(e) => {
                    const nextCaption = e.target.value;
                    setCaptionText(nextCaption);
                    if (validationError) {
                      setValidationError(
                        file
                          ? validateVideoFile(
                              file,
                              durationSeconds,
                              nextCaption,
                              sourceContext,
                            )
                          : null,
                      );
                    }
                  }}
                  disabled={submitting}
                  placeholder="Clip description or claim"
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-400"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="video-source-context"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Source context (optional)
                </label>
                <input
                  id="video-source-context"
                  type="text"
                  maxLength={MAX_SOURCE_CONTEXT_CHARS}
                  value={sourceContext}
                  onChange={(e) => {
                    const nextContext = e.target.value;
                    setSourceContext(nextContext);
                    if (validationError) {
                      setValidationError(
                        file
                          ? validateVideoFile(
                              file,
                              durationSeconds,
                              captionText,
                              nextContext,
                            )
                          : null,
                      );
                    }
                  }}
                  disabled={submitting}
                  placeholder="Channel or upload context"
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-400"
                />
              </div>
            </div>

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

            {validationError && (
              <ErrorAlert title="Invalid video" message={validationError} />
            )}

            {apiError && (
              <ErrorAlert
                title={resolveVideoErrorTitle(apiError)}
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

            <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 dark:border-slate-800 dark:bg-slate-950/50">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-700 dark:text-slate-300">
                  Processing status
                </span>
                <span className="text-slate-600 dark:text-slate-400">
                  {statusLabel}
                </span>
              </div>
              {submitting && (
                <ProgressBar
                  value={uploadProgress}
                  label="Upload & frame pipeline"
                  detail={
                    uploadProgress < 100 ? `${uploadProgress}%` : "Running"
                  }
                  indeterminate={uploadProgress >= 100}
                  className="mt-3"
                />
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <Button
                type="submit"
                variant="primary"
                isLoading={submitting}
                disabled={!file || Boolean(validationError)}
                leftIcon={<Film className="h-4 w-4" aria-hidden="true" />}
              >
                Analyze video
              </Button>
              {submitting && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    abortRef.current?.abort();
                    setSubmitting(false);
                  }}
                  leftIcon={<X className="h-4 w-4" aria-hidden="true" />}
                >
                  Cancel
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      <section aria-labelledby="video-results-heading" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3
            id="video-results-heading"
            className="text-sm font-semibold text-slate-900 dark:text-slate-100"
          >
            Analysis results
          </h3>
          {result && (
            <Link
              to={`/results/${encodeURIComponent(result.analysis_id)}`}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-sky-700 hover:underline dark:text-sky-400"
            >
              Open full results report
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          )}
        </div>

        {!result ? (
          <EmptyState
            title="No video analyzed yet"
            description="Upload an MP4 or WebM clip to see results."
            icon={<Film className="h-5 w-5" aria-hidden="true" />}
          />
        ) : (
          <AnalysisReportView response={result} />
        )}
      </section>
    </div>
  );
}
