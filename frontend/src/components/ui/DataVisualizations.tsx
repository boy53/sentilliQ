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

export function ConfidenceGauge({
  value,
  label = "Confidence",
  size = 112,
  className,
}: ConfidenceGaugeProps) {
  const isEvaluated =
    value !== null && !Number.isNaN(value) && Number.isFinite(value);
  const clamped = isEvaluated ? Math.max(0, Math.min(1, value)) : 0;
  const percent = isEvaluated ? Math.round(clamped * 100) : 0;

  const radius = 42;
  const circumference = Math.PI * radius;
  const strokeDashoffset = circumference * (1 - clamped);

  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={isEvaluated ? percent : undefined}
      aria-valuetext={isEvaluated ? `${percent}%` : "Not evaluated"}
      className={cn("inline-flex flex-col items-center", className)}
    >
      <svg
        width={size}
        height={Math.round(size * 0.62)}
        viewBox="0 0 110 68"
        aria-hidden="true"
      >
        <path
          d="M 13 55 A 42 42 0 0 1 97 55"
          fill="none"
          strokeWidth="9"
          strokeLinecap="round"
          className="stroke-slate-200 dark:stroke-slate-800"
        />
        {isEvaluated && (
          <path
            d="M 13 55 A 42 42 0 0 1 97 55"
            fill="none"
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            className="stroke-teal-600 transition-[stroke-dashoffset] duration-300 dark:stroke-teal-400"
          />
        )}
        <text
          x="55"
          y="48"
          textAnchor="middle"
          className="fill-slate-900 text-sm font-semibold dark:fill-slate-100"
        >
          {isEvaluated ? `${percent}%` : "—"}
        </text>
      </svg>
      <span className="mt-1 text-xs font-medium text-slate-600 dark:text-slate-300">
        {label}
      </span>
      <span className="text-[11px] text-slate-500 dark:text-slate-400">
        {isEvaluated ? formatScorePercent(clamped) : "Not evaluated"}
      </span>
    </div>
  );
}

export interface RiskSpectrumBarProps {
  score: number | null;
  riskTier?: RiskTier | null;
  label?: string;
  className?: string;
}

const SPECTRUM_FILL: Record<RiskTier, string> = {
  low: "bg-emerald-500",
  moderate: "bg-amber-500",
  high: "bg-rose-500",
  inconclusive: "bg-slate-400",
};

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
        className="relative h-2.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
      >
        {isEvaluated && (
          <div
            className={cn(
              "h-full rounded-full transition-all duration-300",
              SPECTRUM_FILL[inferredTier],
            )}
            style={{ width: `${percent}%` }}
          />
        )}
      </div>
      <div className="flex justify-between text-[10px] text-slate-400 dark:text-slate-500">
        <span>Low</span>
        <span>Moderate</span>
        <span>High</span>
      </div>
    </div>
  );
}

export type ChartTone = "teal" | "sky" | "amber" | "emerald" | "rose" | "slate";

const TONE_BG_CLASSES: Record<ChartTone, string> = {
  teal: "bg-teal-600",
  sky: "bg-sky-500",
  amber: "bg-amber-500",
  emerald: "bg-emerald-500",
  rose: "bg-rose-500",
  slate: "bg-slate-400",
};

const TONE_STROKE_CLASSES: Record<ChartTone, string> = {
  teal: "stroke-teal-600",
  sky: "stroke-sky-500",
  amber: "stroke-amber-500",
  emerald: "stroke-emerald-500",
  rose: "stroke-rose-500",
  slate: "stroke-slate-400",
};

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
        const tone = item.tone ?? "teal";
        const valueText = `${safeCount} of ${total} (${pct.toFixed(1)}%)`;

        return (
          <li key={item.id} className="space-y-1.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className={cn(
                    "h-2 w-2 shrink-0 rounded-full",
                    TONE_BG_CLASSES[tone],
                  )}
                  aria-hidden="true"
                />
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
                className={cn(
                  "h-full rounded-full transition-all duration-300",
                  TONE_BG_CLASSES[tone],
                )}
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

export function DonutChart({
  segments,
  total,
  unitLabel = "total",
  ariaLabel,
  size = 132,
  className,
}: DonutChartProps) {
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const positiveSegments = segments.filter((s) => s.count > 0);
  const sumPositive = positiveSegments.reduce((acc, s) => acc + s.count, 0);
  const denominator = total > 0 ? total : sumPositive;

  let cumulativeFraction = 0;
  const summary =
    positiveSegments.length > 0
      ? positiveSegments.map((s) => `${s.label}: ${s.count}`).join(", ")
      : "No records";

  return (
    <div className={cn("inline-flex flex-col items-center", className)}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 120 120"
        role="img"
        aria-label={`${ariaLabel} (${summary})`}
      >
        <circle
          cx="60"
          cy="60"
          r={radius}
          fill="none"
          strokeWidth="14"
          className="stroke-slate-200 dark:stroke-slate-800"
        />
        {denominator > 0 &&
          positiveSegments.map((segment) => {
            const fraction = segment.count / denominator;
            const dashLength = fraction * circumference;
            const dashOffset = -cumulativeFraction * circumference;
            cumulativeFraction += fraction;
            const tone = segment.tone ?? "teal";
            return (
              <circle
                key={segment.id}
                cx="60"
                cy="60"
                r={radius}
                fill="none"
                strokeWidth="14"
                strokeDasharray={`${dashLength} ${circumference}`}
                strokeDashoffset={dashOffset}
                transform="rotate(-90 60 60)"
                className={cn(
                  "transition-[stroke-dasharray,stroke-dashoffset] duration-300",
                  TONE_STROKE_CLASSES[tone],
                )}
              />
            );
          })}
        <text
          x="60"
          y="64"
          textAnchor="middle"
          className="fill-slate-900 text-xs font-semibold dark:fill-slate-100"
        >
          {total} {unitLabel}
        </text>
      </svg>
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
    <div className={cn("space-y-3", className)}>
      <ul
        role="list"
        aria-label={ariaLabel}
        className="grid h-36 grid-cols-7 items-end gap-2 border-b border-slate-200 pb-2 dark:border-slate-800"
      >
        {buckets.map((bucket) => {
          const otherCount = Math.max(
            0,
            bucket.total - bucket.completed - bucket.partial - bucket.failed,
          );
          const barHeightPct =
            maxCount > 0 ? Math.round((bucket.total / maxCount) * 100) : 0;
          const labelDesc = `${bucket.label}: ${bucket.total} analyses (${bucket.completed} completed, ${bucket.partial} partial, ${bucket.failed} failed)`;

          return (
            <li
              key={bucket.dateKey}
              aria-label={labelDesc}
              title={labelDesc}
              className="flex h-full flex-col items-center justify-end gap-1.5"
            >
              <span className="sr-only">{labelDesc}</span>
              <div className="flex h-24 w-full max-w-[34px] items-end justify-center rounded-md bg-slate-100 p-0.5 dark:bg-slate-800/60">
                {bucket.total > 0 && (
                  <div
                    className="flex w-full flex-col-reverse overflow-hidden rounded-sm"
                    style={{ height: `${Math.max(10, barHeightPct)}%` }}
                  >
                    {bucket.completed > 0 && (
                      <div
                        className="w-full bg-emerald-500"
                        style={{
                          height: `${(bucket.completed / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                    {bucket.partial > 0 && (
                      <div
                        className="w-full bg-amber-500"
                        style={{
                          height: `${(bucket.partial / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                    {bucket.failed > 0 && (
                      <div
                        className="w-full bg-rose-500"
                        style={{
                          height: `${(bucket.failed / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                    {otherCount > 0 && (
                      <div
                        className="w-full bg-sky-500"
                        style={{
                          height: `${(otherCount / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                  </div>
                )}
              </div>
              <span className="truncate text-[10px] tabular-nums text-slate-500 dark:text-slate-400">
                {bucket.label}
              </span>
            </li>
          );
        })}
      </ul>

      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-600 dark:text-slate-400">
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full bg-emerald-500"
            aria-hidden="true"
          />
          Completed
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full bg-amber-500"
            aria-hidden="true"
          />
          Partial
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full bg-rose-500"
            aria-hidden="true"
          />
          Failed
        </span>
      </div>
    </div>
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
              "h-full rounded-full transition-all duration-300",
              unavailable
                ? "bg-slate-400"
                : clamped >= 0.8
                  ? "bg-emerald-500"
                  : clamped >= 0.5
                    ? "bg-sky-500"
                    : "bg-amber-500",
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
  tone?: "teal" | "sky" | "amber" | "emerald" | "slate";
}

const SEGMENT_TONES: Record<
  NonNullable<ModalityWeightSegment["tone"]>,
  string
> = {
  teal: "bg-teal-600",
  sky: "bg-sky-500",
  amber: "bg-amber-500",
  emerald: "bg-emerald-500",
  slate: "bg-slate-400",
};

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
        className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
        aria-label={label}
      >
        {total > 0 &&
          items.map((item) => {
            const widthPct = (Math.max(0, item.weight) / total) * 100;
            const tone = item.tone ?? "teal";
            return (
              <div
                key={item.modality}
                className={cn(
                  "h-full transition-all duration-300",
                  item.active === false
                    ? "bg-slate-300 dark:bg-slate-700"
                    : SEGMENT_TONES[tone],
                )}
                style={{ width: `${widthPct}%` }}
                title={`${item.modality}: ${Math.round(item.weight * 100)}%`}
              />
            );
          })}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-600 dark:text-slate-400">
        {items.map((item) => {
          const tone = item.tone ?? "teal";
          return (
            <span
              key={item.modality}
              className="inline-flex items-center gap-1.5"
            >
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  item.active === false ? "bg-slate-400" : SEGMENT_TONES[tone],
                )}
                aria-hidden="true"
              />
              <span>{item.modality}</span>
              <span className="tabular-nums font-mono text-slate-500 dark:text-slate-400">
                {Math.round(item.weight * 100)}%
              </span>
            </span>
          );
        })}
      </div>
    </div>
  );
}
