import { AlertTriangle, Check, Copy, MapPin } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ModelMetadataLine,
  ModelOriginBadge,
} from "../../components/common/ModelOriginBadge";
import {
  BaseMapViewport,
  type MapAnalysisContext,
} from "../../components/map/BaseMapViewport";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ConfidenceGauge,
  ErrorAlert,
  ModalityWeightBar,
  ModuleConfidenceBar,
  RiskSpectrumBar,
  RiskTierBadge,
  type ModalityWeightSegment,
} from "../../components/ui";
import { API_BASE_URL } from "../../services/http";
import { getSelectedWorkspace } from "../../services/workspaceSelection";
import {
  DEFAULT_AI_DISCLAIMER,
  type AnalysisResponse,
  type AnalysisStatus,
  type EvidenceSource,
  type FusionResult,
  type GeocoderProvider,
  type ModalityName,
  type ModelMetadata,
  type ModuleStatus,
  type NLPVerdict,
  type ResolvedLocation,
  type VisionResult,
} from "../../types";
import {
  deriveHistoryAssessmentLabel,
  formatAssessmentLabel,
  formatLatency,
  formatModuleStatus,
  formatScorePercent,
  formatTimestamp,
  isValidCoordinatePair,
} from "../../utils";
import { VerificationEvidenceSection } from "./VerificationEvidenceSection";

const SAFE_ELA_ARTIFACT_URL_RE = /^\/media\/ela\/[0-9a-fA-F-]+\.png$/;

function getSafeElaArtifactUrl(
  rawUrl: string | null | undefined,
): string | null {
  if (!rawUrl) {
    return null;
  }
  const trimmed = rawUrl.trim();
  if (!SAFE_ELA_ARTIFACT_URL_RE.test(trimmed)) return null;
  const origin = /^https?:\/\//i.test(API_BASE_URL)
    ? new URL(API_BASE_URL).origin
    : "";
  const workspace = getSelectedWorkspace();
  return `${origin}${trimmed}${workspace ? `?workspace=${encodeURIComponent(workspace)}` : ""}`;
}

const NLP_VERDICT_LABELS: Record<NLPVerdict, string> = {
  potentially_reliable: "Potentially reliable",
  potentially_fake: "Potentially misleading",
  uncertain: "Uncertain",
  insufficient_information: "Insufficient information",
};

const MODALITY_LABELS: Record<ModalityName, string> = {
  nlp: "NLP",
  verification: "External evidence",
  vision: "Vision",
  ocr: "OCR",
  geolocation: "Geolocation",
  cross_modal: "Cross-modal",
};

const WEIGHT_TONES: Record<ModalityName, ModalityWeightSegment["tone"]> = {
  verification: "cobalt",
  nlp: "teal",
  vision: "sky",
  ocr: "amber",
  geolocation: "emerald",
  cross_modal: "slate",
};

const GEO_PROVIDER_LABELS: Record<GeocoderProvider, string> = {
  nominatim: "OpenStreetMap Nominatim",
  geonamescache: "GeoNamesCache (offline)",
  postgres_cache: "Geocoder DB cache",
  exif_metadata: "Pillow EXIF GPS",
  unresolved: "Unresolved",
};

const EVIDENCE_SOURCE_LABELS: Record<EvidenceSource, string> = {
  user_text: "User text",
  ocr_text: "OCR text",
  combined: "User + OCR text",
};

function locationProvenanceLabel(
  provenance: ResolvedLocation["provenance"],
): string {
  if (provenance === "ocr_text") {
    return "OCR";
  }
  if (provenance === "exif_gps") {
    return "Photo GPS";
  }
  return "Text";
}

function formatModelOriginLabel(
  meta: ModelMetadata | null | undefined,
  fallback: string,
): string {
  if (!meta) {
    return fallback;
  }
  return `${meta.model_id} v${meta.model_version}`;
}

function formatGeoProviderLabel(provider: GeocoderProvider): string {
  return GEO_PROVIDER_LABELS[provider] ?? provider;
}

function formatEvidenceStreamLabel(source: EvidenceSource): string {
  return EVIDENCE_SOURCE_LABELS[source] ?? source;
}

function resolveVisionSubCheckSources(vision: VisionResult): {
  elaSource: string;
  exifSource: string;
  manipulationSource: string;
  deepfakeSource: string;
} {
  const metas = [vision.model_meta, ...vision.sub_models].filter(
    (item): item is ModelMetadata => item !== null && item !== undefined,
  );
  const faceMeta = metas.find((m) => /face|yunet/i.test(m.model_id));
  const deepfakeMeta = metas.find((m) => /deepfake|vit/i.test(m.model_id));
  const manipMeta = metas.find((m) => m !== faceMeta && m !== deepfakeMeta);

  const deepfakeParts = [faceMeta, deepfakeMeta]
    .filter((item): item is ModelMetadata => Boolean(item))
    .map((m) => formatModelOriginLabel(m, m.model_id));

  return {
    elaSource: vision.ela
      ? `OpenCV / Pillow ELA (QF ${vision.ela.quality_factor})`
      : "OpenCV / Pillow ELA",
    exifSource: "Pillow EXIF parser",
    manipulationSource: manipMeta
      ? formatModelOriginLabel(manipMeta, manipMeta.model_id)
      : vision.manipulation?.status === "unavailable_model"
        ? "Unregistered (vision_manipulation)"
        : "Manipulation classifier",
    deepfakeSource:
      deepfakeParts.length > 0
        ? deepfakeParts.join(" + ")
        : vision.deepfake?.status === "unavailable_model"
          ? "Unregistered (face detector / deepfake)"
          : "Face detector + deepfake model",
  };
}

function resolveKeyFindingSource(
  finding: string,
  response: AnalysisResponse,
): string {
  const lower = finding.toLowerCase();
  const { results, final_result: finalResult } = response;
  const nlpLabel = formatModelOriginLabel(
    results.nlp?.model_meta,
    "NLP credibility",
  );
  const ocrLabel = formatModelOriginLabel(results.ocr?.model_meta, "EasyOCR");

  if (lower.startsWith("nlp ") || lower.includes("linguistic")) {
    return `NLP · ${nlpLabel}`;
  }
  if (lower.includes("media framing") || lower.includes("slant")) {
    return `NLP framing check (${nlpLabel})`;
  }
  if (lower.includes("deepfake") || lower.includes("human faces")) {
    const sub = results.vision
      ? resolveVisionSubCheckSources(results.vision).deepfakeSource
      : "Vision deepfake";
    return `Vision · ${sub}`;
  }
  if (lower.startsWith("vision ") || lower.includes("visual")) {
    return `Vision · ${formatModelOriginLabel(results.vision?.model_meta, "Vision forensics")}`;
  }
  if (lower.startsWith("ocr ")) {
    return `OCR · ${ocrLabel}`;
  }
  if (lower.includes("exif gps") || lower.includes("diverge")) {
    return "Geolocation cross-check (EXIF GPS + NER)";
  }
  if (lower.includes("cross-modal")) {
    return `Cross-modal (${formatModelOriginLabel(finalResult?.cross_modal?.model_meta, "Alignment check")})`;
  }
  if (lower.includes("live rag verification")) {
    return "Live RAG verification";
  }
  if (lower.includes("wikipedia reference")) {
    return "Wikipedia reference RAG";
  }
  if (lower.includes("news cross-check")) {
    return "Open-news cross-check";
  }
  if (lower.includes("google fact check")) {
    return "Google Fact Check API";
  }
  if (lower.includes("claimbuster")) {
    return "ClaimBuster API";
  }
  if (lower.includes("newsapi")) {
    return "NewsAPI coverage";
  }
  return "Score fusion aggregator";
}

function resolveOverallAssessment(
  finalResult: FusionResult | null,
  status: AnalysisStatus,
): string {
  if (status === "failed") {
    return "Analysis failed";
  }
  if (!finalResult) {
    return "Not scored";
  }
  if (finalResult.assessment_label) {
    return formatAssessmentLabel(finalResult.assessment_label);
  }
  if (finalResult.status === "unavailable_model") {
    return "Model unavailable";
  }
  if (finalResult.risk_tier === "low") {
    return "Higher credibility";
  }
  if (finalResult.risk_tier === "moderate") {
    return "Needs verification";
  }
  if (finalResult.risk_tier === "high") {
    return "Suspicious";
  }
  return "Insufficient evidence";
}

function resolveModuleStatusFallback(
  status: ModuleStatus | undefined,
  notRunFallback: string,
): string {
  if (!status) {
    return notRunFallback;
  }
  return formatModuleStatus(status);
}

function resolveVisionClassificationLabel(vision: VisionResult): string {
  if (vision.status === "unavailable_model") {
    return "Model unavailable";
  }
  if (vision.status === "failure") {
    return "Failed";
  }
  if (vision.status === "processing") {
    return "Processing";
  }
  if (vision.visual_risk_score === null) {
    return formatModuleStatus(vision.status);
  }
  if (vision.manipulation?.is_synthetic_suspected) {
    return "Manipulation / synthetic indicators";
  }
  if (vision.visual_risk_score >= 0.5) {
    return "Elevated visual risk indicators";
  }
  return "Low visual risk indicators";
}

function buildReportLimitations(response: AnalysisResponse): string[] {
  const notes: string[] = [];
  const { results, final_result: finalResult } = response;

  const moduleChecks: Array<{
    name: string;
    status: ModuleStatus | undefined;
    isBaseline?: boolean;
  }> = [
    {
      name: "NLP",
      status: results.nlp?.status,
      isBaseline: results.nlp?.model_meta?.is_baseline,
    },
    {
      name: "Vision",
      status: results.vision?.status,
      isBaseline: results.vision?.model_meta?.is_baseline,
    },
    {
      name: "OCR",
      status: results.ocr?.status,
      isBaseline: results.ocr?.model_meta?.is_baseline,
    },
    {
      name: "Geolocation",
      status: results.geolocation?.status,
      isBaseline: results.geolocation?.model_meta?.is_baseline,
    },
  ];

  for (const mod of moduleChecks) {
    if (mod.status === "unavailable_model") {
      notes.push(`${mod.name} model was not loaded; skipped.`);
    } else if (mod.status === "insufficient_input") {
      notes.push(`${mod.name} did not have enough input to score.`);
    } else if (mod.status === "low_confidence") {
      notes.push(`${mod.name} confidence was low (< 50%).`);
    } else if (mod.status === "failure") {
      notes.push(`${mod.name} failed and was skipped.`);
    }
    if (
      mod.isBaseline &&
      (mod.status === "success" || mod.status === "low_confidence")
    ) {
      notes.push(
        `${mod.name} used a fallback rule instead of a trained model.`,
      );
    }
  }

  if (response.input_type === "text") {
    notes.push("Text submission: Vision and OCR do not apply.");
  }
  if (response.input_type === "url") {
    notes.push(
      "URL submission: extracts public HTML article prose and inspects embedded raster images when present.",
    );
  }
  if (response.input_type === "video") {
    notes.push(
      "Video checks sample up to 30 keyframes across the clip (max 300 s).",
    );
  }
  const verification = results.verification;
  if (verification) {
    if (verification.status === "unavailable") {
      notes.push(
        "External verification source(s) unavailable; numerical risk score was not penalized.",
      );
    } else {
      const erroredSources = [
        verification.knowledge_base?.status === "error" ? "Wikipedia" : null,
        verification.news_coverage.status === "error"
          ? "News cross-check"
          : null,
        verification.fact_check.status === "error" ? "Google Fact Check" : null,
        verification.claimbuster.status === "error" ? "ClaimBuster" : null,
      ].filter(Boolean);
      if (erroredSources.length > 0) {
        notes.push(
          `External verification source error (${erroredSources.join(", ")}); numerical risk score was not penalized.`,
        );
      }
    }
  }
  if (
    finalResult &&
    finalResult.overall_risk_score === null &&
    finalResult.risk_tier === "inconclusive"
  ) {
    notes.push("No overall score because no prediction modules succeeded.");
  }

  return notes;
}

export function AnalysisReportView({
  response,
}: {
  response: AnalysisResponse;
}) {
  const [copiedId, setCopiedId] = useState(false);
  const [locationSelection, setLocationSelection] = useState<{
    analysisId: string;
    index: number;
  } | null>(null);
  const mapSectionRef = useRef<HTMLDivElement | null>(null);
  const { results, final_result: finalResult } = response;
  const evidenceVerdict = results.verification?.overall_verdict;
  const decisiveEvidence =
    evidenceVerdict === "supported" || evidenceVerdict === "refuted";
  const credibilityScore =
    finalResult?.overall_risk_score !== null &&
    finalResult?.overall_risk_score !== undefined
      ? Math.max(0, Math.min(1, 1 - finalResult.overall_risk_score))
      : null;

  const validGeoLocations = useMemo(
    () =>
      (results.geolocation?.locations ?? []).filter((loc) =>
        isValidCoordinatePair(loc.latitude, loc.longitude),
      ),
    [results.geolocation?.locations],
  );
  const selectedLocationIdx =
    locationSelection && locationSelection.analysisId === response.analysis_id
      ? locationSelection.index
      : null;

  const focusLocationPin = (idx: number) => {
    setLocationSelection({ analysisId: response.analysis_id, index: idx });
    mapSectionRef.current?.scrollIntoView?.({
      behavior: "smooth",
      block: "nearest",
    });
  };

  const mapAnalysisContext: MapAnalysisContext = {
    analysisId: response.analysis_id,
    inputType: response.input_type,
    status: response.status,
    assessmentLabel: deriveHistoryAssessmentLabel(
      finalResult?.risk_tier ?? null,
      response.status,
    ),
    riskTier: finalResult?.risk_tier ?? null,
    credibilityScore,
  };

  const activeWeightSegments: ModalityWeightSegment[] = (
    finalResult?.contributions ?? []
  )
    .filter((item) => item.included_in_score && item.normalized_weight > 0)
    .map((item) => ({
      modality: MODALITY_LABELS[item.modality],
      weight: item.normalized_weight,
      active: true,
      tone: WEIGHT_TONES[item.modality],
    }));

  const moduleWarnings = [
    ...(finalResult?.warnings ?? []),
    ...(results.nlp?.warnings ?? []).map((w) => `NLP: ${w}`),
    ...(results.vision?.warnings ?? []).map((w) => `Vision: ${w}`),
    ...(results.ocr?.warnings ?? []).map((w) => `OCR: ${w}`),
    ...(results.geolocation?.warnings ?? []).map((w) => `Geolocation: ${w}`),
  ];

  const isTextOnly = response.input_type === "text";
  const isPartial = response.status === "partial";
  const evaluatedNames = (finalResult?.evaluated_modalities ?? []).map(
    (m) => MODALITY_LABELS[m],
  );
  const unavailableNames = (finalResult?.unavailable_modalities ?? []).map(
    (m) => MODALITY_LABELS[m],
  );
  const timestampIso = response.completed_at ?? response.created_at;
  const reportLimitations = buildReportLimitations(response);
  const visionSources = results.vision
    ? resolveVisionSubCheckSources(results.vision)
    : null;
  const nlpCheckLabel = formatModelOriginLabel(
    results.nlp?.model_meta,
    "NLP credibility check",
  );
  const nlpNerLabel = results.nlp?.sub_models[0]
    ? formatModelOriginLabel(results.nlp.sub_models[0], "spaCy NER")
    : "spaCy NER";
  const ocrCheckLabel = formatModelOriginLabel(
    results.ocr?.model_meta,
    "EasyOCR engine",
  );

  const handleCopyId = () => {
    if (
      typeof navigator !== "undefined" &&
      navigator.clipboard &&
      typeof navigator.clipboard.writeText === "function"
    ) {
      void navigator.clipboard.writeText(response.analysis_id).then(() => {
        setCopiedId(true);
        window.setTimeout(() => setCopiedId(false), 1800);
      });
    }
  };

  return (
    <div className="space-y-6">
      {(response.error || response.status === "failed") && (
        <ErrorAlert
          title={
            response.status === "failed" ? "Analysis failed" : "Analysis error"
          }
          message={
            response.error?.message ||
            "The analysis failed before producing a valid verdict."
          }
        />
      )}

      {isPartial && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/90 p-4 text-xs text-amber-950 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-100"
        >
          <AlertTriangle
            className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400"
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="font-semibold">Partial analysis result</p>
            <p className="leading-relaxed text-amber-900/90 dark:text-amber-200/90">
              Some modules were unavailable or failed. Missing modules are
              skipped and don&apos;t count against the score.
            </p>
            {(evaluatedNames.length > 0 || unavailableNames.length > 0) && (
              <p className="text-[11px] text-amber-800 dark:text-amber-300">
                Evaluated:{" "}
                {evaluatedNames.length > 0 ? evaluatedNames.join(", ") : "None"}{" "}
                · Excluded:{" "}
                {unavailableNames.length > 0
                  ? unavailableNames.join(", ")
                  : "None"}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Final assessment, report metadata, credibility & confidence */}
      <Card>
        <CardHeader>
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-ink-muted">
                Overall assessment
              </span>
              <Badge variant="outline" className="capitalize">
                {response.input_type}
              </Badge>
              <Badge variant="outline" className="capitalize">
                {response.status}
              </Badge>
              {response.cached && <Badge variant="info">Cached</Badge>}
            </div>
            <h3 className="font-display text-xl font-medium tracking-tight text-ink">
              {evidenceVerdict === "supported"
                ? "REAL"
                : evidenceVerdict === "refuted"
                  ? "FAKE"
                  : resolveOverallAssessment(finalResult, response.status)}
            </h3>
          </div>
          <RiskTierBadge tier={finalResult?.risk_tier ?? null} />
        </CardHeader>

        <CardContent className="space-y-6">
          <dl className="grid gap-3 rounded-lg border border-border-subtle bg-elevated/40 p-3.5 text-xs sm:grid-cols-2 lg:grid-cols-4">
            <div className="min-w-0">
              <dt className="text-[11px] font-medium text-ink-muted">
                Analysis ID
              </dt>
              <dd className="mt-1 flex items-center gap-1.5 font-mono text-[11px] text-ink">
                <span className="truncate" title={response.analysis_id}>
                  {response.analysis_id}
                </span>
                <button
                  type="button"
                  onClick={handleCopyId}
                  aria-label="Copy analysis ID"
                  className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded text-ink-muted hover:bg-elevated hover:text-ink"
                >
                  {copiedId ? (
                    <Check
                      className="h-3 w-3 text-emerald-600 dark:text-emerald-400"
                      aria-hidden="true"
                    />
                  ) : (
                    <Copy className="h-3 w-3" aria-hidden="true" />
                  )}
                </button>
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium text-ink-muted">
                Submission type
              </dt>
              <dd className="mt-1 font-medium capitalize text-ink">
                {response.input_type}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium text-ink-muted">
                Processing status
              </dt>
              <dd className="mt-1 font-medium capitalize text-ink">
                {response.status}
                {response.cached ? " · cached" : ""}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] font-medium text-ink-muted">
                Analysis timestamp
              </dt>
              <dd className="mt-1 font-mono tabular-nums font-medium text-ink">
                <time dateTime={timestampIso}>
                  {formatTimestamp(timestampIso)}
                </time>{" "}
                <span className="font-normal text-ink-muted">
                  · {formatLatency(response.processing_ms)}
                </span>
              </dd>
            </div>
          </dl>

          <div className="grid gap-6 md:grid-cols-[auto_1fr_auto] md:items-center">
            <div className="rounded-lg border border-border-subtle bg-elevated/45 px-5 py-4">
              <p className="text-xs text-ink-muted">Credibility score</p>
              <p className="mt-1 font-mono tabular-nums text-2xl font-semibold text-ink">
                {credibilityScore !== null
                  ? formatScorePercent(credibilityScore)
                  : "Unavailable"}
              </p>
              <p className="mt-1 text-[11px] text-ink-muted">
                {credibilityScore !== null
                  ? "Based on combined risk"
                  : "No models scored"}
              </p>
            </div>

            <div className="space-y-4">
              <RiskSpectrumBar
                score={finalResult?.overall_risk_score ?? null}
                riskTier={finalResult?.risk_tier ?? null}
                label="Combined risk score"
              />
              {activeWeightSegments.length > 0 && (
                <ModalityWeightBar
                  items={activeWeightSegments}
                  label="Active fusion weights"
                />
              )}
              <p className="text-[11px] text-ink-muted">
                {finalResult?.disclaimer ?? DEFAULT_AI_DISCLAIMER}
              </p>
            </div>

            <div className="flex justify-center md:px-2">
              <ConfidenceGauge
                value={
                  decisiveEvidence
                    ? (results.verification?.evidence_confidence ?? null)
                    : (finalResult?.confidence ?? null)
                }
                label={
                  decisiveEvidence
                    ? "Evidence confidence"
                    : "Overall confidence"
                }
              />
            </div>
          </div>

          {finalResult?.summary && (
            <p className="text-sm leading-relaxed text-ink-secondary">
              {finalResult.summary}
            </p>
          )}

          {/* Model confidence values across modules */}
          <div className="space-y-2.5 border-t border-border-subtle pt-4">
            <p className="text-xs font-medium text-ink-secondary">
              Model confidence values
            </p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <ModuleConfidenceBar
                label="Combined fusion"
                confidence={finalResult?.confidence ?? null}
                statusText={resolveModuleStatusFallback(
                  finalResult?.status,
                  "Not scored",
                )}
                unavailable={finalResult?.status === "unavailable_model"}
              />
              <ModuleConfidenceBar
                label="NLP"
                confidence={results.nlp?.confidence ?? null}
                statusText={resolveModuleStatusFallback(
                  results.nlp?.status,
                  "Not run",
                )}
                unavailable={results.nlp?.status === "unavailable_model"}
              />
              <ModuleConfidenceBar
                label="Vision"
                confidence={results.vision?.confidence ?? null}
                statusText={resolveModuleStatusFallback(
                  results.vision?.status,
                  isTextOnly ? "Not applicable" : "Not run",
                )}
                unavailable={results.vision?.status === "unavailable_model"}
              />
              <ModuleConfidenceBar
                label="OCR"
                confidence={results.ocr?.confidence ?? null}
                statusText={resolveModuleStatusFallback(
                  results.ocr?.status,
                  isTextOnly ? "Not applicable" : "Not run",
                )}
                unavailable={results.ocr?.status === "unavailable_model"}
              />
              <ModuleConfidenceBar
                label="Geolocation"
                confidence={results.geolocation?.confidence ?? null}
                statusText={resolveModuleStatusFallback(
                  results.geolocation?.status,
                  "Not run",
                )}
                unavailable={
                  results.geolocation?.status === "unavailable_model"
                }
              />
            </div>
          </div>

          {finalResult?.cross_modal &&
            (finalResult.cross_modal.similarity_score !== null ||
              finalResult.cross_modal.summary) && (
              <div className="rounded-lg border border-border-subtle bg-elevated/45 px-3.5 py-2.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-ink">
                      Cross-modal consistency
                    </span>
                    <Badge variant="outline">
                      {formatModelOriginLabel(
                        finalResult.cross_modal.model_meta,
                        "Cross-modal alignment check",
                      )}
                    </Badge>
                    {finalResult.cross_modal.status === "low_confidence" && (
                      <Badge variant="warning">Low confidence</Badge>
                    )}
                  </div>
                  <span className="font-mono tabular-nums text-ink-secondary">
                    {finalResult.cross_modal.similarity_score !== null
                      ? `Alignment ${formatScorePercent(finalResult.cross_modal.similarity_score)}`
                      : formatModuleStatus(finalResult.cross_modal.status)}
                    {finalResult.cross_modal.mismatch_suspected
                      ? " · Mismatch suspected"
                      : ""}
                  </span>
                </div>
                {finalResult.cross_modal.summary && (
                  <p className="mt-1 text-ink-secondary">
                    {finalResult.cross_modal.summary}
                  </p>
                )}
              </div>
            )}

          {finalResult && finalResult.contributions.length > 0 && (
            <div className="space-y-2 border-t border-border-subtle pt-4">
              <p className="text-xs font-medium text-ink-secondary">
                Module contributions
              </p>
              <ul className="divide-y divide-border-subtle rounded-lg border border-border-subtle">
                {finalResult.contributions.map((c) => (
                  <li
                    key={c.modality}
                    className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-ink">
                          {MODALITY_LABELS[c.modality]}
                        </span>
                        <span className="text-ink-muted">
                          {formatModuleStatus(c.module_status)}
                        </span>
                      </div>
                      {c.rationale && (
                        <p className="text-ink-muted">{c.rationale}</p>
                      )}
                    </div>
                    <div className="tabular-nums font-mono text-[11px] text-ink-secondary">
                      {c.included_in_score
                        ? `Risk ${formatScorePercent(c.raw_risk_score)} · Weight ${formatScorePercent(c.normalized_weight, 0)}`
                        : "Excluded (0%)"}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </CardContent>
      </Card>

      <VerificationEvidenceSection
        urlExtraction={results.url_extraction}
        verification={results.verification}
      />

      {/* NLP classification & Vision classification */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>NLP classification</CardTitle>
              <CardDescription>
                Text credibility, bias, and named entities.
              </CardDescription>
            </div>
            {results.nlp ? (
              <ModelOriginBadge
                status={results.nlp.status}
                modelMeta={results.nlp.model_meta}
              />
            ) : (
              <Badge variant="outline">Not run</Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {!results.nlp ? (
              <p className="text-xs text-ink-muted">
                No NLP output was recorded for this analysis.
              </p>
            ) : (
              <>
                {results.nlp.error && (
                  <ErrorAlert
                    title="NLP module error"
                    message={results.nlp.error.message}
                  />
                )}
                {results.nlp.status === "unavailable_model" && (
                  <div className="rounded-lg border border-border-subtle bg-elevated/45 p-3 text-xs text-ink-secondary">
                    NLP model not loaded. No text classification.
                  </div>
                )}
                <ModelMetadataLine
                  modelMeta={results.nlp.model_meta}
                  status={results.nlp.status}
                  statusReason={results.nlp.status_reason}
                />

                <dl className="grid grid-cols-2 gap-3 rounded-lg border border-border-subtle p-3 text-xs">
                  <div>
                    <dt className="text-ink-muted">Classification</dt>
                    <dd className="mt-0.5 font-medium text-ink">
                      {results.nlp.verdict
                        ? NLP_VERDICT_LABELS[results.nlp.verdict]
                        : results.nlp.status === "unavailable_model"
                          ? "Model unavailable"
                          : "Not scored"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Confidence</dt>
                    <dd className="mt-0.5 font-mono tabular-nums font-medium text-ink">
                      {results.nlp.confidence !== null
                        ? formatScorePercent(results.nlp.confidence)
                        : formatModuleStatus(results.nlp.status)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Text risk score</dt>
                    <dd className="mt-0.5 font-mono tabular-nums font-medium text-ink">
                      {results.nlp.credibility
                        ? formatScorePercent(results.nlp.credibility.risk_score)
                        : "Unavailable"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Tokens analyzed</dt>
                    <dd className="mt-0.5 font-mono tabular-nums font-medium text-ink">
                      {results.nlp.alphabetic_token_count}
                    </dd>
                  </div>
                </dl>

                {Object.keys(results.nlp.label_probabilities).length > 0 && (
                  <div className="space-y-1 text-xs">
                    <p className="font-medium text-ink-secondary">
                      Label distribution
                      {results.nlp.predicted_label
                        ? ` (predicted: ${results.nlp.predicted_label})`
                        : ""}
                    </p>
                    <div className="flex flex-wrap gap-2 font-mono text-[11px] tabular-nums text-ink-muted">
                      {Object.entries(results.nlp.label_probabilities).map(
                        ([label, prob]) => (
                          <span
                            key={label}
                            className="rounded border border-border-subtle px-2 py-0.5"
                          >
                            {label}: {formatScorePercent(prob)}
                          </span>
                        ),
                      )}
                    </div>
                  </div>
                )}

                {results.nlp.bias ? (
                  <div className="space-y-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium text-ink-secondary">
                        Media bias framing:{" "}
                        <span className="capitalize">
                          {results.nlp.bias.slant}
                        </span>
                      </p>
                      <span className="font-mono tabular-nums text-[11px] text-ink-muted">
                        Confidence{" "}
                        {formatScorePercent(results.nlp.bias.confidence)}
                        {results.nlp.bias.loaded_language_score !== null
                          ? ` · Loaded language ${formatScorePercent(results.nlp.bias.loaded_language_score)}`
                          : ""}
                      </span>
                    </div>
                    <ModalityWeightBar
                      label="Bias probabilities"
                      items={[
                        {
                          modality: "Left",
                          weight: results.nlp.bias.probabilities.left,
                          tone: "sky",
                        },
                        {
                          modality: "Center",
                          weight: results.nlp.bias.probabilities.center,
                          tone: "emerald",
                        },
                        {
                          modality: "Right",
                          weight: results.nlp.bias.probabilities.right,
                          tone: "amber",
                        },
                      ]}
                    />
                  </div>
                ) : (
                  <p className="text-xs text-ink-muted">
                    Media bias framing:{" "}
                    <span className="font-medium text-ink-secondary">
                      Unavailable
                    </span>{" "}
                    (no media-bias model registered).
                  </p>
                )}

                {results.nlp.sensationalism_score !== null ? (
                  <p className="text-xs text-ink-muted">
                    Sensationalism score:{" "}
                    <span className="font-mono tabular-nums font-medium text-ink">
                      {formatScorePercent(results.nlp.sensationalism_score)}
                    </span>
                  </p>
                ) : (
                  <p className="text-xs text-ink-muted">
                    Loaded language / sensationalism:{" "}
                    <span className="font-medium text-ink-secondary">
                      Unavailable
                    </span>{" "}
                    (no loaded-language model registered).
                  </p>
                )}

                {results.nlp.evidence_spans.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-medium text-ink-secondary">
                        Highlighted phrases
                      </p>
                      <span className="text-[11px] text-ink-muted">
                        Produced by {nlpCheckLabel}
                      </span>
                    </div>
                    <ul className="space-y-1">
                      {results.nlp.evidence_spans
                        .slice(0, 5)
                        .map((span, idx) => (
                          <li
                            key={`${span.text}-${idx}`}
                            className="rounded border border-border-subtle px-2.5 py-1.5 text-xs"
                          >
                            <span className="text-ink">
                              &ldquo;{span.text}&rdquo;
                            </span>{" "}
                            <span className="text-ink-muted">
                              ({span.signal_type.replace(/_/g, " ")} ·{" "}
                              {formatScorePercent(span.impact_score)} · Source:{" "}
                              {formatEvidenceStreamLabel(span.source)} · Model:{" "}
                              {nlpCheckLabel})
                            </span>
                          </li>
                        ))}
                    </ul>
                  </div>
                )}

                {results.nlp.entities.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-medium text-ink-secondary">
                        Named entities
                      </p>
                      <span className="text-[11px] text-ink-muted">
                        Check: {nlpNerLabel}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {results.nlp.entities.slice(0, 12).map((ent, idx) => (
                        <Badge
                          key={`${ent.text}-${ent.start_char}-${idx}`}
                          variant={ent.is_geographic ? "info" : "outline"}
                        >
                          {ent.text} ({ent.label} ·{" "}
                          {formatEvidenceStreamLabel(ent.source)})
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Vision classification</CardTitle>
              <CardDescription>
                Image manipulation and metadata checks.
              </CardDescription>
            </div>
            {results.vision ? (
              <ModelOriginBadge
                status={results.vision.status}
                modelMeta={results.vision.model_meta}
              />
            ) : (
              <Badge variant="outline">
                {isTextOnly ? "Not applicable" : "Not run"}
              </Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {!results.vision ? (
              <p className="text-xs text-ink-muted">
                {isTextOnly
                  ? "Not run for text-only submissions."
                  : "No vision output was recorded."}
              </p>
            ) : (
              <>
                {results.vision.error && (
                  <ErrorAlert
                    title="Vision module error"
                    message={results.vision.error.message}
                  />
                )}
                {results.vision.status === "unavailable_model" && (
                  <div className="rounded-lg border border-border-subtle bg-elevated/45 p-3 text-xs text-ink-secondary">
                    Vision model not loaded. No image scores.
                  </div>
                )}
                <ModelMetadataLine
                  modelMeta={results.vision.model_meta}
                  status={results.vision.status}
                  statusReason={results.vision.status_reason}
                />

                <dl className="grid grid-cols-2 gap-3 rounded-lg border border-border-subtle p-3 text-xs">
                  <div>
                    <dt className="text-ink-muted">Classification</dt>
                    <dd className="mt-0.5 font-medium text-ink">
                      {resolveVisionClassificationLabel(results.vision)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Confidence</dt>
                    <dd className="mt-0.5 font-mono tabular-nums font-medium text-ink">
                      {results.vision.confidence !== null
                        ? formatScorePercent(results.vision.confidence)
                        : formatModuleStatus(results.vision.status)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Visual risk score</dt>
                    <dd className="mt-0.5 font-mono tabular-nums font-medium text-ink">
                      {results.vision.visual_risk_score !== null
                        ? formatScorePercent(results.vision.visual_risk_score)
                        : "Unavailable"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Frames sampled</dt>
                    <dd className="mt-0.5 font-mono tabular-nums font-medium text-ink">
                      {results.vision.sampled_frame_count}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Manipulation score</dt>
                    <dd className="mt-0.5 font-medium text-ink">
                      <span className="font-mono tabular-nums">
                        {results.vision.manipulation?.manipulation_score !==
                          null &&
                        results.vision.manipulation?.manipulation_score !==
                          undefined
                          ? formatScorePercent(
                              results.vision.manipulation.manipulation_score,
                            )
                          : "Unavailable"}
                      </span>
                      <span className="mt-0.5 block text-[11px] font-normal text-ink-muted">
                        Check:{" "}
                        {visionSources?.manipulationSource ??
                          "Manipulation classifier"}
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Deepfake score</dt>
                    <dd className="mt-0.5 font-medium text-ink">
                      <span className="font-mono tabular-nums">
                        {results.vision.deepfake?.deepfake_score !== null &&
                        results.vision.deepfake?.deepfake_score !== undefined
                          ? formatScorePercent(
                              results.vision.deepfake.deepfake_score,
                            )
                          : results.vision.deepfake?.faces_detected === 0 &&
                              results.vision.deepfake.status ===
                                "missing_results"
                            ? "No faces detected"
                            : "Unavailable"}
                      </span>
                      <span className="mt-0.5 block text-[11px] font-normal text-ink-muted">
                        Check:{" "}
                        {visionSources?.deepfakeSource ??
                          "Face detector + deepfake model"}
                      </span>
                    </dd>
                  </div>
                </dl>

                {results.vision.ela && (
                  <div className="space-y-1 text-xs text-ink-muted">
                    <p>
                      ELA anomaly score:{" "}
                      <span className="font-mono tabular-nums font-medium text-ink">
                        {formatScorePercent(results.vision.ela.anomaly_score)}
                      </span>
                      {results.vision.ela.summary
                        ? ` · ${results.vision.ela.summary}`
                        : ""}{" "}
                      · Check: {visionSources?.elaSource ?? "ELA check"}
                    </p>
                    {getSafeElaArtifactUrl(results.vision.ela.artifact_url) && (
                      <a
                        href={getSafeElaArtifactUrl(
                          results.vision.ela.artifact_url,
                        )!}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-accent hover:text-accent-hover hover:underline"
                      >
                        View ELA heatmap
                      </a>
                    )}
                  </div>
                )}

                {results.vision.exif && (
                  <div className="space-y-1 text-xs text-ink-muted">
                    <div>
                      EXIF metadata:{" "}
                      {results.vision.exif.exif_present
                        ? [
                            results.vision.exif.camera_make,
                            results.vision.exif.camera_model,
                            results.vision.exif.software_tag,
                          ]
                            .filter(Boolean)
                            .join(" · ") || "Present"
                        : "None found"}
                      {results.vision.exif.gps && (
                        <span className="ml-1.5 font-mono">
                          ({results.vision.exif.gps.latitude.toFixed(4)},{" "}
                          {results.vision.exif.gps.longitude.toFixed(4)})
                        </span>
                      )}{" "}
                      · Check:{" "}
                      {visionSources?.exifSource ?? "Pillow EXIF parser"}
                    </div>
                    {results.vision.exif.anomaly_notes.length > 0 && (
                      <ul className="list-disc space-y-0.5 pl-4 text-[11px]">
                        {results.vision.exif.anomaly_notes.map((note) => (
                          <li key={note}>{note}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

                {results.vision.deepfake &&
                  results.vision.deepfake.flagged_frames.length > 0 && (
                    <div className="space-y-1 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="font-medium text-ink-secondary">
                          Flagged frames
                        </p>
                        <span className="text-[11px] text-ink-muted">
                          Check:{" "}
                          {visionSources?.deepfakeSource ??
                            "Face detector + deepfake model"}
                        </span>
                      </div>
                      <ul className="space-y-1 font-mono text-ink-muted">
                        {results.vision.deepfake.flagged_frames.map((frame) => (
                          <li key={frame.frame_index} className="tabular-nums">
                            Frame {frame.frame_index} (
                            {frame.timestamp_seconds.toFixed(1)}s) ·{" "}
                            {formatScorePercent(frame.deepfake_score)}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* OCR extracted text & Extracted geographical entities */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>OCR extracted text</CardTitle>
              <CardDescription>Text found in the media.</CardDescription>
            </div>
            {results.ocr ? (
              <ModelOriginBadge
                status={results.ocr.status}
                modelMeta={results.ocr.model_meta}
              />
            ) : (
              <Badge variant="outline">
                {isTextOnly ? "Not applicable" : "Not run"}
              </Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {!results.ocr ? (
              <p className="text-xs text-ink-muted">
                {isTextOnly
                  ? "Not run for text-only submissions."
                  : "No OCR output was recorded."}
              </p>
            ) : (
              <>
                {results.ocr.error && (
                  <ErrorAlert
                    title="OCR module error"
                    message={results.ocr.error.message}
                  />
                )}
                <ModelMetadataLine
                  modelMeta={results.ocr.model_meta}
                  status={results.ocr.status}
                  statusReason={results.ocr.status_reason}
                />

                <div className="rounded-lg border border-border-subtle bg-elevated/45 p-3">
                  {results.ocr.status === "unavailable_model" ? (
                    <p className="text-xs text-ink-muted">
                      OCR not available. No text extracted.
                    </p>
                  ) : results.ocr.cleaned_text.trim() ? (
                    <p className="whitespace-pre-wrap text-xs leading-relaxed text-ink">
                      {results.ocr.cleaned_text}
                    </p>
                  ) : (
                    <p className="text-xs text-ink-muted">
                      No readable text extracted.
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap gap-4 font-mono text-[11px] tabular-nums text-ink-muted">
                  <span>Engine: {ocrCheckLabel}</span>
                  <span>{results.ocr.alphabetic_token_count} words</span>
                  <span>{results.ocr.frames_sampled} frames sampled</span>
                  <span>{results.ocr.regions.length} text regions</span>
                  {results.ocr.deduplicated_line_count > 0 && (
                    <span>
                      {results.ocr.deduplicated_line_count} lines deduplicated
                    </span>
                  )}
                  {results.ocr.ui_chrome_stripped_count > 0 && (
                    <span>
                      {results.ocr.ui_chrome_stripped_count} UI lines stripped
                    </span>
                  )}
                  <span>
                    Confidence{" "}
                    {results.ocr.confidence !== null
                      ? formatScorePercent(results.ocr.confidence)
                      : formatModuleStatus(results.ocr.status)}
                  </span>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Extracted geographical entities</CardTitle>
              <CardDescription>
                Places mentioned in the content.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              {results.geolocation ? (
                <ModelOriginBadge
                  status={results.geolocation.status}
                  modelMeta={results.geolocation.model_meta}
                />
              ) : (
                <Badge variant="outline">Not run</Badge>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {!results.geolocation ? (
              <p className="text-xs text-ink-muted">
                No geolocation data recorded.
              </p>
            ) : (
              <>
                {results.geolocation.error && (
                  <ErrorAlert
                    title="Geolocation module error"
                    message={results.geolocation.error.message}
                  />
                )}
                {results.geolocation.status === "unavailable_model" && (
                  <div className="rounded-lg border border-border-subtle bg-elevated/45 p-3 text-xs text-ink-secondary">
                    Geolocation model unavailable.
                  </div>
                )}
                <ModelMetadataLine
                  modelMeta={results.geolocation.model_meta}
                  status={results.geolocation.status}
                  statusReason={results.geolocation.status_reason}
                />

                {results.geolocation.coordinate_conflict_detected && (
                  <ErrorAlert
                    title="Location conflict"
                    message={
                      results.geolocation.conflict_summary ??
                      "Photo GPS coordinates differ from places mentioned in text."
                    }
                  />
                )}

                {results.geolocation.locations.length === 0 &&
                results.geolocation.unresolved_mentions.length === 0 ? (
                  <p className="text-xs text-ink-muted">
                    No geographical places detected.
                  </p>
                ) : (
                  <ul className="divide-y divide-border-subtle rounded-lg border border-border-subtle">
                    {results.geolocation.locations.map((loc, idx) => {
                      const validIdx = validGeoLocations.indexOf(loc);
                      const isSelected =
                        validIdx >= 0 && selectedLocationIdx === validIdx;
                      return (
                        <li
                          key={`${loc.resolved_name}-${idx}`}
                          className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs"
                        >
                          <div>
                            <p className="font-medium text-ink">
                              {loc.resolved_name}
                            </p>
                            <p className="text-ink-muted">
                              Mention: {loc.surface_form} ·{" "}
                              {locationProvenanceLabel(loc.provenance)} ·{" "}
                              {loc.entity_type} · Check:{" "}
                              {formatGeoProviderLabel(loc.provider)} ·
                              Confidence {formatScorePercent(loc.confidence)}
                            </p>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                              {loc.latitude.toFixed(3)},{" "}
                              {loc.longitude.toFixed(3)}
                            </span>
                            {validIdx >= 0 && (
                              <Button
                                type="button"
                                variant={isSelected ? "primary" : "ghost"}
                                size="sm"
                                onClick={() => focusLocationPin(validIdx)}
                                leftIcon={
                                  <MapPin
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                }
                              >
                                {isSelected ? "Focused" : "Focus pin"}
                              </Button>
                            )}
                          </div>
                        </li>
                      );
                    })}
                    {results.geolocation.unresolved_mentions.map((u, idx) => (
                      <li
                        key={`${u.surface_form}-unresolved-${idx}`}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs text-ink-muted"
                      >
                        <span>
                          {u.surface_form} (unresolved · {u.reason} · Check:{" "}
                          {locationProvenanceLabel(u.provenance)}{" "}
                          {u.entity_type})
                        </span>
                        <span>No coordinates</span>
                      </li>
                    ))}
                  </ul>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                    Module confidence:{" "}
                    {results.geolocation.confidence !== null
                      ? formatScorePercent(results.geolocation.confidence)
                      : formatModuleStatus(results.geolocation.status)}
                  </span>
                  <Link
                    to={`/map?analysisId=${encodeURIComponent(response.analysis_id)}`}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-hover hover:underline"
                  >
                    <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                    View on geographical dashboard
                  </Link>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {validGeoLocations.length > 0 && (
        <div ref={mapSectionRef}>
          <BaseMapViewport
            locations={validGeoLocations}
            selectedIndex={selectedLocationIdx}
            onSelectLocation={(idx) =>
              setLocationSelection({
                analysisId: response.analysis_id,
                index: idx,
              })
            }
            onResetSelection={() => setLocationSelection(null)}
            analysisContext={mapAnalysisContext}
          />
        </div>
      )}

      <Card variant="subtle">
        <CardHeader>
          <div>
            <CardTitle>Notes and limitations</CardTitle>
            <CardDescription>Scope and missing modules.</CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-3 text-xs leading-relaxed text-ink-secondary">
          <p>{finalResult?.disclaimer ?? DEFAULT_AI_DISCLAIMER}</p>

          {finalResult && (
            <div className="flex flex-wrap gap-4">
              <span>
                <strong className="font-medium text-ink">Evaluated:</strong>{" "}
                {finalResult.evaluated_modalities.length > 0
                  ? finalResult.evaluated_modalities
                      .map((m) => MODALITY_LABELS[m])
                      .join(", ")
                  : "None"}
              </span>
              <span>
                <strong className="font-medium text-ink">
                  Unavailable / excluded:
                </strong>{" "}
                {finalResult.unavailable_modalities.length > 0
                  ? finalResult.unavailable_modalities
                      .map((m) => MODALITY_LABELS[m])
                      .join(", ")
                  : "None"}
              </span>
            </div>
          )}

          {reportLimitations.length > 0 && (
            <div className="space-y-1">
              <p className="font-medium text-ink">Limitations</p>
              <ul className="list-disc space-y-1 pl-4">
                {reportLimitations.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {finalResult && finalResult.key_findings.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-medium text-ink">Key findings</p>
              <ul className="space-y-1.5">
                {finalResult.key_findings.map((finding) => (
                  <li
                    key={finding}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-border-subtle px-2.5 py-1.5"
                  >
                    <span>{finding}</span>
                    <Badge variant="outline">
                      {resolveKeyFindingSource(finding, response)}
                    </Badge>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {moduleWarnings.length > 0 && (
            <div className="space-y-1">
              <p className="font-medium text-ink">Warnings</p>
              <ul className="list-disc space-y-1 pl-4">
                {moduleWarnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          )}

          <p>
            Unavailable modules are skipped rather than counted as high risk.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
