import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme, type ThemeMode } from "../../hooks";
import { cn } from "../../utils";

const THEME_OPTIONS: readonly {
  mode: ThemeMode;
  label: string;
  Icon: typeof Sun;
}[] = [
  { mode: "light", label: "Light", Icon: Sun },
  { mode: "dark", label: "Dark", Icon: Moon },
  { mode: "system", label: "System", Icon: Monitor },
];

export function ThemeToggle({ className }: { className?: string }) {
  const { theme, setTheme } = useTheme();

  return (
    <div
      role="group"
      aria-label="Color theme"
      className={cn(
        "inline-flex items-center rounded-md border border-border-subtle bg-canvas p-0.5",
        className,
      )}
    >
      {THEME_OPTIONS.map(({ mode, label, Icon }) => {
        const active = theme === mode;
        return (
          <button
            key={mode}
            type="button"
            aria-label={`${label} theme`}
            aria-pressed={active}
            onClick={() => setTheme(mode)}
            className={cn(
              "inline-flex h-11 w-11 items-center justify-center rounded text-xs transition-colors sm:h-7 sm:w-7",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
              active
                ? "bg-surface text-ink shadow-sm"
                : "text-ink-muted hover:text-ink",
            )}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
}
