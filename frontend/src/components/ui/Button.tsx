import { Loader2 } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { cn } from "../../utils";

export type ButtonVariant =
  "primary" | "secondary" | "outline" | "ghost" | "danger";

export type ButtonSize = "sm" | "md" | "lg" | "icon";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  isLoading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-accent text-white hover:bg-accent-hover active:translate-y-[0.5px] disabled:bg-accent/50 dark:text-slate-950",
  secondary:
    "bg-elevated text-ink hover:bg-border-subtle/70 active:translate-y-[0.5px]",
  outline:
    "border border-border-subtle bg-surface text-ink hover:bg-elevated active:translate-y-[0.5px]",
  ghost:
    "text-ink-secondary hover:bg-elevated hover:text-ink active:translate-y-[0.5px]",
  danger:
    "bg-rose-700 text-white hover:bg-rose-600 active:bg-rose-800 disabled:bg-rose-700/50 dark:bg-rose-600 dark:hover:bg-rose-500",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "min-h-[44px] sm:min-h-0 sm:h-8 rounded-md px-3 text-xs gap-1.5",
  md: "min-h-[44px] sm:min-h-0 sm:h-9 rounded-md px-4 text-sm gap-2",
  lg: "h-11 rounded-md px-5 text-sm gap-2",
  icon: "h-11 w-11 sm:h-9 sm:w-9 rounded-md p-0",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      className,
      variant = "primary",
      size = "md",
      isLoading = false,
      disabled,
      leftIcon,
      rightIcon,
      type = "button",
      children,
      ...props
    },
    ref,
  ) {
    const isDisabled = Boolean(disabled || isLoading);

    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        aria-busy={isLoading ? "true" : undefined}
        className={cn(
          "inline-flex items-center justify-center font-medium transition-colors duration-150",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-canvas",
          "disabled:cursor-not-allowed disabled:opacity-60",
          VARIANT_CLASSES[variant],
          SIZE_CLASSES[size],
          className,
        )}
        {...props}
      >
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : (
          leftIcon
        )}
        {children}
        {!isLoading && rightIcon}
      </button>
    );
  },
);
