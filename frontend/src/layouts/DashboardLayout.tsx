import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { BackendTelemetryContext, useBackendHealth } from "../hooks";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

export function DashboardLayout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  const backendHealth = useBackendHealth();

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

  return (
    <BackendTelemetryContext.Provider value={backendHealth}>
      <div className="flex min-h-screen bg-white text-slate-900 dark:bg-slate-950 dark:text-slate-100">
        <a
          href="#main-content"
          className="sr-only z-50 rounded-md bg-slate-900 px-3 py-2 text-xs font-medium text-white focus:not-sr-only focus:fixed focus:left-4 focus:top-4 dark:bg-slate-100 dark:text-slate-900"
        >
          Skip to main content
        </a>

        <Sidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          <Header
            mobileMenuOpen={mobileMenuOpen}
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
            backendHealth={backendHealth}
          />

          <main
            id="main-content"
            className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 lg:px-8"
          >
            <Outlet />
          </main>
        </div>
      </div>
    </BackendTelemetryContext.Provider>
  );
}
