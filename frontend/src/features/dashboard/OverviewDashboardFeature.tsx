import {
  ArrowRight,
  Database,
  FileText,
  Film,
  Image as ImageIcon,
  Link2,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ActivityTimelineChart,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardSkeleton,
  CardTitle,
  DistributionBarList,
  DonutChart,
  EmptyState,
  ErrorAlert,
  RiskTierBadge,
  StatCard,
  type ActivityDayBucket,
  type BadgeVariant,
  type DistributionBarItem,
  type DonutSegment,
  type StatStatus,
} from "../../components/ui";
import { useDashboardTelemetry } from "../../hooks";
import { listAnalyses } from "../../services";
import type { AnalysisHistoryItem } from "../../types";
import {
  formatLatency,
  formatScorePercent,
  formatTimestamp,
  isRequestCanceled,
  normalizeApiError,
  type NormalizedApiError,
} from "../../utils";

interface ClassificationCounts {
  low: number;
  moderate: number;
  high: number;
  inconclusive: number;
  unscored: number;
}

interface DashboardStateData {
  total: number;
  text: number;
  imageTotal: number;
  imageOnly: number;
  meme: number;
  screenshot: number;
  video: number;
  url: number;
  recent: AnalysisHistoryItem[];
  sampleCount: number;
  completedCount: number;
  partialCount: number;
  failedCount: number;
  activityBuckets: ActivityDayBucket[];
  classificationCounts: ClassificationCounts | null;
}

const UTC_DAY_FORMATTER = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

function buildActivityBuckets(
  items: AnalysisHistoryItem[],
): ActivityDayBucket[] {
  if (items.length === 0) {
    return [];
  }

  let latestMs = -Infinity;
  const perDay = new Map<
    string,
    { total: number; completed: number; partial: number; failed: number }
  >();

  for (const item of items) {
    const parsed = Date.parse(item.created_at);
    if (Number.isNaN(parsed)) {
      continue;
    }
    if (parsed > latestMs) {
      latestMs = parsed;
    }
    const dayKey = new Date(parsed).toISOString().slice(0, 10);
    const entry = perDay.get(dayKey) ?? {
      total: 0,
      completed: 0,
      partial: 0,
      failed: 0,
    };
    entry.total += 1;
    if (item.status === "completed") {
      entry.completed += 1;
    } else if (item.status === "partial") {
      entry.partial += 1;
    } else if (item.status === "failed") {
      entry.failed += 1;
    }
    perDay.set(dayKey, entry);
  }

  if (!Number.isFinite(latestMs)) {
    return [];
  }

  const anchorDate = new Date(
    new Date(latestMs).toISOString().slice(0, 10) + "T00:00:00Z",
  );
  const buckets: ActivityDayBucket[] = [];
  for (let offset = 6; offset >= 0; offset -= 1) {
    const day = new Date(anchorDate.getTime() - offset * 86_400_000);
    const dateKey = day.toISOString().slice(0, 10);
    const counts = perDay.get(dateKey) ?? {
      total: 0,
      completed: 0,
      partial: 0,
      failed: 0,
    };
    buckets.push({
      dateKey,
      label: UTC_DAY_FORMATTER.format(day),
      ...counts,
    });
  }
  return buckets;
}

function summarizeClassificationFromItems(
  items: AnalysisHistoryItem[],
): ClassificationCounts {
  const counts: ClassificationCounts = {
    low: 0,
    moderate: 0,
    high: 0,
    inconclusive: 0,
    unscored: 0,
  };
  for (const item of items) {
    if (item.risk_tier === "low") {
      counts.low += 1;
    } else if (item.risk_tier === "moderate") {
      counts.moderate += 1;
    } else if (item.risk_tier === "high") {
      counts.high += 1;
    } else if (item.risk_tier === "inconclusive") {
      counts.inconclusive += 1;
    } else {
      counts.unscored += 1;
    }
  }
  return counts;
}

export function OverviewDashboardFeature() {
  const telemetry = useDashboardTelemetry();
  const connectionState = telemetry?.connectionState ?? "offline";
  const health = telemetry?.health ?? null;
  const readiness = telemetry?.readiness ?? null;

  const [data, setData] = useState<DashboardStateData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<NormalizedApiError | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const loadDashboard = useCallback(() => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError(null);

    void (async () => {
      try {
        const [
          allRes,
          textRes,
          urlRes,
          imageRes,
          memeRes,
          screenshotRes,
          videoRes,
        ] = await Promise.all([
          listAnalyses({ page: 1, page_size: 100 }, controller.signal),
          listAnalyses(
            { page: 1, page_size: 1, input_type: "text" },
            controller.signal,
          ),
          listAnalyses(
            { page: 1, page_size: 1, input_type: "url" },
            controller.signal,
          ),
          listAnalyses(
            { page: 1, page_size: 1, input_type: "image" },
            controller.signal,
          ),
          listAnalyses(
            { page: 1, page_size: 1, input_type: "meme" },
            controller.signal,
          ),
          listAnalyses(
            { page: 1, page_size: 1, input_type: "screenshot" },
            controller.signal,
          ),
          listAnalyses(
            { page: 1, page_size: 1, input_type: "video" },
            controller.signal,
          ),
        ]);

        if (controller.signal.aborted) {
          return;
        }

        let classificationCounts: ClassificationCounts | null = null;
        if (allRes.total === 0) {
          classificationCounts = {
            low: 0,
            moderate: 0,
            high: 0,
            inconclusive: 0,
            unscored: 0,
          };
        } else if (allRes.items.length >= allRes.total) {
          classificationCounts = summarizeClassificationFromItems(allRes.items);
        } else if (allRes.items.length > 0) {
          const [lowRes, modRes, highRes, incRes] = await Promise.all([
            listAnalyses(
              { page: 1, page_size: 1, risk_tier: "low" },
              controller.signal,
            ),
            listAnalyses(
              { page: 1, page_size: 1, risk_tier: "moderate" },
              controller.signal,
            ),
            listAnalyses(
              { page: 1, page_size: 1, risk_tier: "high" },
              controller.signal,
            ),
            listAnalyses(
              { page: 1, page_size: 1, risk_tier: "inconclusive" },
              controller.signal,
            ),
          ]);
          if (controller.signal.aborted) {
            return;
          }
          const tierSum =
            lowRes.total + modRes.total + highRes.total + incRes.total;
          if (tierSum <= allRes.total) {
            classificationCounts = {
              low: lowRes.total,
              moderate: modRes.total,
              high: highRes.total,
              inconclusive: incRes.total,
              unscored: Math.max(0, allRes.total - tierSum),
            };
          }
        }

        let completedCount = 0;
        let partialCount = 0;
        let failedCount = 0;
        for (const item of allRes.items) {
          if (item.status === "completed") {
            completedCount += 1;
          } else if (item.status === "partial") {
            partialCount += 1;
          } else if (item.status === "failed") {
            failedCount += 1;
          }
        }

        setData({
          total: allRes.total,
          text: textRes.total,
          imageTotal: imageRes.total + memeRes.total + screenshotRes.total,
          imageOnly: imageRes.total,
          meme: memeRes.total,
          screenshot: screenshotRes.total,
          video: videoRes.total,
          url: urlRes.total,
          recent: allRes.items.slice(0, 6),
          sampleCount: allRes.items.length,
          completedCount,
          partialCount,
          failedCount,
          activityBuckets: buildActivityBuckets(allRes.items),
          classificationCounts,
        });
        setLoading(false);
      } catch (err: unknown) {
        if (!isRequestCanceled(err) && !controller.signal.aborted) {
          setError(normalizeApiError(err));
          setLoading(false);
        }
      }
    })();
  }, []);

  useEffect(() => {
    loadDashboard();
    return () => {
      abortRef.current?.abort();
    };
  }, [loadDashboard]);

  const contentTypeBars: DistributionBarItem[] =
    data && data.total > 0
      ? [
          {
            id: "text",
            label: "Text",
            count: data.text,
            tone: "teal",
          },
          {
            id: "image",
            label: "Image",
            count: data.imageOnly,
            tone: "sky",
          },
          {
            id: "meme",
            label: "Meme",
            count: data.meme,
            tone: "emerald",
          },
          {
            id: "screenshot",
            label: "Screenshot",
            count: data.screenshot,
            tone: "slate",
          },
          {
            id: "video",
            label: "Video",
            count: data.video,
            tone: "amber",
          },
          {
            id: "url",
            label: "URL",
            count: data.url,
            tone: "rose",
          },
        ]
      : [];

  const contentTypeDonut: DonutSegment[] = contentTypeBars.map((bar) => ({
    id: bar.id,
    label: bar.label,
    count: bar.count,
    tone: bar.tone,
  }));

  const classificationBars: DistributionBarItem[] =
    data && data.classificationCounts && data.total > 0
      ? [
          {
            id: "low",
            label: "Low risk",
            count: data.classificationCounts.low,
            tone: "emerald",
          },
          {
            id: "moderate",
            label: "Moderate risk",
            count: data.classificationCounts.moderate,
            tone: "amber",
          },
          {
            id: "high",
            label: "High risk",
            count: data.classificationCounts.high,
            tone: "rose",
          },
          {
            id: "inconclusive",
            label: "Inconclusive",
            count: data.classificationCounts.inconclusive,
            tone: "slate",
          },
          ...(data.classificationCounts.unscored > 0
            ? [
                {
                  id: "unscored",
                  label: "Not scored",
                  count: data.classificationCounts.unscored,
                  tone: "teal" as const,
                },
              ]
            : []),
        ]
      : [];

  const apiStatus: StatStatus =
    connectionState === "online"
      ? "ok"
      : connectionState === "degraded"
        ? "warn"
        : connectionState === "checking"
          ? "neutral"
          : "error";

  const dbConnected = readiness?.checks.database === "connected";
  const modelsRegistered = readiness?.models_registered ?? 0;
  const registeredRoles = readiness?.registered_roles;
  const registryLoaded = readiness?.checks.model_registry === "loaded";
  const hasNlpRole =
    registeredRoles !== undefined
      ? registeredRoles.some((role) => role.startsWith("nlp_"))
      : modelsRegistered > 0;
  const hasVisionManipulation =
    registeredRoles !== undefined
      ? registeredRoles.includes("vision_manipulation")
      : modelsRegistered >= 2;
  const hasVisionDeepfake =
    registeredRoles !== undefined
      ? registeredRoles.includes("vision_deepfake")
      : false;
  const hasAnyVisionClassifier = hasVisionManipulation || hasVisionDeepfake;

  const moduleReadinessRows: Array<{
    name: string;
    detail: string;
    badge: string;
    variant: BadgeVariant;
  }> =
    connectionState === "offline"
      ? [
          {
            name: "NLP classification",
            detail: "Backend unreachable",
            badge: "Unavailable",
            variant: "danger",
          },
          {
            name: "Vision classification",
            detail: "Backend unreachable",
            badge: "Unavailable",
            variant: "danger",
          },
          {
            name: "OCR extraction",
            detail: "Backend unreachable",
            badge: "Unavailable",
            variant: "danger",
          },
          {
            name: "Geolocation",
            detail: "Backend unreachable",
            badge: "Unavailable",
            variant: "danger",
          },
          {
            name: "Score fusion",
            detail: "Backend unreachable",
            badge: "Unavailable",
            variant: "danger",
          },
        ]
      : !registryLoaded
        ? [
            {
              name: "NLP classification",
              detail: "Model registry not found",
              badge: "Model unavailable",
              variant: "neutral",
            },
            {
              name: "Vision classification",
              detail: "Model registry not found",
              badge: "Model unavailable",
              variant: "neutral",
            },
            {
              name: "OCR extraction",
              detail: "Baseline OCR",
              badge: "Baseline",
              variant: "warning",
            },
            {
              name: "Geolocation",
              detail: "Active",
              badge: "Active",
              variant: "success",
            },
            {
              name: "Score fusion",
              detail: "Active",
              badge: "Active",
              variant: "success",
            },
          ]
        : modelsRegistered === 0
          ? [
              {
                name: "NLP classification",
                detail: "No trained model loaded",
                badge: "Model unavailable",
                variant: "neutral",
              },
              {
                name: "Vision classification",
                detail: "Image checks (ELA, EXIF) only",
                badge: "Model unavailable",
                variant: "neutral",
              },
              {
                name: "OCR extraction",
                detail: "Baseline OCR",
                badge: "Baseline",
                variant: "warning",
              },
              {
                name: "Geolocation",
                detail: "Active",
                badge: "Active",
                variant: "success",
              },
              {
                name: "Score fusion",
                detail: "Active",
                badge: "Active",
                variant: "success",
              },
            ]
          : [
              hasNlpRole
                ? {
                    name: "NLP classification",
                    detail: "Trained model loaded",
                    badge: "Ready",
                    variant: "success",
                  }
                : {
                    name: "NLP classification",
                    detail: "No trained model loaded",
                    badge: "Model unavailable",
                    variant: "neutral",
                  },
              hasVisionManipulation
                ? {
                    name: "Vision classification",
                    detail: "Trained model loaded",
                    badge: "Ready",
                    variant: "success",
                  }
                : hasAnyVisionClassifier
                  ? {
                      name: "Vision classification",
                      detail: "Deepfake baseline + ELA/EXIF",
                      badge: "Baseline",
                      variant: "warning",
                    }
                  : {
                      name: "Vision classification",
                      detail: "Image checks (ELA, EXIF) only",
                      badge: "Model unavailable",
                      variant: "neutral",
                    },
              {
                name: "OCR extraction",
                detail: "Active",
                badge: "Active",
                variant: "success",
              },
              {
                name: "Geolocation",
                detail: "Active",
                badge: "Active",
                variant: "success",
              },
              {
                name: "Score fusion",
                detail: "Active",
                badge: "Active",
                variant: "success",
              },
            ];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <Link
            to="/analyze/text"
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
          >
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            Analyze text
          </Link>
          <Link
            to="/analyze/url"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
            Analyze URL
          </Link>
          <Link
            to="/analyze/image"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <ImageIcon className="h-3.5 w-3.5" aria-hidden="true" />
            Analyze image
          </Link>
          <Link
            to="/analyze/video"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Film className="h-3.5 w-3.5" aria-hidden="true" />
            Analyze video
          </Link>
        </div>

        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            telemetry?.refresh();
            loadDashboard();
          }}
          isLoading={loading || connectionState === "checking"}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          Refresh
        </Button>
      </div>

      {error && (
        <ErrorAlert
          title="Couldn't load analysis counts"
          error={error}
          onRetry={loadDashboard}
        />
      )}

      {loading && !data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <CardSkeleton lines={2} />
          <CardSkeleton lines={2} />
          <CardSkeleton lines={2} />
          <CardSkeleton lines={2} />
        </div>
      )}

      {!loading && !error && data && data.total === 0 && (
        <EmptyState
          title="No analyses yet"
          description="Run your first analysis to see statistics here."
          icon={<Database className="h-5 w-5" aria-hidden="true" />}
        />
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total analyses"
          value={data ? String(data.total) : "—"}
        />
        <StatCard
          label="Text analyses"
          value={data ? String(data.text) : "—"}
          meta="Claims and articles"
        />
        <StatCard
          label="Image analyses"
          value={data ? String(data.imageTotal) : "—"}
          meta="Images, memes, screenshots"
        />
        <StatCard
          label="Video analyses"
          value={data ? String(data.video) : "—"}
          meta="Clips up to 60 s"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Analysis activity</CardTitle>
              <CardDescription>
                {data && data.total > data.sampleCount
                  ? `Last 7 days (latest ${data.sampleCount} analyses)`
                  : "Last 7 days"}
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {!data || data.activityBuckets.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                No activity yet.
              </p>
            ) : (
              <>
                <div className="flex flex-wrap gap-2">
                  <Badge variant="success">
                    Completed: {data.completedCount}
                  </Badge>
                  <Badge variant="warning">Partial: {data.partialCount}</Badge>
                  <Badge variant="danger">Failed: {data.failedCount}</Badge>
                </div>
                <ActivityTimelineChart
                  buckets={data.activityBuckets}
                  ariaLabel="7-day analysis activity"
                />
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Content types</CardTitle>
              <CardDescription>By input type.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {!data || data.total === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                No data yet.
              </p>
            ) : (
              <div className="grid gap-5 sm:grid-cols-[auto_1fr] sm:items-center">
                <DonutChart
                  segments={contentTypeDonut}
                  total={data.total}
                  ariaLabel="Content type distribution"
                />
                <DistributionBarList
                  items={contentTypeBars}
                  total={data.total}
                  ariaLabel="Content type breakdown"
                />
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Risk levels</CardTitle>
              <CardDescription>
                Assessment results across all analyses.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {!data || data.total === 0 || !data.classificationCounts ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {data && data.total > 0
                  ? "Breakdown unavailable."
                  : "No scored analyses yet."}
              </p>
            ) : (
              <DistributionBarList
                items={classificationBars}
                total={data.total}
                ariaLabel="Classification distribution"
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Model status</CardTitle>
              <CardDescription>
                Backend and module availability.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="space-y-2.5">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2 dark:border-slate-800">
                <span className="text-slate-600 dark:text-slate-400">
                  API server
                </span>
                <span className="inline-flex items-center gap-1.5 font-medium text-slate-900 dark:text-slate-100">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      apiStatus === "ok"
                        ? "bg-emerald-500"
                        : apiStatus === "warn"
                          ? "bg-amber-500"
                          : apiStatus === "error"
                            ? "bg-rose-500"
                            : "bg-slate-400"
                    }`}
                    aria-hidden="true"
                  />
                  {health
                    ? `Connected (v${health.version} · ${health.environment})`
                    : connectionState === "checking"
                      ? "Checking"
                      : "Offline"}
                </span>
              </div>

              <div className="flex items-center justify-between border-b border-slate-200 pb-2 dark:border-slate-800">
                <span className="text-slate-600 dark:text-slate-400">
                  Database
                </span>
                <span className="tabular-nums font-medium text-slate-900 dark:text-slate-100">
                  {dbConnected
                    ? `Connected (${formatLatency(readiness?.checks.database_latency_ms)})`
                    : "Unavailable"}
                </span>
              </div>

              <div className="flex items-center justify-between border-b border-slate-200 pb-2 dark:border-slate-800">
                <span className="text-slate-600 dark:text-slate-400">
                  Registered models
                </span>
                <span className="font-medium text-slate-900 dark:text-slate-100">
                  {registryLoaded
                    ? `${modelsRegistered} registered`
                    : "Registry missing"}
                </span>
              </div>
            </div>

            <ul className="space-y-2">
              {moduleReadinessRows.map((row) => (
                <li
                  key={row.name}
                  className="flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-slate-800 dark:text-slate-200">
                      {row.name}
                    </p>
                    <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                      {row.detail}
                    </p>
                  </div>
                  <Badge variant={row.variant} className="shrink-0">
                    {row.badge}
                  </Badge>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>

      <Card padding="none">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div>
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Recent analyses
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Latest completed and partial runs.
            </p>
          </div>
          <Link
            to="/history"
            className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:underline dark:text-sky-400"
          >
            All history
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {!data || data.recent.length === 0 ? (
          <div className="p-5">
            <EmptyState
              title="No recent activity"
              description="Submit text, an image, or a video to get started."
            />
          </div>
        ) : (
          <ul className="divide-y divide-slate-200 dark:divide-slate-800">
            {data.recent.map((item) => {
              const itemCredibility =
                item.overall_risk_score !== null
                  ? Math.max(0, Math.min(1, 1 - item.overall_risk_score))
                  : null;
              return (
                <li
                  key={item.analysis_id}
                  className="flex flex-col gap-2 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline" className="capitalize">
                        {item.input_type}
                      </Badge>
                      <Badge variant="outline" className="capitalize">
                        {item.status}
                      </Badge>
                      <RiskTierBadge tier={item.risk_tier} />
                      <span className="text-[11px] text-slate-500 dark:text-slate-400">
                        {formatTimestamp(item.created_at)}
                      </span>
                    </div>
                    <Link
                      to={`/results/${encodeURIComponent(item.analysis_id)}`}
                      className="block truncate text-sm font-medium text-slate-900 hover:text-sky-700 dark:text-slate-100 dark:hover:text-sky-400"
                    >
                      {item.title_or_snippet || item.analysis_id}
                    </Link>
                  </div>

                  <div className="flex shrink-0 items-center gap-4 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                    <span>
                      Credibility{" "}
                      {itemCredibility !== null
                        ? formatScorePercent(itemCredibility)
                        : "Unavailable"}
                    </span>
                    <span>
                      Risk {formatScorePercent(item.overall_risk_score)}
                    </span>
                    <Link
                      to={`/results/${encodeURIComponent(item.analysis_id)}`}
                      className="font-medium text-sky-700 hover:underline dark:text-sky-400"
                    >
                      Open
                    </Link>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
