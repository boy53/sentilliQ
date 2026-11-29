import {
  ArrowRight,
  Image as ImageIcon,
  Trash2,
  Upload,
  X,
} from "lucide-react";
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
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorAlert,
  ProgressBar,
  RiskSpectrumBar,
  RiskTierBadge,
} from "../../components/ui";
import { useAnalysisSession } from "../../hooks";
import { analyzeImage } from "../../services";
import type { AnalysisResponse, ImageInputSubtype } from "../../types";
import {
  MAX_IMAGE_SIZE_BYTES,
  MAX_SOURCE_CONTEXT_CHARS,
  MAX_TEXT_CHARS,
  cn,
  formatAssessmentLabel,
  formatBytes,
  formatScorePercent,
  isRequestCanceled,
  normalizeApiError,
  validateImageFile,
  type NormalizedApiError,
} from "../../utils";

function resolveImageErrorTitle(err: NormalizedApiError): string {
  if (err.isTimeout) {
    return "Analysis timed out";
  }
  if (err.isNetworkError) {
    return "Cannot reach backend";
  }
  if (err.isValidationError) {
    return "Validation error";
  }
  return "Image analysis failed";
}

export function ImageAnalysisFeature() {
  const { recordAnalysis } = useAnalysisSession();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dimensions, setDimensions] = useState<{
    width: number;
    height: number;
  } | null>(null);
  const [inputType, setInputType] = useState<ImageInputSubtype>("image");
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
    setDimensions(null);

    if (!candidate) {
      setFile(null);
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
      setPreviewUrl(null);
      return;
    }

    const err = validateImageFile(candidate, captionText, sourceContext);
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
    const selected = event.target.files?.[0] ?? null;
    applySelectedFile(selected);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (submitting) {
      return;
    }
    const dropped = event.dataTransfer.files?.[0] ?? null;
    applySelectedFile(dropped);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const err = validateImageFile(file, captionText, sourceContext, dimensions);
    if (err || !file) {
      setValidationError(err ?? "Select an image file.");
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
      const response = await analyzeImage(
        {
          file,
          input_type: inputType,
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

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Upload image</CardTitle>
            <CardDescription>
              JPEG, PNG, or WebP up to {formatBytes(MAX_IMAGE_SIZE_BYTES)}.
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
                  ? "border-indigo-500 bg-indigo-50/40 dark:bg-indigo-950/20"
                  : "border-slate-300 bg-slate-50/70 dark:border-slate-700 dark:bg-slate-950/50",
              )}
            >
              <Upload className="h-6 w-6 text-slate-400" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-slate-800 dark:text-slate-200">
                Drag and drop an image here, or choose a file
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                JPEG, PNG, or WebP · Max {formatBytes(MAX_IMAGE_SIZE_BYTES)}
              </p>
              <input
                ref={fileInputRef}
                type="file"
                aria-label="Upload image file"
                accept="image/jpeg,image/png,image/webp"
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
                Select image
              </Button>
            </div>

            {file && previewUrl && (
              <div className="flex flex-col gap-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800 sm:flex-row sm:items-center">
                <img
                  src={previewUrl}
                  alt={`Preview of ${file.name}`}
                  onLoad={(e) => {
                    const img = e.currentTarget;
                    if (img.naturalWidth > 0 && img.naturalHeight > 0) {
                      const nextDimensions = {
                        width: img.naturalWidth,
                        height: img.naturalHeight,
                      };
                      setDimensions(nextDimensions);
                      const dimErr = validateImageFile(
                        file,
                        captionText,
                        sourceContext,
                        nextDimensions,
                      );
                      if (dimErr) {
                        setValidationError(dimErr);
                      }
                    }
                  }}
                  className="h-32 w-full rounded-lg border border-slate-200 object-contain bg-slate-100 dark:border-slate-800 dark:bg-slate-950 sm:w-44"
                />
                <div className="min-w-0 flex-1 space-y-1 text-xs">
                  <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                    {file.name}
                  </p>
                  <p className="text-slate-500 dark:text-slate-400">
                    {file.type} · {formatBytes(file.size)}
                    {dimensions
                      ? ` · ${dimensions.width} × ${dimensions.height} px`
                      : ""}
                  </p>
                  <div className="pt-2">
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
                      Remove file
                    </Button>
                  </div>
                </div>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="image-subtype"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Content type
                </label>
                <select
                  id="image-subtype"
                  value={inputType}
                  onChange={(e) =>
                    setInputType(e.target.value as ImageInputSubtype)
                  }
                  disabled={submitting}
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100"
                >
                  <option value="image">Photograph / image</option>
                  <option value="meme">Meme</option>
                  <option value="screenshot">Screenshot</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="image-caption-text"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Accompanying text (optional)
                </label>
                <input
                  id="image-caption-text"
                  type="text"
                  maxLength={MAX_TEXT_CHARS}
                  value={captionText}
                  onChange={(e) => {
                    const nextCaption = e.target.value;
                    setCaptionText(nextCaption);
                    if (validationError) {
                      setValidationError(
                        file
                          ? validateImageFile(
                              file,
                              nextCaption,
                              sourceContext,
                              dimensions,
                            )
                          : null,
                      );
                    }
                  }}
                  disabled={submitting}
                  placeholder="Post caption or claim"
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100"
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="image-source-context"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Source context (optional)
                </label>
                <input
                  id="image-source-context"
                  type="text"
                  maxLength={MAX_SOURCE_CONTEXT_CHARS}
                  value={sourceContext}
                  onChange={(e) => {
                    const nextContext = e.target.value;
                    setSourceContext(nextContext);
                    if (validationError) {
                      setValidationError(
                        file
                          ? validateImageFile(
                              file,
                              captionText,
                              nextContext,
                              dimensions,
                            )
                          : null,
                      );
                    }
                  }}
                  disabled={submitting}
                  placeholder="Where the image appeared"
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100"
                />
              </div>
            </div>

            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={skipCache}
                onChange={(e) => setSkipCache(e.target.checked)}
                disabled={submitting}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Re-run even if analyzed before
            </label>

            {validationError && (
              <ErrorAlert title="Invalid image" message={validationError} />
            )}

            {apiError && (
              <ErrorAlert
                title={resolveImageErrorTitle(apiError)}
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

            {submitting && (
              <ProgressBar
                value={uploadProgress}
                label={
                  uploadProgress < 100 ? "Uploading image" : "Analyzing image"
                }
                detail={
                  uploadProgress < 100 ? `${uploadProgress}%` : "Processing"
                }
                indeterminate={uploadProgress >= 100}
              />
            )}

            <div className="flex flex-wrap items-center gap-2.5">
              <Button
                type="submit"
                variant="primary"
                isLoading={submitting}
                disabled={!file || Boolean(validationError)}
                leftIcon={<ImageIcon className="h-4 w-4" aria-hidden="true" />}
              >
                Analyze image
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

      {!submitting && result && (
        <Card>
          <CardHeader>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>
                  {formatAssessmentLabel(result.final_result?.assessment_label)}
                </CardTitle>
                {result.status === "partial" && (
                  <Badge variant="warning">Partial</Badge>
                )}
              </div>
              <CardDescription>
                Status: {result.status} · Confidence{" "}
                {formatScorePercent(result.final_result?.confidence ?? null)}
              </CardDescription>
            </div>
            <RiskTierBadge tier={result.final_result?.risk_tier ?? null} />
          </CardHeader>
          <CardContent className="space-y-4">
            <RiskSpectrumBar
              score={result.final_result?.overall_risk_score ?? null}
              riskTier={result.final_result?.risk_tier ?? null}
              label="Combined risk score"
            />
            {result.status === "partial" && result.final_result && (
              <p className="rounded-md border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200">
                Partial result — Evaluated:{" "}
                {result.final_result.evaluated_modalities.length > 0
                  ? result.final_result.evaluated_modalities.join(", ")
                  : "none"}{" "}
                · Excluded:{" "}
                {result.final_result.unavailable_modalities.length > 0
                  ? result.final_result.unavailable_modalities.join(", ")
                  : "none"}
              </p>
            )}
            {result.final_result?.summary && (
              <p className="text-sm text-slate-600 dark:text-slate-300">
                {result.final_result.summary}
              </p>
            )}
            <div>
              <Link
                to={`/results/${encodeURIComponent(result.analysis_id)}`}
                className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:underline dark:text-indigo-400"
              >
                Open full results report
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
