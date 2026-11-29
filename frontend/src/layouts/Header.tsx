import { Menu } from "lucide-react";
import { useLocation } from "react-router-dom";
import { ConnectionBadge } from "../components/common/ConnectionBadge";
import { ThemeToggle } from "../components/common/ThemeToggle";
import type { BackendHealthState } from "../hooks";
import { getRouteMetadata } from "./navigation";

export interface HeaderProps {
  mobileMenuOpen: boolean;
  onOpenMobileMenu: () => void;
  backendHealth: BackendHealthState;
}

export function Header({
  mobileMenuOpen,
  onOpenMobileMenu,
  backendHealth,
}: HeaderProps) {
  const location = useLocation();
  const routeMeta = getRouteMetadata(location.pathname);

  return (
    <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-950 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          aria-expanded={mobileMenuOpen}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white lg:hidden"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </button>

        <span className="truncate text-sm font-medium text-slate-900 dark:text-white">
          {routeMeta.title}
        </span>
      </div>

      <div className="flex shrink-0 items-center gap-3">
        <ConnectionBadge
          connectionState={backendHealth.connectionState}
          onRefresh={backendHealth.refresh}
        />
        <ThemeToggle />
      </div>
    </header>
  );
}
