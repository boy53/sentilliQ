import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { cn, type NormalizedApiError } from "../../utils";
import { Button } from "./Button";
import { Card } from "./Card";

export interface ErrorAlertProps {
  title?: string;
  message?: string;
  error?: NormalizedApiError | null;
  onRetry?: () => void;
  className?: string;
}

export function ErrorAlert({
  title = "Request failed",
  message,
  error,
  onRetry,
  className,
}: ErrorAlertProps) {
  const displayMessage = message ?? error?.message ?? "Please try again.";

  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col gap-3 rounded-lg border border-rose-200 bg-rose-50/90 p-4 text-rose-950 dark:border-rose-500/30 dark:bg-rose-950/35 dark:text-rose-100 sm:flex-row sm:items-start sm:justify-between",
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <AlertCircle
          className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400"
          aria-hidden="true"
        />
        <div className="space-y-1 text-xs">
          <p className="font-semibold text-rose-900 dark:text-rose-100">
            {title}
          </p>
          <p className="leading-relaxed text-rose-800 dark:text-rose-200/90">
            {displayMessage}
          </p>
          {(error?.code || error?.requestId) && (
            <p className="font-mono text-[11px] text-rose-700/80 dark:text-rose-300/80">
              {error.code ? `Code: ${error.code}` : ""}
              {error.code && error.requestId ? " · " : ""}
              {error.requestId ? `Request ID: ${error.requestId}` : ""}
            </p>
          )}
          {error && error.issues.length > 0 && (
            <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-rose-800 dark:text-rose-200">
              {error.issues.map((issue) => (
                <li key={`${issue.field}-${issue.code}`}>
                  <span className="font-medium">{issue.field}:</span>{" "}
                  {issue.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
      {onRetry && (
        <Button
          variant="outline"
          size="sm"
          onClick={onRetry}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          className="shrink-0 border-rose-300 bg-white/80 text-rose-800 hover:bg-rose-100 dark:border-rose-500/40 dark:bg-rose-950/60 dark:text-rose-100 dark:hover:bg-rose-900/60"
        >
          Retry
        </Button>
      )}
    </div>
  );
}

export interface ErrorStateProps {
  title?: string;
  description?: string;
  error?: NormalizedApiError | null;
  onRetry?: () => void;
  className?: string;
}

export function ErrorState({
  title = "Something went wrong",
  description,
  error,
  onRetry,
  className,
}: ErrorStateProps) {
  const details = description ?? error?.message ?? "Please try again.";

  return (
    <Card
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center py-10 text-center",
        className,
      )}
    >
      <AlertCircle
        className="h-6 w-6 text-rose-600 dark:text-rose-400"
        aria-hidden="true"
      />
      <h3 className="mt-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {title}
      </h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-600 dark:text-slate-400">
        {details}
      </p>
      {(error?.code || error?.requestId) && (
        <p className="mt-2 font-mono text-[11px] text-slate-500 dark:text-slate-400">
          {error.code ? `Code: ${error.code}` : ""}
          {error.code && error.requestId ? " · " : ""}
          {error.requestId ? `Request ID: ${error.requestId}` : ""}
        </p>
      )}
      {error && error.issues.length > 0 && (
        <ul className="mt-2 list-disc space-y-0.5 pl-4 text-left text-xs text-rose-700 dark:text-rose-300">
          {error.issues.map((issue) => (
            <li key={`${issue.field}-${issue.code}`}>
              <span className="font-medium">{issue.field}:</span>{" "}
              {issue.message}
            </li>
          ))}
        </ul>
      )}
      {onRetry && (
        <Button
          variant="outline"
          size="sm"
          onClick={onRetry}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          className="mt-4"
        >
          Try again
        </Button>
      )}
    </Card>
  );
}

export interface EmptyStateProps {
  title: string;
  description: string;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({
  title,
  description,
  icon,
  action,
  className,
}: EmptyStateProps) {
  return (
    <Card
      className={cn(
        "flex flex-col items-center justify-center py-10 text-center",
        className,
      )}
    >
      <div className="text-slate-400" aria-hidden="true">
        {icon ?? <Inbox className="h-5 w-5" aria-hidden="true" />}
      </div>
      <h3 className="mt-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {title}
      </h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-600 dark:text-slate-400">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}
