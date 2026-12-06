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
  ok: "bg-emerald-600 dark:bg-emerald-400",
  warn: "bg-amber-600 dark:bg-amber-400",
  error: "bg-rose-600 dark:bg-rose-400",
  neutral: "bg-ink-muted",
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
        <span className="text-xs font-medium text-ink-muted">{label}</span>
        {icon && (
          <span className="text-ink-muted" aria-hidden="true">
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
        <span className="tabular-nums font-mono text-lg font-semibold tracking-tight text-ink">
          {value}
        </span>
      </div>
      {meta && (
        <p className="mt-1.5 text-[11px] leading-snug text-ink-muted">{meta}</p>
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
          className="stroke-border-subtle"
        />
        {isEvaluated && (
          <path
            d="M 13 55 A 42 42 0 0 1 97 55"
            fill="none"
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            className="stroke-accent transition-[stroke-dashoffset] duration-300"
          />
        )}
        <text
          x="55"
          y="48"
          textAnchor="middle"
          className="fill-ink font-mono text-sm font-semibold tabular-nums"
        >
          {isEvaluated ? `${percent}%` : "—"}
        </text>
      </svg>
      <span className="mt-1 text-xs font-medium text-ink-secondary">
        {label}
      </span>
      <span className="font-mono text-[11px] tabular-nums text-ink-muted">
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
  low: "bg-emerald-600 dark:bg-emerald-400",
  moderate: "bg-amber-600 dark:bg-amber-400",
  high: "bg-rose-600 dark:bg-rose-400",
  inconclusive: "bg-ink-muted",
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
        <span className="font-medium text-ink-secondary">{label}</span>
        <span className="tabular-nums font-mono text-[11px] text-ink-muted">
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
        className="relative h-2.5 w-full overflow-hidden rounded-full bg-elevated"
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
      <div className="flex justify-between text-[10px] text-ink-muted">
        <span>Low</span>
        <span>Moderate</span>
        <span>High</span>
      </div>
    </div>
  );
}

export type ChartTone =
  "teal" | "sky" | "amber" | "emerald" | "rose" | "slate" | "cobalt" | "stone";

const TONE_BG_CLASSES: Record<ChartTone, string> = {
  teal: "bg-accent",
  cobalt: "bg-accent",
  sky: "bg-blue-500 dark:bg-blue-400",
  amber: "bg-amber-600 dark:bg-amber-400",
  emerald: "bg-emerald-600 dark:bg-emerald-400",
  rose: "bg-rose-600 dark:bg-rose-400",
  slate: "bg-stone-500 dark:bg-stone-400",
  stone: "bg-stone-500 dark:bg-stone-400",
};

const TONE_STROKE_CLASSES: Record<ChartTone, string> = {
  teal: "stroke-accent",
  cobalt: "stroke-accent",
  sky: "stroke-blue-500 dark:stroke-blue-400",
  amber: "stroke-amber-600 dark:stroke-amber-400",
  emerald: "stroke-emerald-600 dark:stroke-emerald-400",
  rose: "stroke-rose-600 dark:stroke-rose-400",
  slate: "stroke-stone-500 dark:stroke-stone-400",
  stone: "stroke-stone-500 dark:stroke-stone-400",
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
      <p className={cn("text-xs text-ink-muted", className)}>{emptyMessage}</p>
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
        const tone = item.tone ?? "cobalt";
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
                <span className="truncate font-medium text-ink">
                  {item.label}
                </span>
                {item.sublabel && (
                  <span className="truncate text-[11px] text-ink-muted">
                    {item.sublabel}
                  </span>
                )}
              </div>
              <span className="shrink-0 tabular-nums font-mono text-[11px] text-ink-secondary">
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
              className="h-2 w-full overflow-hidden rounded-full bg-elevated"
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
          className="stroke-border-subtle"
        />
        {denominator > 0 &&
          positiveSegments.map((segment) => {
            const fraction = segment.count / denominator;
            const dashLength = fraction * circumference;
            const dashOffset = -cumulativeFraction * circumference;
            cumulativeFraction += fraction;
            const tone = segment.tone ?? "cobalt";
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
          className="fill-ink font-mono text-xs font-semibold tabular-nums"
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
      <p className={cn("text-xs text-ink-muted", className)}>{emptyMessage}</p>
    );
  }

  return (
    <div className={cn("space-y-3", className)}>
      <ul
        role="list"
        aria-label={ariaLabel}
        className="grid h-36 grid-cols-7 items-end gap-2 border-b border-border-subtle pb-2"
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
              <div className="flex h-24 w-full max-w-[34px] items-end justify-center rounded-md bg-elevated p-0.5">
                {bucket.total > 0 && (
                  <div
                    className="flex w-full flex-col-reverse overflow-hidden rounded-sm"
                    style={{ height: `${Math.max(10, barHeightPct)}%` }}
                  >
                    {bucket.completed > 0 && (
                      <div
                        className="w-full bg-emerald-600 dark:bg-emerald-400"
                        style={{
                          height: `${(bucket.completed / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                    {bucket.partial > 0 && (
                      <div
                        className="w-full bg-amber-600 dark:bg-amber-400"
                        style={{
                          height: `${(bucket.partial / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                    {bucket.failed > 0 && (
                      <div
                        className="w-full bg-rose-600 dark:bg-rose-400"
                        style={{
                          height: `${(bucket.failed / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                    {otherCount > 0 && (
                      <div
                        className="w-full bg-accent"
                        style={{
                          height: `${(otherCount / bucket.total) * 100}%`,
                        }}
                      />
                    )}
                  </div>
                )}
              </div>
              <span className="truncate font-mono text-[10px] tabular-nums text-ink-muted">
                {bucket.label}
              </span>
            </li>
          );
        })}
      </ul>

      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-secondary">
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400"
            aria-hidden="true"
          />
          Completed
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full bg-amber-600 dark:bg-amber-400"
            aria-hidden="true"
          />
          Partial
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-full bg-rose-600 dark:bg-rose-400"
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
        <span className="font-medium text-ink-secondary">{label}</span>
        <span
          className={cn(
            "tabular-nums text-[11px]",
            isEvaluated ? "font-mono text-ink" : "text-ink-muted",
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
        className="h-1.5 w-full overflow-hidden rounded-full bg-elevated"
      >
        {isEvaluated && (
          <div
            className={cn(
              "h-full rounded-full transition-all duration-300",
              unavailable
                ? "bg-ink-muted"
                : clamped >= 0.8
                  ? "bg-emerald-600 dark:bg-emerald-400"
                  : clamped >= 0.5
                    ? "bg-accent"
                    : "bg-amber-600 dark:bg-amber-400",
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
  tone?: "teal" | "sky" | "amber" | "emerald" | "slate" | "cobalt" | "stone";
}

const SEGMENT_TONES: Record<
  NonNullable<ModalityWeightSegment["tone"]>,
  string
> = {
  teal: "bg-accent",
  cobalt: "bg-accent",
  sky: "bg-blue-500 dark:bg-blue-400",
  amber: "bg-amber-600 dark:bg-amber-400",
  emerald: "bg-emerald-600 dark:bg-emerald-400",
  slate: "bg-stone-500 dark:bg-stone-400",
  stone: "bg-stone-500 dark:bg-stone-400",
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
        <span className="font-medium text-ink-secondary">{label}</span>
        {roundedTotal !== 100 && (
          <span className="tabular-nums font-mono text-[11px] text-ink-muted">
            {total > 0 ? `${roundedTotal}%` : "No active weights"}
          </span>
        )}
      </div>
      <div
        className="flex h-2.5 w-full overflow-hidden rounded-full bg-elevated"
        aria-label={label}
      >
        {total > 0 &&
          items.map((item) => {
            const widthPct = (Math.max(0, item.weight) / total) * 100;
            const tone = item.tone ?? "cobalt";
            return (
              <div
                key={item.modality}
                className={cn(
                  "h-full transition-all duration-300",
                  item.active === false ? "bg-ink-muted" : SEGMENT_TONES[tone],
                )}
                style={{ width: `${widthPct}%` }}
                title={`${item.modality}: ${Math.round(item.weight * 100)}%`}
              />
            );
          })}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-secondary">
        {items.map((item) => {
          const tone = item.tone ?? "cobalt";
          return (
            <span
              key={item.modality}
              className="inline-flex items-center gap-1.5"
            >
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  item.active === false ? "bg-ink-muted" : SEGMENT_TONES[tone],
                )}
                aria-hidden="true"
              />
              <span>{item.modality}</span>
              <span className="tabular-nums font-mono text-ink-muted">
                {Math.round(item.weight * 100)}%
              </span>
            </span>
          );
        })}
      </div>
    </div>
  );
}
