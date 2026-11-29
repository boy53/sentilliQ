import type { ReactNode } from "react";
import { ErrorBoundary } from "../components/ui";
import { AnalysisSessionProvider } from "./AnalysisSessionProvider";
import { ThemeProvider } from "./ThemeProvider";

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <ErrorBoundary fallbackTitle="Something went wrong">
      <ThemeProvider>
        <AnalysisSessionProvider>{children}</AnalysisSessionProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
}
