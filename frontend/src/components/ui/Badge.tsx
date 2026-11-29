import type { HTMLAttributes } from "react";
import type { ModuleStatus, RiskTier } from "../../types";
import { cn, formatModuleStatus, formatRiskTierLabel } from "../../utils";

export type BadgeVariant =
  "neutral" | "info" | "success" | "warning" | "danger" | "outline";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  dot?: boolean;
}

const BADGE_VARIANTS: Record<BadgeVariant, string> = {
  neutral:
    "border-slate-200 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300",
  info: "border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-300",
  success:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300",
  warning:
    "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300",
  danger:
    "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300",
  outline:
    "border-slate-300 bg-transparent text-slate-700 dark:border-slate-700 dark:text-slate-300",
};

const DOT_COLORS: Record<BadgeVariant, string> = {
  neutral: "bg-slate-500",
  info: "bg-indigo-500",
  success: "bg-emerald-500",
  warning: "bg-amber-500",
  danger: "bg-rose-500",
  outline: "bg-slate-400",
};

export function Badge({
  className,
  variant = "neutral",
  dot = false,
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        BADGE_VARIANTS[variant],
        className,
      )}
      {...props}
    >
      {dot && (
        <span
          className={cn("h-1.5 w-1.5 rounded-full", DOT_COLORS[variant])}
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  );
}

const RISK_TIER_BADGE_MAP: Record<RiskTier, BadgeVariant> = {
  low: "success",
  moderate: "warning",
  high: "danger",
  inconclusive: "neutral",
};

export function RiskTierBadge({
  tier,
  className,
}: {
  tier: RiskTier | null | undefined;
  className?: string;
}) {
  const variant: BadgeVariant = tier ? RISK_TIER_BADGE_MAP[tier] : "outline";
  return (
    <Badge variant={variant} className={className}>
      {formatRiskTierLabel(tier)}
    </Badge>
  );
}

const MODULE_STATUS_BADGE_MAP: Record<ModuleStatus, BadgeVariant> = {
  success: "success",
  low_confidence: "warning",
  processing: "info",
  unavailable_model: "neutral",
  insufficient_input: "outline",
  missing_results: "outline",
  failure: "danger",
};

export function ModuleStatusBadge({
  status,
  className,
}: {
  status: ModuleStatus;
  className?: string;
}) {
  return (
    <Badge variant={MODULE_STATUS_BADGE_MAP[status]} className={className}>
      {formatModuleStatus(status)}
    </Badge>
  );
}
