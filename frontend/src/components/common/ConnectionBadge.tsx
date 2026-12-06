import { RefreshCw } from "lucide-react";
import type { BackendConnectionState } from "../../hooks";
import { cn } from "../../utils";

export interface ConnectionBadgeProps {
  connectionState: BackendConnectionState;
  onRefresh?: () => void;
  className?: string;
}

const STATE_PRESENTATION: Record<
  BackendConnectionState,
  { dotClass: string; label: string }
> = {
  checking: {
    dotClass: "bg-slate-400",
    label: "Checking",
  },
  online: {
    dotClass: "bg-emerald-600 dark:bg-emerald-400",
    label: "Connected",
  },
  degraded: { dotClass: "bg-amber-600 dark:bg-amber-400", label: "Degraded" },
  offline: { dotClass: "bg-rose-600 dark:bg-rose-400", label: "Offline" },
};

export function ConnectionBadge({
  connectionState,
  onRefresh,
  className,
}: ConnectionBadgeProps) {
  const presentation = STATE_PRESENTATION[connectionState];

  return (
    <div className={cn("inline-flex items-center gap-1.5", className)}>
      <span className="inline-flex items-center gap-1.5 text-xs text-ink-secondary">
        <span
          className={cn("h-2 w-2 rounded-full", presentation.dotClass)}
          aria-hidden="true"
        />
        <span>{presentation.label}</span>
      </span>
      {onRefresh && (
        <button
          type="button"
          onClick={onRefresh}
          aria-label="Refresh connection status"
          className="inline-flex h-11 w-11 items-center justify-center rounded-md text-ink-muted transition-colors hover:bg-elevated hover:text-ink sm:h-7 sm:w-7"
        >
          <RefreshCw
            className={cn(
              "h-3.5 w-3.5",
              connectionState === "checking" && "animate-spin",
            )}
            aria-hidden="true"
          />
        </button>
      )}
    </div>
  );
}
