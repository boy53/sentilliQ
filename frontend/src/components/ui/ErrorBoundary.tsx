import { Component, type ErrorInfo, type ReactNode } from "react";
import { ErrorState } from "./ErrorState";

export interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string | null;
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  public state: ErrorBoundaryState = {
    hasError: false,
    message: null,
  };

  public static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || "This view failed to render.",
    };
  }

  public componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Unhandled UI error caught by ErrorBoundary:", error, info);
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, message: null });
  };

  public render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="mx-auto max-w-xl p-6">
          <ErrorState
            title={this.props.fallbackTitle ?? "Something went wrong"}
            description={this.state.message ?? "This view failed to render."}
            onRetry={this.handleReset}
          />
        </div>
      );
    }

    return this.props.children;
  }
}
