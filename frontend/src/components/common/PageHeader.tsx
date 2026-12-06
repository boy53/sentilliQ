import type { ReactNode } from "react";

export interface PageHeaderProps {
  title: string;
  description?: string;
  actions?: ReactNode;
}

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-border-subtle pb-5">
      <div className="min-w-0">
        <h1 className="font-display text-2xl font-medium tracking-tight text-ink sm:text-3xl">
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 text-sm text-ink-secondary">{description}</p>
        )}
      </div>
      {actions}
    </div>
  );
}
