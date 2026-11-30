import {
  DEFAULT_AI_DISCLAIMER,
  MODULE_STATUSES,
  NON_PREDICTIVE_MODULE_STATUSES,
  SCHEMA_VERSION,
  confidenceToLevel,
  isPredictiveModuleStatus,
  type AnalysisHistory,
  type AnalysisRequest,
  type AnalysisResponse,
  type ErrorResponse,
  type EvidenceVerificationResult,
  type FusionResult,
  type GeolocationResult,
  type ModelMetadata,
  type NLPResult,
  type OCRResult,
  type ProcessingStatus,
  type VisionResult,
} from "../src/types";

describe("Unified TypeScript data contracts", () => {
  it("exposes all seven module statuses and confidence helpers", () => {
    expect(SCHEMA_VERSION).toBe("1.0.0");
    expect(MODULE_STATUSES).toEqual([
      "success",
      "failure",
      "processing",
      "unavailable_model",
      "insufficient_input",
      "low_confidence",
      "missing_results",
    ]);
    expect(NON_PREDICTIVE_MODULE_STATUSES).toHaveLength(5);
    expect(isPredictiveModuleStatus("success")).toBe(true);
    expect(isPredictiveModuleStatus("low_confidence")).toBe(true);
    expect(isPredictiveModuleStatus("unavailable_model")).toBe(false);
    expect(confidenceToLevel(0.35)).toBe("low");
    expect(confidenceToLevel(0.65)).toBe("medium");
    expect(confidenceToLevel(0.85)).toBe("high");
  });

  it("types text-only and partial multimodal AnalysisResponse cleanly", () => {
    const modelMeta: ModelMetadata = {
      model_id: "deberta-v3-small-credibility",
      model_version: "1.0.0",
      runtime: "onnx",
      weights_sha256: null,
      calibrated: true,
      is_baseline: false,
      latency_ms: 120,
    };

    const nlpResult: NLPResult = {
      schema_version: SCHEMA_VERSION,
      status: "success",
      status_reason: null,
      confidence: 0.86,
      confidence_level: "high",
      model_meta: modelMeta,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 140,
      alphabetic_token_count: 20,
      verdict: "potentially_reliable",
      predicted_label: "reliable",
      label_probabilities: { reliable: 0.75, fake: 0.25 },
      credibility: {
        risk_score: 0.25,
        risk_tier: "low",
        confidence: 0.86,
      },
      bias: null,
      sensationalism_score: 0.15,
      evidence_spans: [],
      entities: [],
    };

    const unavailableVision: VisionResult = {
      schema_version: SCHEMA_VERSION,
      status: "unavailable_model",
      status_reason: "Vision checkpoint not loaded.",
      confidence: null,
      confidence_level: null,
      model_meta: null,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 0,
      sampled_frame_count: 1,
      visual_risk_score: null,
      ela: null,
      exif: null,
      manipulation: null,
      deepfake: null,
    };

    const insufficientOcr: OCRResult = {
      schema_version: SCHEMA_VERSION,
      status: "insufficient_input",
      status_reason: "Fewer than 15 tokens.",
      confidence: null,
      confidence_level: null,
      model_meta: null,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 40,
      raw_text: "",
      cleaned_text: "",
      alphabetic_token_count: 0,
      regions: [],
      frames_sampled: 1,
      deduplicated_line_count: 0,
      ui_chrome_stripped_count: 0,
    };

    const missingGeo: GeolocationResult = {
      schema_version: SCHEMA_VERSION,
      status: "missing_results",
      status_reason: "No location mentions found.",
      confidence: null,
      confidence_level: null,
      model_meta: null,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 10,
      locations: [],
      unresolved_mentions: [],
      exif_gps_present: false,
      coordinate_conflict_detected: false,
      conflict_summary: null,
    };

    const fusion: FusionResult = {
      schema_version: SCHEMA_VERSION,
      status: "success",
      status_reason: null,
      confidence: 0.86,
      confidence_level: "high",
      model_meta: null,
      sub_models: [],
      warnings: [],
      error: null,
      processing_ms: 3,
      overall_risk_score: 0.25,
      risk_tier: "low",
      assessment_label: "higher_credibility_indicators",
      summary: "Computed solely from available NLP signal.",
      disclaimer: DEFAULT_AI_DISCLAIMER,
      cross_modal: null,
      contributions: [
        {
          modality: "nlp",
          module_status: "success",
          included_in_score: true,
          raw_risk_score: 0.25,
          base_weight: 0.45,
          normalized_weight: 1.0,
          rationale: "Active text signal.",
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
      unavailable_modalities: ["vision", "ocr", "geolocation"],
      key_findings: [],
    };

    const request: AnalysisRequest = {
      schema_version: SCHEMA_VERSION,
      input_type: "text",
      text: "Sample news statement exceeding fifty characters for schema validation.",
      media: null,
    };

    const response: AnalysisResponse = {
      schema_version: SCHEMA_VERSION,
      analysis_id: "2c8d4f88-5c11-4f91-9b34-8d2e1b67a901",
      input_type: "image",
      status: "partial",
      results: {
        nlp: nlpResult,
        vision: unavailableVision,
        ocr: insufficientOcr,
        geolocation: missingGeo,
      },
      final_result: fusion,
      created_at: "2026-11-27T10:00:00Z",
      completed_at: "2026-11-27T10:00:01Z",
      processing_ms: 193,
      cached: false,
      content_sha256: null,
      error: null,
    };

    const statusPayload: ProcessingStatus = {
      schema_version: SCHEMA_VERSION,
      analysis_id: response.analysis_id,
      input_type: "video",
      status: "processing",
      stage: "processing_cv_ocr",
      progress_percent: 35,
      module_statuses: {
        nlp: "missing_results",
        vision: "processing",
        ocr: "processing",
        geolocation: "missing_results",
        fusion: "missing_results",
      },
      message: "Sampling 1 fps keyframes.",
      poll_after_ms: 1500,
      created_at: "2026-11-27T10:00:00Z",
      updated_at: "2026-11-27T10:00:02Z",
      error: null,
    };

    const history: AnalysisHistory = {
      schema_version: SCHEMA_VERSION,
      items: [
        {
          analysis_id: response.analysis_id,
          input_type: "image",
          status: "partial",
          risk_tier: "low",
          overall_risk_score: 0.25,
          confidence: 0.86,
          title_or_snippet: "Sample snippet",
          location_count: 0,
          created_at: "2026-11-27T10:00:00Z",
          completed_at: "2026-11-27T10:00:01Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
      has_next: false,
    };

    const errorPayload: ErrorResponse = {
      schema_version: SCHEMA_VERSION,
      error: {
        code: "MODEL_UNAVAILABLE",
        message: "Vision checkpoint missing.",
        retryable: true,
        details: null,
      },
      issues: [],
      request_id: "req_123",
      analysis_id: response.analysis_id,
      timestamp: "2026-11-27T10:00:01Z",
    };

    const verificationSample: EvidenceVerificationResult = {
      schema_version: SCHEMA_VERSION,
      status: "completed",
      status_reason: "Live RAG verification completed.",
      processing_ms: 95,
      cache_hit: false,
      overall_verdict: "supported",
      evidence_confidence: 0.79,
      grounded_summary: "Retrieved sources corroborate claim ([E1]).",
      fact_check: {
        status: "unavailable",
        status_reason: null,
        queries_searched: [],
        matches: [],
      },
      claimbuster: {
        status: "unavailable",
        status_reason: null,
        max_score: null,
        mean_score: null,
        top_claims: [],
      },
      news_coverage: {
        status: "available",
        status_reason: "Ok",
        provider: "gdelt",
        query: "Geneva",
        total_results: 1,
        articles: [],
      },
      knowledge_base: {
        status: "available",
        status_reason: "Ok",
        queries_searched: ["Geneva"],
        articles: [],
      },
      claims: [],
      evidence_passages: [],
    };

    expect(request.input_type).toBe("text");
    expect(response.final_result?.overall_risk_score).toBe(0.25);
    expect(statusPayload.stage).toBe("processing_cv_ocr");
    expect(history.items).toHaveLength(1);
    expect(errorPayload.error.code).toBe("MODEL_UNAVAILABLE");
    expect(verificationSample.overall_verdict).toBe("supported");
  });
});
