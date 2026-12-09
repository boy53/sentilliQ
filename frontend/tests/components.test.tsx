import { fireEvent, render, screen } from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { vi } from "vitest";
import { ThemeProvider } from "../src/app/ThemeProvider";
import { ThemeToggle } from "../src/components/common/ThemeToggle";
import {
  ActivityTimelineChart,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ConfidenceGauge,
  DistributionBarList,
  DonutChart,
  ErrorAlert,
  ErrorBoundary,
  ErrorState,
  LoadingState,
  ModuleConfidenceBar,
  RiskSpectrumBar,
} from "../src/components/ui";
import { normalizeApiError, validateVideoFile } from "../src/utils";

function ThrowingChild({ shouldThrow }: { shouldThrow: boolean }) {
  if (shouldThrow) {
    throw new Error("Simulated component render exception");
  }
  return <p>Healthy recovered panel</p>;
}

describe("Reusable UI primitives, theme switcher, and utilities", () => {
  it("switches between dark, light, and system themes and updates documentElement", () => {
    render(
      <ThemeProvider defaultTheme="dark">
        <ThemeToggle />
      </ThemeProvider>,
    );

    expect(document.documentElement.classList.contains("dark")).toBe(true);

    const lightButton = screen.getByRole("button", { name: /Light theme/i });
    fireEvent.click(lightButton);

    expect(lightButton).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(window.localStorage.getItem("mmid-theme")).toBe("light");

    const systemButton = screen.getByRole("button", { name: /System theme/i });
    fireEvent.click(systemButton);
    expect(window.localStorage.getItem("mmid-theme")).toBe("system");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("renders Button variants and accessible loading state", () => {
    const onClick = vi.fn();
    render(
      <Button variant="primary" isLoading onClick={onClick}>
        Analyze Claim
      </Button>,
    );

    const button = screen.getByRole("button", { name: /Analyze Claim/i });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    fireEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });

  it("renders Card, LoadingState, ErrorAlert, and ErrorState with retry support", () => {
    const onRetry = vi.fn();
    render(
      <Card>
        <CardHeader>
          <CardTitle>Module diagnostics</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <LoadingState title="Loading status" />
          <ErrorAlert
            title="Upload failed"
            message="File exceeds upload threshold."
            onRetry={onRetry}
          />
          <ErrorState
            title="Backend down"
            description="Connection refused."
            onRetry={onRetry}
          />
        </CardContent>
      </Card>,
    );

    expect(screen.getByText("Module diagnostics")).toBeInTheDocument();
    expect(screen.getAllByRole("status").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByRole("alert")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: /^Retry$/i }));
    fireEvent.click(screen.getByRole("button", { name: /Try again/i }));
    expect(onRetry).toHaveBeenCalledTimes(2);
  });

  it("renders ConfidenceGauge and RiskSpectrumBar for null and evaluated scores", () => {
    const { rerender } = render(
      <div>
        <ConfidenceGauge value={null} label="NLP Confidence" />
        <RiskSpectrumBar score={null} label="Risk score" />
      </div>,
    );

    expect(screen.getByText("Not evaluated")).toBeInTheDocument();
    expect(screen.getByText("No score")).toBeInTheDocument();

    rerender(
      <div>
        <ConfidenceGauge value={0.84} label="NLP Confidence" />
        <RiskSpectrumBar score={0.72} riskTier="high" label="Risk score" />
      </div>,
    );

    const meters = screen.getAllByRole("meter");
    expect(meters[0]).toHaveAttribute("aria-valuenow", "84");
    expect(meters[1]).toHaveAttribute("aria-valuenow", "72");
  });

  it("catches child render errors inside ErrorBoundary", () => {
    const consoleSpy = vi
      .spyOn(console, "error")
      .mockImplementation(() => undefined);

    render(
      <ErrorBoundary fallbackTitle="Panel Crash">
        <ThrowingChild shouldThrow />
      </ErrorBoundary>,
    );

    expect(
      screen.getByRole("heading", { name: "Panel Crash" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Simulated component render exception/i),
    ).toBeInTheDocument();

    consoleSpy.mockRestore();
  });

  it("normalizes structured FastAPI ErrorResponse payloads accurately", () => {
    const axiosErr = new AxiosError(
      "Validation failed",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 422,
        statusText: "Unprocessable Entity",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          schema_version: "1.0.0",
          error: {
            code: "TEXT_TOO_SHORT",
            message: "Input text must contain at least 20 characters.",
            retryable: false,
            details: null,
          },
          issues: [
            {
              field: "text",
              message: "String should have at least 20 characters",
              code: "string_too_short",
            },
          ],
          request_id: "req_abc123",
          analysis_id: null,
          timestamp: "2026-11-28T12:00:00Z",
        },
      },
    );

    const normalized = normalizeApiError(axiosErr);
    expect(normalized.code).toBe("TEXT_TOO_SHORT");
    expect(normalized.requestId).toBe("req_abc123");
    expect(normalized.issues).toHaveLength(1);
    expect(normalized.status).toBe(422);
    expect(normalized.retryable).toBe(false);
  });

  it("renders accessible DistributionBarList, DonutChart, ActivityTimelineChart, and ModuleConfidenceBar", () => {
    const { rerender } = render(
      <div>
        <DistributionBarList
          items={[]}
          total={0}
          ariaLabel="Empty breakdown"
          emptyMessage="No records stored."
        />
        <ActivityTimelineChart
          buckets={[]}
          ariaLabel="Empty timeline"
          emptyMessage="No activity recorded."
        />
        <ModuleConfidenceBar
          label="NLP"
          confidence={null}
          statusText="Model unavailable"
          unavailable
        />
      </div>,
    );

    expect(screen.getByText("No records stored.")).toBeInTheDocument();
    expect(screen.getByText("No activity recorded.")).toBeInTheDocument();
    expect(screen.getByText("Model unavailable")).toBeInTheDocument();

    rerender(
      <div>
        <DistributionBarList
          items={[
            { id: "text", label: "Text", count: 3, tone: "teal" },
            { id: "image", label: "Image", count: 1, tone: "sky" },
          ]}
          total={4}
          ariaLabel="Content distribution"
        />
        <DonutChart
          segments={[
            { id: "text", label: "Text", count: 3, tone: "teal" },
            { id: "image", label: "Image", count: 1, tone: "sky" },
          ]}
          total={4}
          ariaLabel="Modality donut"
        />
        <ActivityTimelineChart
          buckets={[
            {
              dateKey: "2026-11-28",
              label: "Nov 28",
              total: 4,
              completed: 2,
              partial: 2,
              failed: 0,
            },
          ]}
          ariaLabel="Activity chart"
        />
        <ModuleConfidenceBar label="NLP" confidence={0.86} statusText="Done" />
      </div>,
    );

    expect(
      screen.getByRole("list", { name: "Content distribution" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /Modality donut/i }),
    ).toBeInTheDocument();
    expect(screen.getByText("4 total")).toBeInTheDocument();
    expect(
      screen.getByRole("list", { name: "Activity chart" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("meter", { name: "NLP confidence" }),
    ).toHaveAttribute("aria-valuenow", "86");
  });

  it("validates video durations up to 300s including 85.5s clips", () => {
    const file = new File(["mock-mp4"], "clip.mp4", { type: "video/mp4" });
    expect(validateVideoFile(file, 85.5)).toBeNull();
    expect(validateVideoFile(file, 300)).toBeNull();
    expect(validateVideoFile(file, 305)).toMatch(/Maximum length is 300s/);
  });
});
