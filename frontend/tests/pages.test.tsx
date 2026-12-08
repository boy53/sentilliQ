import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { AppRoutes } from "../src/App";
import { AppProviders } from "../src/app/providers";
import * as analysisService from "../src/services/analysisService";
import * as healthService from "../src/services/healthService";
import {
  DEFAULT_AI_DISCLAIMER,
  SCHEMA_VERSION,
  type AnalysisResponse,
} from "../src/types";

function buildSampleResponse(
  overrides?: Partial<AnalysisResponse>,
): AnalysisResponse {
  return {
    schema_version: SCHEMA_VERSION,
    analysis_id: "4e9b6f18-88c1-4a77-8a11-1c9d4e7f2a01",
    input_type: "image",
    status: "partial",
    results: {
      nlp: {
        schema_version: SCHEMA_VERSION,
        status: "success",
        status_reason: null,
        confidence: 0.82,
        confidence_level: "high",
        model_meta: {
          model_id: "deberta-v3-small-credibility",
          model_version: "1.0.0",
          runtime: "pytorch",
          weights_sha256: null,
          calibrated: true,
          is_baseline: false,
          latency_ms: 95,
        },
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 110,
        alphabetic_token_count: 24,
        verdict: "potentially_fake",
        predicted_label: "misleading",
        label_probabilities: { misleading: 0.74, reliable: 0.26 },
        credibility: {
          risk_score: 0.74,
          risk_tier: "high",
          confidence: 0.82,
        },
        bias: {
          slant: "right",
          probabilities: { left: 0.1, center: 0.25, right: 0.65 },
          loaded_language_score: 0.58,
          confidence: 0.78,
        },
        sensationalism_score: 0.61,
        evidence_spans: [
          {
            text: "unconfirmed viral report",
            start_char: 0,
            end_char: 24,
            impact_score: 0.7,
            signal_type: "sensationalism",
            source: "user_text",
          },
        ],
        entities: [],
      },
      vision: {
        schema_version: SCHEMA_VERSION,
        status: "unavailable_model",
        status_reason: "Vision manipulation checkpoint not installed.",
        confidence: null,
        confidence_level: null,
        model_meta: null,
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 4,
        sampled_frame_count: 1,
        visual_risk_score: null,
        ela: null,
        exif: null,
        manipulation: null,
        deepfake: null,
      },
      ocr: {
        schema_version: SCHEMA_VERSION,
        status: "success",
        status_reason: null,
        confidence: 0.77,
        confidence_level: "medium",
        model_meta: {
          model_id: "easyocr-en-baseline",
          model_version: "1.7.0",
          runtime: "easyocr",
          weights_sha256: null,
          calibrated: false,
          is_baseline: true,
          latency_ms: 48,
        },
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 52,
        raw_text: "BREAKING IN GENEVA",
        cleaned_text: "BREAKING IN GENEVA",
        alphabetic_token_count: 3,
        regions: [],
        frames_sampled: 1,
        deduplicated_line_count: 1,
        ui_chrome_stripped_count: 0,
      },
      geolocation: {
        schema_version: SCHEMA_VERSION,
        status: "success",
        status_reason: null,
        confidence: 0.88,
        confidence_level: "high",
        model_meta: null,
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 35,
        locations: [
          {
            surface_form: "Geneva",
            resolved_name: "Geneva, Switzerland",
            entity_type: "GPE",
            provenance: "ocr_text",
            latitude: 46.2044,
            longitude: 6.1432,
            country_code: "CH",
            admin_level: "city",
            provider: "nominatim",
            confidence: 0.88,
            context_snippet: null,
            ambiguity_note: null,
          },
        ],
        unresolved_mentions: [],
        exif_gps_present: true,
        coordinate_conflict_detected: true,
        conflict_summary:
          "Photo EXIF GPS differs from Geneva mentioned in OCR text.",
      },
    },
    final_result: {
      schema_version: SCHEMA_VERSION,
      status: "success",
      status_reason: null,
      confidence: 0.82,
      confidence_level: "high",
      model_meta: null,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 4,
      overall_risk_score: 0.74,
      risk_tier: "high",
      assessment_label: "suspicious_indicators",
      summary: "Computed from active NLP signals; Vision checkpoint unloaded.",
      disclaimer: DEFAULT_AI_DISCLAIMER,
      cross_modal: null,
      contributions: [
        {
          modality: "nlp",
          module_status: "success",
          included_in_score: true,
          raw_risk_score: 0.74,
          base_weight: 0.5,
          normalized_weight: 1.0,
          rationale: "Primary text credibility signal.",
        },
        {
          modality: "vision",
          module_status: "unavailable_model",
          included_in_score: false,
          raw_risk_score: null,
          base_weight: 0.35,
          normalized_weight: 0.0,
          rationale: "Excluded without penalty.",
        },
      ],
      evaluated_modalities: ["nlp"],
      unavailable_modalities: ["vision"],
      key_findings: ["High linguistic risk indicators detected."],
    },
    created_at: "2026-11-28T10:00:00Z",
    completed_at: "2026-11-28T10:00:01Z",
    processing_ms: 210,
    cached: false,
    content_sha256: null,
    error: null,
    ...overrides,
  };
}

describe("Application workflows and pages", () => {
  beforeEach(() => {
    vi.spyOn(healthService, "fetchHealthStatus").mockResolvedValue({
      status: "ok",
      service: "multimodal-misinfo-api",
      version: "0.1.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchReadinessStatus").mockResolvedValue({
      status: "ready",
      checks: {
        database: "connected",
        database_latency_ms: 3.1,
        model_registry: "loaded",
      },
      models_registered: 1,
      timestamp: "2026-11-28T12:00:00Z",
    });
    vi.spyOn(analysisService, "listAnalyses").mockResolvedValue({
      schema_version: SCHEMA_VERSION,
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      total_pages: 0,
      has_next: false,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("validates minimum length and submits valid text on Text Analysis page", async () => {
    const analyzeTextSpy = vi
      .spyOn(analysisService, "analyzeText")
      .mockResolvedValue(
        buildSampleResponse({
          input_type: "text",
          results: {
            ...buildSampleResponse().results,
            vision: null,
            ocr: null,
          },
        }),
      );

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/analyze/text"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    const verifySpy = vi.spyOn(analysisService, "verifyFact").mockResolvedValue(
      buildSampleResponse({
        input_type: "text",
        results: { ...buildSampleResponse().results, vision: null, ocr: null },
      }),
    );
    const textarea = await screen.findByLabelText(
      "Claim or article text",
      {},
      { timeout: 5000 },
    );
    fireEvent.change(textarea, { target: { value: "Too short" } });
    expect(screen.getByText(/9 \/ 10,000 characters/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Analyze text/i }));
    expect(
      screen.getByText(/Enter at least 10 characters and 3 alphabetic words/i),
    ).toBeInTheDocument();
    expect(analyzeTextSpy).not.toHaveBeenCalled();

    fireEvent.change(textarea, {
      target: {
        value:
          "https://news.example.com/some-very-long-article-slug-exceeding-fifty-characters",
      },
    });
    fireEvent.click(screen.getByRole("button", { name: /Analyze text/i }));
    expect(
      screen.getByText(/or use URL analysis for a link/i),
    ).toBeInTheDocument();
    expect(analyzeTextSpy).not.toHaveBeenCalled();

    const shortClaim =
      "One two three four five six seven eight nine ten eleven twelve thirteen fourteen.";
    fireEvent.change(textarea, { target: { value: shortClaim } });
    fireEvent.click(screen.getByRole("button", { name: /Analyze text/i }));
    await waitFor(() =>
      expect(verifySpy).toHaveBeenCalledWith(
        expect.objectContaining({ text: shortClaim }),
        expect.any(AbortSignal),
      ),
    );
    await screen.findByText("Analysis results");
    expect(analyzeTextSpy).not.toHaveBeenCalled();

    const longText =
      "Unverified viral message claiming major grid shutdown across Geneva and Zurich central facilities tomorrow morning.";
    fireEvent.change(textarea, { target: { value: longText } });
    fireEvent.click(screen.getByRole("button", { name: /Analyze text/i }));

    await waitFor(() => {
      expect(analyzeTextSpy).toHaveBeenCalledWith(
        expect.objectContaining({ text: longText }),
        expect.any(AbortSignal),
      );
      expect(
        screen.getByRole("link", { name: /Open full results report/i }),
      ).toBeInTheDocument();
      expect(screen.getByText("Analysis ID")).toBeInTheDocument();
      expect(screen.getByText("Overall confidence")).toBeInTheDocument();
      expect(
        screen.getAllByText(
          /linguistic credibility signals, not fact-checking against live sources/i,
        ).length,
      ).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("NLP classification")).toBeInTheDocument();
    });
  });

  it("validates image upload, tracks upload progress, and submits Image Analysis", async () => {
    const analyzeImageSpy = vi
      .spyOn(analysisService, "analyzeImage")
      .mockImplementation(async (params) => {
        params.onUploadProgress?.(65);
        return buildSampleResponse();
      });

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/analyze/image"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    const fileInput = await screen.findByLabelText("Upload image file");

    const invalidFile = new File(["hello"], "notes.txt", {
      type: "text/plain",
    });
    fireEvent.change(fileInput, { target: { files: [invalidFile] } });
    expect(screen.getByText(/Unsupported image format/i)).toBeInTheDocument();

    const validImage = new File(["binary-png"], "screenshot.png", {
      type: "image/png",
    });
    fireEvent.change(fileInput, { target: { files: [validImage] } });

    expect(
      screen.getByAltText("Preview of screenshot.png"),
    ).toBeInTheDocument();
    expect(screen.getByText("screenshot.png")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Analyze image/i }));

    await waitFor(() => {
      expect(analyzeImageSpy).toHaveBeenCalledTimes(1);
      expect(
        screen.getByRole("link", { name: /Open full results report/i }),
      ).toBeInTheDocument();
      expect(screen.getByText("Analysis ID")).toBeInTheDocument();
      expect(screen.getByText("Vision classification")).toBeInTheDocument();
      expect(screen.getByText("OCR extracted text")).toBeInTheDocument();
    });
  });

  it("validates video upload, displays file metadata, and renders results inline", async () => {
    const analyzeVideoSpy = vi
      .spyOn(analysisService, "analyzeVideo")
      .mockResolvedValue(buildSampleResponse({ input_type: "video" }));

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/analyze/video"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    const fileInput = await screen.findByLabelText("Upload video file");
    const validVideo = new File(["mp4-bytes"], "clip.mp4", {
      type: "video/mp4",
    });
    fireEvent.change(fileInput, { target: { files: [validVideo] } });

    expect(screen.getByText("File information")).toBeInTheDocument();
    expect(screen.getByText("clip.mp4")).toBeInTheDocument();
    expect(screen.getByText("Ready to analyze")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Analyze video/i }));

    await waitFor(() => {
      expect(analyzeVideoSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText("Suspicious")).toBeInTheDocument();
      expect(screen.getByText("26.0%")).toBeInTheDocument();
    });
  });

  it("renders full Analysis Results distinguishing trained models, baselines, and unloaded models", async () => {
    vi.spyOn(analysisService, "getAnalysis").mockResolvedValue(
      buildSampleResponse(),
    );

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/results/4e9b6f18-88c1-4a77-8a11-1c9d4e7f2a01"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    await waitFor(() => {
      expect(screen.getByText("Credibility score")).toBeInTheDocument();
    });

    expect(screen.getByText("Suspicious")).toBeInTheDocument();
    expect(screen.getByText("26.0%")).toBeInTheDocument();
    expect(screen.getByText("Trained model")).toBeInTheDocument();
    expect(screen.getAllByText("Model not loaded").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Baseline heuristic").length).toBeGreaterThan(0);
    expect(screen.getByText("BREAKING IN GENEVA")).toBeInTheDocument();
    expect(screen.getByText("Geneva, Switzerland")).toBeInTheDocument();
    expect(screen.getByText("Location conflict")).toBeInTheDocument();
    expect(screen.getByText("Notes and limitations")).toBeInTheDocument();
    expect(
      screen.getByText(/Produced by deberta-v3-small-credibility v1.0.0/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Engine: easyocr-en-baseline v1.7.0/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/OpenStreetMap Nominatim/i)).toBeInTheDocument();
    expect(
      screen.getByText(/NLP · deberta-v3-small-credibility v1.0.0/i),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(/probabilistic linguistic and forensic indicators/i)
        .length,
    ).toBeGreaterThan(0);
  });

  it("supports deleting persisted items on History and displays About Project", async () => {
    const historyId = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee";
    const listSpy = vi
      .spyOn(analysisService, "listAnalyses")
      .mockResolvedValue({
        schema_version: SCHEMA_VERSION,
        items: [
          {
            analysis_id: historyId,
            input_type: "text",
            status: "completed",
            risk_tier: "low",
            overall_risk_score: 0.2,
            confidence: 0.85,
            title_or_snippet: "Sample article excerpt from history",
            location_count: 1,
            created_at: "2026-11-28T10:00:00Z",
            completed_at: "2026-11-28T10:00:01Z",
          },
        ],
        total: 1,
        page: 1,
        page_size: 12,
        total_pages: 1,
        has_next: false,
      });
    const deleteSpy = vi
      .spyOn(analysisService, "deleteAnalysis")
      .mockResolvedValue(undefined);

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/history"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("Sample article excerpt from history"),
      ).toBeInTheDocument();
    });

    fireEvent.click(
      screen.getByRole("button", { name: `Delete analysis ${historyId}` }),
    );
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Confirm delete/i }));

    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith(historyId);
      expect(listSpy.mock.calls.length).toBeGreaterThanOrEqual(2);
    });

    fireEvent.click(screen.getByRole("link", { name: /About/i }));
    expect(await screen.findByText("Pipeline modules")).toBeInTheDocument();
    expect(screen.getByText("Known limitations")).toBeInTheDocument();
  });

  it("displays all required report fields and explicitly marks unavailable models without inventing scores", async () => {
    const unavailResponse = buildSampleResponse({
      analysis_id: "99999999-8888-4777-8666-555555555555",
      input_type: "image",
      status: "partial",
      results: {
        nlp: {
          schema_version: SCHEMA_VERSION,
          status: "unavailable_model",
          status_reason: "NLP weights not installed.",
          confidence: null,
          confidence_level: null,
          model_meta: null,
          sub_models: [],
          warnings: [],
          error: null,
          processing_ms: 1,
          alphabetic_token_count: 20,
          verdict: null,
          predicted_label: null,
          label_probabilities: {},
          credibility: null,
          bias: null,
          sensationalism_score: null,
          evidence_spans: [],
          entities: [],
        },
        vision: {
          schema_version: SCHEMA_VERSION,
          status: "unavailable_model",
          status_reason: "Vision weights not installed.",
          confidence: null,
          confidence_level: null,
          model_meta: null,
          sub_models: [],
          warnings: [],
          error: null,
          processing_ms: 2,
          sampled_frame_count: 1,
          visual_risk_score: null,
          ela: null,
          exif: null,
          manipulation: null,
          deepfake: null,
        },
        ocr: {
          schema_version: SCHEMA_VERSION,
          status: "unavailable_model",
          status_reason: "EasyOCR disabled.",
          confidence: null,
          confidence_level: null,
          model_meta: null,
          sub_models: [],
          warnings: [],
          error: null,
          processing_ms: 0,
          raw_text: "",
          cleaned_text: "",
          alphabetic_token_count: 0,
          regions: [],
          frames_sampled: 1,
          deduplicated_line_count: 0,
          ui_chrome_stripped_count: 0,
        },
        geolocation: {
          schema_version: SCHEMA_VERSION,
          status: "missing_results",
          status_reason: "No location mentions found.",
          confidence: null,
          confidence_level: null,
          model_meta: null,
          sub_models: [],
          warnings: [],
          error: null,
          processing_ms: 1,
          locations: [],
          unresolved_mentions: [],
          exif_gps_present: false,
          coordinate_conflict_detected: false,
          conflict_summary: null,
        },
      },
      final_result: {
        schema_version: SCHEMA_VERSION,
        status: "unavailable_model",
        status_reason: "Zero predictive modalities produced a score.",
        confidence: null,
        confidence_level: null,
        model_meta: null,
        sub_models: [],
        warnings: [],
        error: null,
        processing_ms: 1,
        overall_risk_score: null,
        risk_tier: "inconclusive",
        assessment_label: "insufficient_evidence",
        summary: "No predictive modules evaluated this image.",
        disclaimer: DEFAULT_AI_DISCLAIMER,
        cross_modal: null,
        contributions: [],
        evaluated_modalities: [],
        unavailable_modalities: ["nlp", "vision", "ocr", "geolocation"],
        key_findings: [],
      },
    });

    vi.spyOn(analysisService, "getAnalysis").mockResolvedValue(unavailResponse);

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/results/99999999-8888-4777-8666-555555555555"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("99999999-8888-4777-8666-555555555555"),
      ).toBeInTheDocument();
    });

    expect(screen.getByText("Analysis ID")).toBeInTheDocument();
    expect(screen.getByText("Submission type")).toBeInTheDocument();
    expect(screen.getByText("Processing status")).toBeInTheDocument();
    expect(screen.getByText("Analysis timestamp")).toBeInTheDocument();
    expect(screen.getByText("Overall assessment")).toBeInTheDocument();
    expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();
    expect(screen.getByText("Model confidence values")).toBeInTheDocument();
    expect(screen.getByText("NLP classification")).toBeInTheDocument();
    expect(screen.getByText("Vision classification")).toBeInTheDocument();
    expect(screen.getByText("OCR extracted text")).toBeInTheDocument();
    expect(
      screen.getByText("Extracted geographical entities"),
    ).toBeInTheDocument();
    expect(screen.getByText(/NLP model not loaded/i)).toBeInTheDocument();
    expect(
      screen.getByText(/no media-bias model registered/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/no loaded-language model registered/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Vision model not loaded/i)).toBeInTheDocument();
    expect(screen.getByText(/OCR not available/i)).toBeInTheDocument();
    expect(screen.getByText("Limitations")).toBeInTheDocument();
  });

  it("renders explicit failure alert when fetched analysis has failed status", async () => {
    const failedResponse = buildSampleResponse({
      analysis_id: "12345678-8888-4777-8666-555555555555",
      input_type: "text",
      status: "failed",
      final_result: null,
      error: {
        code: "INFERENCE_FAILURE",
        message: "Inference failed because NLP module crashed.",
        retryable: true,
        details: null,
      },
    });
    vi.spyOn(analysisService, "getAnalysis").mockResolvedValue(failedResponse);

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/results/12345678-8888-4777-8666-555555555555"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Analysis failed" }),
      ).toBeInTheDocument();
    });
    expect(
      screen.getByText("Inference failed because NLP module crashed."),
    ).toBeInTheDocument();
  });

  it("validates URL input, submits /analyze/url, and displays fact-check, ClaimBuster, and NewsAPI evidence", async () => {
    const urlResponse = buildSampleResponse({
      analysis_id: "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
      input_type: "url",
      status: "completed",
      results: {
        ...buildSampleResponse().results,
        url_extraction: {
          submitted_url: "https://news.example.com/geneva-bridge",
          final_url: "https://news.example.com/geneva-bridge",
          page_title: "Geneva transit update",
          content_type: "text/html",
          content_length_bytes: 18420,
          extracted_text_chars: 1240,
          images_found: 2,
          images_analyzed: 1,
          primary_image_url: "https://news.example.com/hero.jpg",
        },
        verification: {
          schema_version: SCHEMA_VERSION,
          status: "partial",
          status_reason:
            "2 of 3 external verification source(s) returned live data.",
          processing_ms: 420,
          fact_check: {
            status: "available",
            status_reason: "Matched 1 fact-check review(s).",
            queries_searched: ["Geneva bridge collapsed"],
            matches: [
              {
                claim_text: "Geneva downtown bridge collapsed overnight",
                claimant: "Viral thread",
                textual_rating: "False",
                publisher_name: "Swiss Fact Check",
                publisher_site: "factcheck.example",
                review_url: "https://factcheck.example/geneva",
                title: "Bridge remains open",
                review_date: "2026-11-29T10:00:00Z",
              },
            ],
          },
          claimbuster: {
            status: "unavailable",
            status_reason: "CLAIMBUSTER_API_KEY is not configured.",
            max_score: null,
            mean_score: null,
            top_claims: [],
          },
          news_coverage: {
            status: "available",
            status_reason: "Retrieved 1 related news article(s).",
            query: "Geneva bridge transit",
            total_results: 1,
            articles: [
              {
                title: "Official Geneva rail bulletin confirms bridges open",
                source_name: "Alpine Wire",
                author: null,
                url: "https://wire.example/geneva",
                published_at: "2026-11-29T09:00:00Z",
                description: "Transit officials refuted rumors.",
                stance_hint: "corroborating",
              },
            ],
          },
        },
      },
    });
    const spy = vi
      .spyOn(analysisService, "analyzeUrl")
      .mockResolvedValue(urlResponse);

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/analyze/url"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    const input = await screen.findByLabelText(/Article or webpage URL/i);
    fireEvent.change(input, { target: { value: "ftp://invalid.example" } });
    fireEvent.click(screen.getByRole("button", { name: /^Analyze URL$/i }));
    expect(
      screen.getByText(/Only http:\/\/ and https:\/\/ URLs are supported/i),
    ).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled();

    fireEvent.change(input, {
      target: { value: "https://news.example.com/geneva-bridge" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Analyze URL$/i }));

    await waitFor(() => {
      expect(spy).toHaveBeenCalledTimes(1);
      expect(screen.getByText("Fetched webpage article")).toBeInTheDocument();
    });

    expect(
      screen.getByText("Fact-check and news verification"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Swiss Fact Check", { exact: false }),
    ).toBeInTheDocument();
    expect(screen.getByText("False")).toBeInTheDocument();
    expect(
      screen.getByText(/CLAIMBUSTER_API_KEY is not configured/i),
    ).toBeInTheDocument();
    const articleLink = screen.getByRole("link", {
      name: /Official Geneva rail bulletin confirms bridges open/i,
    });
    expect(articleLink).toHaveAttribute("href", "https://wire.example/geneva");
    expect(articleLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("Corroborating")).toBeInTheDocument();
  });

  it("renders full RAG grounded synthesis, claims, BM25 passages, and Wikipedia without false missing-key warnings", async () => {
    const ragResponse = buildSampleResponse({
      analysis_id: "bbbbbbbb-1111-4222-8333-444444444444",
      input_type: "text",
      status: "completed",
      results: {
        ...buildSampleResponse().results,
        verification: {
          schema_version: SCHEMA_VERSION,
          status: "completed",
          status_reason:
            "Live RAG verification completed across Wikipedia RAG, News cross-check.",
          processing_ms: 145,
          cache_hit: true,
          overall_verdict: "refuted",
          evidence_confidence: 0.84,
          grounded_summary:
            "Retrieved sources refute or contradict the primary claim(s) across 2 ranked passage(s) from Wikipedia, GDELT News ([E1], [E2]).",
          fact_check: {
            status: "unavailable",
            status_reason:
              "Optional GOOGLE_FACT_CHECK_API_KEY is not configured.",
            queries_searched: [],
            matches: [],
          },
          claimbuster: {
            status: "unavailable",
            status_reason:
              "ClaimBuster API key not configured; built-in claim extractor used instead.",
            max_score: null,
            mean_score: null,
            top_claims: [],
          },
          news_coverage: {
            status: "available",
            status_reason: "Retrieved 1 open-web news article(s) via GDELT.",
            provider: "gdelt",
            query: "Geneva bridge",
            total_results: 1,
            articles: [
              {
                title:
                  "Geneva commuter rail bridge operates normally after inspection",
                source_name: "swissinfo.ch",
                author: null,
                url: "https://swissinfo.ch/geneva-bridge-open",
                published_at: "2026-11-30T10:00:00Z",
                description: null,
                stance_hint: "contradicting",
                relevance_score: 0.88,
              },
            ],
          },
          knowledge_base: {
            status: "available",
            status_reason: "Retrieved 1 Wikipedia reference summary page(s).",
            queries_searched: ["Geneva bridges"],
            articles: [
              {
                title: "Mont Blanc Bridge",
                extract:
                  "Mont Blanc Bridge spans the Rhone in central Geneva and carries daily commuter traffic.",
                url: "https://en.wikipedia.org/wiki/Mont_Blanc_Bridge",
                source_name: "Wikipedia",
                relevance_score: 0.72,
              },
            ],
          },
          claims: [
            {
              claim_text:
                "The central Geneva bridge collapsed overnight after heavy rain.",
              check_worthiness: 0.89,
              status: "refuted",
              supporting_count: 0,
              contradicting_count: 1,
              related_count: 1,
              evidence_ids: ["E1", "E2"],
              rationale:
                "Contradicted by retrieved evidence ([E1]); no corroborating sources matched.",
            },
          ],
          evidence_passages: [
            {
              id: "E1",
              source_type: "news",
              provider: "GDELT News",
              title:
                "Geneva commuter rail bridge operates normally after inspection",
              snippet:
                "Geneva commuter rail bridge operates normally after inspection",
              url: "https://swissinfo.ch/geneva-bridge-open",
              publisher: "swissinfo.ch",
              published_at: "2026-11-30T10:00:00Z",
              relevance_score: 0.88,
              stance: "contradicting",
              matched_claim_index: 0,
              rating: null,
            },
            {
              id: "E2",
              source_type: "wikipedia",
              provider: "Wikipedia",
              title: "Mont Blanc Bridge",
              snippet:
                "Mont Blanc Bridge spans the Rhone in central Geneva and carries daily commuter traffic.",
              url: "https://en.wikipedia.org/wiki/Mont_Blanc_Bridge",
              publisher: "Wikipedia",
              published_at: null,
              relevance_score: 0.72,
              stance: "related",
              matched_claim_index: 0,
              rating: null,
            },
          ],
        },
      },
    });
    vi.spyOn(analysisService, "getAnalysis").mockResolvedValue(ragResponse);

    render(
      <AppProviders>
        <MemoryRouter
          initialEntries={["/results/bbbbbbbb-1111-4222-8333-444444444444"]}
          future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        >
          <AppRoutes />
        </MemoryRouter>
      </AppProviders>,
    );

    expect(
      await screen.findByText("Evidence-grounded synthesis"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("FAKE")[0]).toBeInTheDocument();
    expect(screen.getByText("Cached")).toBeInTheDocument();
    expect(screen.getByText("Extracted claims (1)")).toBeInTheDocument();
    expect(screen.getByText("Check-worthy 89.0%")).toBeInTheDocument();
    expect(
      screen.getByText("Ranked evidence passages (2)"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("[E1]").length).toBeGreaterThanOrEqual(1);
    const passageLinks = screen.getAllByRole("link", {
      name: /Geneva commuter rail bridge operates normally/i,
    });
    expect(passageLinks.length).toBeGreaterThanOrEqual(1);
    expect(passageLinks[0]).toHaveAttribute(
      "href",
      "https://swissinfo.ch/geneva-bridge-open",
    );
    expect(
      screen.queryByText(/GOOGLE_FACT_CHECK_API_KEY/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/External verification source\(s\) unavailable/i),
    ).not.toBeInTheDocument();
  });
});
