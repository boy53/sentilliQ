import type { ReactNode } from "react";
import type { RiskTier } from "../../types";
import { cn, formatScorePercent } from "../../utils";
import { Card } from "./Card";

export type StatStatus = "ok" | "warn" | "error" | "neutral";

export interface StatCardProps {
  label: string;
  value: string;
  meta?: string;
  icon?: ReactNode;
  status?: StatStatus;
  className?: string;
}

const STATUS_DOT_CLASSES: Record<StatStatus, string> = {
  ok: "bg-emerald-500",
  warn: "bg-amber-500",
  error: "bg-rose-500",
  neutral: "bg-slate-400",
};

export function StatCard({
  label,
  value,
  meta,
  icon,
  status,
  className,
}: StatCardProps) {
  return (
    <Card
      padding="sm"
      className={cn("flex flex-col justify-between", className)}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
          {label}
        </span>
        {icon && (
          <span className="text-slate-400" aria-hidden="true">
            {icon}
          </span>
        )}
      </div>
      <div className="mt-2.5 flex items-center gap-2">
        {status && (
          <span
            className={cn(
              "h-2 w-2 shrink-0 rounded-full",
              STATUS_DOT_CLASSES[status],
            )}
            aria-hidden="true"
          />
        )}
        <span className="tabular-nums text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          {value}
        </span>
      </div>
      {meta && (
        <p className="mt-1.5 text-[11px] leading-snug text-slate-500 dark:text-slate-400">
          {meta}
        </p>
      )}
    </Card>
  );
}

export interface ConfidenceGaugeProps {
  value: number | null;
  label?: string;
  size?: number;
  className?: string;
}

/** Plain confidence readout: a number and a single neutral bar. */
export function ConfidenceGauge({
  value,
  label = "Confidence",
  className,
}: ConfidenceGaugeProps) {
  const isEvaluated =
    value !== null && !Number.isNaN(value) && Number.isFinite(value);
  const clamped = isEvaluated ? Math.max(0, Math.min(1, value)) : 0;
  const percent = isEvaluated ? Math.round(clamped * 100) : 0;

  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={isEvaluated ? percent : undefined}
      aria-valuetext={isEvaluated ? `${percent}%` : "Not evaluated"}
      className={cn("w-40 space-y-1.5", className)}
    >
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
          {label}
        </span>
        <span className="tabular-nums text-lg font-semibold text-slate-900 dark:text-slate-100">
          {isEvaluated ? `${percent}%` : "—"}
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
        {isEvaluated && (
          <div
            className="h-full rounded-full bg-slate-900 dark:bg-white"
            style={{ width: `${percent}%` }}
          />
        )}
      </div>
      <p className="text-[11px] text-slate-500 dark:text-slate-400">
        {isEvaluated ? formatScorePercent(clamped) : "Not evaluated"}
      </p>
    </div>
  );
}

export interface RiskSpectrumBarProps {
  score: number | null;
  riskTier?: RiskTier | null;
  label?: string;
  className?: string;
}

export function RiskSpectrumBar({
  score,
  riskTier,
  label = "Risk score",
  className,
}: RiskSpectrumBarProps) {
  const isEvaluated =
    score !== null && !Number.isNaN(score) && Number.isFinite(score);
  const clamped = isEvaluated ? Math.max(0, Math.min(1, score)) : 0;
  const percent = isEvaluated ? Math.round(clamped * 100) : 0;

  const inferredTier: RiskTier =
    riskTier ?? (clamped < 0.35 ? "low" : clamped < 0.65 ? "moderate" : "high");

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium text-slate-700 dark:text-slate-300">
          {label}
        </span>
        <span className="tabular-nums font-mono text-[11px] text-slate-500 dark:text-slate-400">
          {isEvaluated ? formatScorePercent(clamped) : "No score"}
        </span>
      </div>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={isEvaluated ? percent : undefined}
        aria-valuetext={isEvaluated ? `${percent}%` : "No score"}
        className="relative h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
      >
        {isEvaluated && (
          <div
            className="h-full rounded-full bg-slate-900 dark:bg-white"
            style={{ width: `${percent}%` }}
          />
        )}
      </div>
      <div className="flex justify-between text-[10px] text-slate-400 dark:text-slate-500">
        <span>Low</span>
        <span>Moderate</span>
        <span>High</span>
      </div>
      <p className="sr-only">Risk tier: {inferredTier}</p>
    </div>
  );
}

export type ChartTone =
  "indigo" | "sky" | "amber" | "emerald" | "rose" | "slate";

/** All tones render the same neutral fill; the type stays for callers. */
const TONE_BAR_CLASS = "bg-slate-900 dark:bg-white";

export interface DistributionBarItem {
  id: string;
  label: string;
  sublabel?: string;
  count: number;
  tone?: ChartTone;
}

export interface DistributionBarListProps {
  items: DistributionBarItem[];
  total: number;
  ariaLabel: string;
  emptyMessage?: string;
  className?: string;
}

export function DistributionBarList({
  items,
  total,
  ariaLabel,
  emptyMessage = "No records available.",
  className,
}: DistributionBarListProps) {
  if (total <= 0) {
    return (
      <p
        className={cn("text-xs text-slate-500 dark:text-slate-400", className)}
      >
        {emptyMessage}
      </p>
    );
  }

  return (
    <ul
      role="list"
      aria-label={ariaLabel}
      className={cn("space-y-3", className)}
    >
      {items.map((item) => {
        const safeCount = Math.max(0, item.count);
        const pct = total > 0 ? Math.min(100, (safeCount / total) * 100) : 0;
        const roundedPct = Math.round(pct);
        const valueText = `${safeCount} of ${total} (${pct.toFixed(1)}%)`;

        return (
          <li key={item.id} className="space-y-1.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex min-w-0 items-center gap-2">
                <span className="truncate font-medium text-slate-800 dark:text-slate-200">
                  {item.label}
                </span>
                {item.sublabel && (
                  <span className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                    {item.sublabel}
                  </span>
                )}
              </div>
              <span className="shrink-0 tabular-nums font-mono text-[11px] text-slate-600 dark:text-slate-300">
                {safeCount} ({pct.toFixed(1)}%)
              </span>
            </div>
            <div
              role="meter"
              aria-label={item.label}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={roundedPct}
              aria-valuetext={valueText}
              className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
            >
              <div
                className={cn("h-full rounded-full", TONE_BAR_CLASS)}
                style={{ width: `${pct}%` }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export interface DonutSegment {
  id: string;
  label: string;
  count: number;
  tone?: ChartTone;
}

export interface DonutChartProps {
  segments: DonutSegment[];
  total: number;
  unitLabel?: string;
  ariaLabel: string;
  size?: number;
  className?: string;
}

/** Plain list replacement for the donut chart: label and count per segment. */
export function DonutChart({
  segments,
  total,
  unitLabel = "total",
  ariaLabel,
  className,
}: DonutChartProps) {
  const positiveSegments = segments.filter((s) => s.count > 0);
  const summary =
    positiveSegments.length > 0
      ? positiveSegments.map((s) => `${s.label}: ${s.count}`).join(", ")
      : "No records";

  return (
    <div className={cn("space-y-2", className)} aria-label={ariaLabel}>
      <p className="tabular-nums text-sm font-semibold text-slate-900 dark:text-slate-100">
        {total} {unitLabel}
      </p>
      <ul className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
        {positiveSegments.map((segment) => (
          <li
            key={segment.id}
            className="flex items-center justify-between gap-2"
          >
            <span>{segment.label}</span>
            <span className="tabular-nums font-mono text-[11px]">
              {segment.count}
              {total > 0
                ? ` (${((segment.count / total) * 100).toFixed(1)}%)`
                : ""}
            </span>
          </li>
        ))}
        {positiveSegments.length === 0 && <li>{summary}</li>}
      </ul>
    </div>
  );
}

export interface ActivityDayBucket {
  dateKey: string;
  label: string;
  total: number;
  completed: number;
  partial: number;
  failed: number;
}

export interface ActivityTimelineChartProps {
  buckets: ActivityDayBucket[];
  ariaLabel: string;
  emptyMessage?: string;
  className?: string;
}

/** Plain 7-day list instead of a stacked bar chart. */
export function ActivityTimelineChart({
  buckets,
  ariaLabel,
  emptyMessage = "No analysis activity recorded yet.",
  className,
}: ActivityTimelineChartProps) {
  const maxCount = Math.max(0, ...buckets.map((b) => b.total));

  if (buckets.length === 0 || maxCount === 0) {
    return (
      <p
        className={cn("text-xs text-slate-500 dark:text-slate-400", className)}
      >
        {emptyMessage}
      </p>
    );
  }

  return (
    <ul
      role="list"
      aria-label={ariaLabel}
      className={cn(
        "divide-y divide-slate-200 text-xs dark:divide-slate-800",
        className,
      )}
    >
      {buckets.map((bucket) => (
        <li
          key={bucket.dateKey}
          className="flex items-center justify-between gap-2 py-2 first:pt-0 last:pb-0"
        >
          <span className="font-medium text-slate-800 dark:text-slate-200">
            {bucket.label}
          </span>
          <span className="tabular-nums text-slate-500 dark:text-slate-400">
            {bucket.total} {bucket.total === 1 ? "analysis" : "analyses"}
            {` (${bucket.completed} completed, ${bucket.partial} partial, ${bucket.failed} failed)`}
          </span>
        </li>
      ))}
    </ul>
  );
}

export interface ModuleConfidenceBarProps {
  label: string;
  confidence: number | null;
  statusText: string;
  unavailable?: boolean;
  className?: string;
}

export function ModuleConfidenceBar({
  label,
  confidence,
  statusText,
  unavailable = false,
  className,
}: ModuleConfidenceBarProps) {
  const isEvaluated =
    confidence !== null &&
    !Number.isNaN(confidence) &&
    Number.isFinite(confidence);
  const clamped = isEvaluated ? Math.max(0, Math.min(1, confidence)) : 0;
  const percent = isEvaluated ? Math.round(clamped * 100) : 0;
  const displayValue = isEvaluated ? formatScorePercent(clamped) : statusText;

  return (
    <div className={cn("space-y-1", className)}>
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium text-slate-700 dark:text-slate-300">
          {label}
        </span>
        <span
          className={cn(
            "tabular-nums text-[11px]",
            isEvaluated
              ? "font-mono text-slate-700 dark:text-slate-200"
              : "text-slate-500 dark:text-slate-400",
          )}
        >
          {displayValue}
        </span>
      </div>
      <div
        role="meter"
        aria-label={`${label} confidence`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={isEvaluated ? percent : undefined}
        aria-valuetext={displayValue}
        className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
      >
        {isEvaluated && (
          <div
            className={cn(
              "h-full rounded-full",
              unavailable ? "bg-slate-400" : "bg-slate-900 dark:bg-white",
            )}
            style={{ width: `${percent}%` }}
          />
        )}
      </div>
    </div>
  );
}

export interface ModalityWeightSegment {
  modality: string;
  weight: number;
  active?: boolean;
  tone?: "indigo" | "sky" | "amber" | "emerald" | "slate";
}

const WEIGHT_SHADES: readonly string[] = [
  "bg-slate-900 dark:bg-white",
  "bg-slate-500",
  "bg-slate-400",
  "bg-slate-300 dark:bg-slate-600",
  "bg-slate-200 dark:bg-slate-700",
];

export function ModalityWeightBar({
  items,
  label = "Weights",
  className,
}: {
  items: ModalityWeightSegment[];
  label?: string;
  className?: string;
}) {
  const total = items.reduce((acc, item) => acc + Math.max(0, item.weight), 0);
  const roundedTotal = Math.round(total * 100);

  return (
    <div className={cn("space-y-2", className)}>
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-slate-700 dark:text-slate-300">
          {label}
        </span>
        {roundedTotal !== 100 && (
          <span className="tabular-nums font-mono text-[11px] text-slate-500 dark:text-slate-400">
            {total > 0 ? `${roundedTotal}%` : "No active weights"}
          </span>
        )}
      </div>
      <div
        className="flex h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
        aria-label={label}
      >
        {total > 0 &&
          items.map((item, index) => {
            const widthPct = (Math.max(0, item.weight) / total) * 100;
            return (
              <div
                key={item.modality}
                className={cn(
                  "h-full",
                  item.active === false
                    ? "bg-slate-300 dark:bg-slate-700"
                    : WEIGHT_SHADES[index % WEIGHT_SHADES.length],
                )}
                style={{ width: `${widthPct}%` }}
                title={`${item.modality}: ${Math.round(item.weight * 100)}%`}
              />
            );
          })}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-600 dark:text-slate-400">
        {items.map((item, index) => (
          <span
            key={item.modality}
            className="inline-flex items-center gap-1.5"
          >
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                item.active === false
                  ? "bg-slate-400"
                  : WEIGHT_SHADES[index % WEIGHT_SHADES.length],
              )}
              aria-hidden="true"
            />
            <span>{item.modality}</span>
            <span className="tabular-nums font-mono text-slate-500 dark:text-slate-400">
              {Math.round(item.weight * 100)}%
            </span>
          </span>
        ))}
      </div>
    </div>
  );
}
