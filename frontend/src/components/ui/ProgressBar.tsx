import { cn } from "../../utils";

export interface ProgressBarProps {
  value: number;
  label: string;
  detail?: string;
  indeterminate?: boolean;
  className?: string;
}

export function ProgressBar({
  value,
  label,
  detail,
  indeterminate = false,
  className,
}: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(value)));

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium text-ink-secondary">{label}</span>
        <span className="tabular-nums font-mono text-[11px] text-ink-muted">
          {detail ?? `${clamped}%`}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={indeterminate ? undefined : clamped}
        className="h-2 w-full overflow-hidden rounded-full bg-elevated"
      >
        <div
          className={cn(
            "h-full rounded-full bg-accent transition-all duration-200",
            indeterminate && "w-1/2",
          )}
          style={indeterminate ? undefined : { width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}
