import type { AnalysisResponse } from "./analysis";
import type { GeolocationResult } from "./geolocation";

export type VerificationSourceStatus =
  "available" | "unavailable" | "disabled" | "error";

export type NewsStanceHint = "corroborating" | "contradicting" | "related";

export type EvidenceVerdict =
  "supported" | "partially_supported" | "contested" | "refuted" | "unverified";

export type EvidenceSourceType =
  "fact_check" | "wikipedia" | "news" | "reference";

export type ClaimVerificationStatus =
  "supported" | "contested" | "refuted" | "unverified";

export type EventClusterStance =
  "corroborating" | "contradicting" | "contested" | "related";

export interface FactCheckMatch {
  claim_text: string;
  claimant: string | null;
  textual_rating: string | null;
  publisher_name: string | null;
  publisher_site: string | null;
  review_url: string | null;
  title: string | null;
  review_date: string | null;
}

export interface FactCheckSourceResult {
  status: VerificationSourceStatus;
  status_reason: string | null;
  queries_searched: string[];
  matches: FactCheckMatch[];
}

export interface ClaimBusterClaimScore {
  sentence: string;
  score: number;
}

export interface ClaimBusterSourceResult {
  status: VerificationSourceStatus;
  status_reason: string | null;
  max_score: number | null;
  mean_score: number | null;
  top_claims: ClaimBusterClaimScore[];
}

export interface NewsCoverageArticle {
  title: string;
  source_name: string | null;
  author: string | null;
  url: string;
  published_at: string | null;
  description: string | null;
  stance_hint: NewsStanceHint;
  relevance_score?: number | null;
}

export interface NewsVerificationSourceResult {
  status: VerificationSourceStatus;
  status_reason: string | null;
  provider?: string | null;
  query: string | null;
  total_results: number;
  articles: NewsCoverageArticle[];
}

export interface KnowledgeArticle {
  title: string;
  extract: string;
  url: string;
  source_name: string;
  relevance_score?: number | null;
}

export interface KnowledgeSourceResult {
  status: VerificationSourceStatus;
  status_reason: string | null;
  queries_searched: string[];
  articles: KnowledgeArticle[];
}

export interface EvidencePassage {
  id: string;
  source_type: EvidenceSourceType;
  provider: string;
  title: string;
  snippet: string;
  url: string | null;
  publisher: string | null;
  published_at: string | null;
  relevance_score: number;
  semantic_score?: number | null;
  stance: NewsStanceHint;
  stance_confidence?: number | null;
  matched_claim_index: number | null;
  event_cluster?: number | null;
  rating: string | null;
}

export interface EventClusterSummary {
  cluster_id: number;
  label: string;
  event_date: string | null;
  stance: EventClusterStance;
  passage_ids: string[];
  source_count: number;
  publishers: string[];
  coherence_score: number | null;
  summary: string | null;
}

export interface ClaimVerificationItem {
  claim_text: string;
  check_worthiness: number;
  status: ClaimVerificationStatus;
  supporting_count: number;
  contradicting_count: number;
  related_count: number;
  evidence_ids: string[];
  rationale: string;
}

export interface EvidenceVerificationResult {
  schema_version: string;
  status: "completed" | "partial" | "unavailable";
  status_reason: string | null;
  processing_ms: number | null;
  cache_hit?: boolean;
  overall_verdict?: EvidenceVerdict;
  verdict?: "REAL" | "FAKE" | "SUSPICIOUS" | "UNCERTAIN" | null;
  evidence_confidence?: number | null;
  grounded_summary?: string | null;
  fact_check: FactCheckSourceResult;
  claimbuster: ClaimBusterSourceResult;
  news_coverage: NewsVerificationSourceResult;
  knowledge_base?: KnowledgeSourceResult | null;
  claims?: ClaimVerificationItem[];
  evidence_passages?: EvidencePassage[];
  event_clusters?: EventClusterSummary[];
}

export interface UrlExtractionSummary {
  submitted_url: string;
  final_url: string;
  page_title: string | null;
  page_kind?: "article" | "webpage" | null;
  content_type: string;
  content_length_bytes: number;
  extracted_text_chars: number;
  images_found: number;
  images_analyzed: number;
  primary_image_url: string | null;
}

export interface FactVerifyRequest {
  schema_version?: string;
  claim: string;
  title?: string | null;
  skip_cache?: boolean;
}

export interface FactVerifyResponse {
  schema_version: string;
  claim: string;
  verification: EvidenceVerificationResult;
  proof_markdown?: string;
  analysis?: AnalysisResponse;
  geolocation?: GeolocationResult | null;
}
