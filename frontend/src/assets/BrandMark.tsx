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
        className="fill-slate-900 dark:fill-slate-100"
      />
      <path
        d="M18 7.5L26.5 12.25V21.75L18 26.5L9.5 21.75V12.25L18 7.5Z"
        className="stroke-white dark:stroke-slate-900"
        strokeWidth="1.75"
        strokeLinejoin="round"
      />
      <path
        d="M18 17L18 8.5M18 17L25.5 21.25M18 17L10.5 21.25"
        className="stroke-slate-300 dark:stroke-slate-500"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
      <circle
        cx="18"
        cy="17"
        r="3"
        className="fill-white dark:fill-slate-900"
      />
      <circle
        cx="18"
        cy="7.5"
        r="2"
        className="fill-slate-300 dark:fill-slate-500"
      />
      <circle
        cx="26.5"
        cy="21.75"
        r="2"
        className="fill-slate-300 dark:fill-slate-500"
      />
      <circle
        cx="9.5"
        cy="21.75"
        r="2"
        className="fill-slate-300 dark:fill-slate-500"
      />
    </svg>
  );
}
