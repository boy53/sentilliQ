import { DEFAULT_AI_DISCLAIMER } from "../../types";
import { cn } from "../../utils";

export function DisclaimerBanner({ className }: { className?: string }) {
  return (
    <div
      role="note"
      aria-label="Disclaimer"
      className={cn(
        "border-b border-border-subtle bg-elevated/40 px-4 py-2 text-xs text-ink-muted lg:px-8",
        className,
      )}
    >
      <p className="leading-relaxed">{DEFAULT_AI_DISCLAIMER}</p>
    </div>
  );
}
