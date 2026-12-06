import { cn } from "../utils/cn";

export interface BrandMarkProps {
  className?: string;
  size?: number;
}

export function BrandMark({ className, size = 34 }: BrandMarkProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className={cn("shrink-0", className)}
    >
      <rect
        width="36"
        height="36"
        rx="8"
        className="fill-ink dark:fill-elevated"
      />
      <path
        d="M18 7.5L26.5 12.25V21.75L18 26.5L9.5 21.75V12.25L18 7.5Z"
        className="stroke-canvas/85 dark:stroke-ink-secondary"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <path
        d="M18 17L18 8.5M18 17L25.5 21.25M18 17L10.5 21.25"
        className="stroke-canvas/55 dark:stroke-ink-muted"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
      <circle cx="18" cy="17" r="3" className="fill-canvas dark:fill-ink" />
      <circle cx="18" cy="7.5" r="2" className="fill-accent" />
      <circle cx="26.5" cy="21.75" r="2" className="fill-accent" />
      <circle cx="9.5" cy="21.75" r="2" className="fill-accent" />
    </svg>
  );
}
