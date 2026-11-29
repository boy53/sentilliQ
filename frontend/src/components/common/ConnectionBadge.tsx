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
    dotClass: "bg-slate-400 animate-pulse",
    label: "Checking",
  },
  online: { dotClass: "bg-emerald-500", label: "Connected" },
  degraded: { dotClass: "bg-amber-500", label: "Degraded" },
  offline: { dotClass: "bg-rose-500", label: "Offline" },
};

export function ConnectionBadge({
  connectionState,
  onRefresh,
  className,
}: ConnectionBadgeProps) {
  const presentation = STATE_PRESENTATION[connectionState];

  return (
    <div className={cn("inline-flex items-center gap-2", className)}>
      <span className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-400">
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
          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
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
