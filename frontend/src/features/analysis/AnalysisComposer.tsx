import { ChevronDown, SlidersHorizontal } from "lucide-react";
import type { FormEventHandler, ReactNode } from "react";

export function AnalysisComposer({
  children,
  onSubmit,
}: {
  children: ReactNode;
  onSubmit: FormEventHandler<HTMLFormElement>;
}) {
  return (
    <form
      className="mx-auto w-full max-w-3xl space-y-5 rounded-b-2xl border-x border-b border-border-subtle bg-surface px-4 pb-5 pt-6 shadow-sm sm:px-6"
      onSubmit={onSubmit}
    >
      {children}
    </form>
  );
}

export function AnalysisOptions({ children }: { children: ReactNode }) {
  return (
    <details className="group/options rounded-lg border border-border-subtle bg-canvas/50">
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded-lg px-3 text-xs font-medium text-ink-secondary hover:text-ink [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
          Options
        </span>
        <ChevronDown
          className="h-4 w-4 transition-transform group-open/options:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="space-y-4 px-3 pb-4 pt-1">{children}</div>
    </details>
  );
}
