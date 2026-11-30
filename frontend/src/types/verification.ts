export type VerificationSourceStatus =
  "available" | "unavailable" | "disabled" | "error";

export type NewsStanceHint = "corroborating" | "contradicting" | "related";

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
}

export interface NewsVerificationSourceResult {
  status: VerificationSourceStatus;
  status_reason: string | null;
  query: string | null;
  total_results: number;
  articles: NewsCoverageArticle[];
}

export interface EvidenceVerificationResult {
  schema_version: string;
  status: "completed" | "partial" | "unavailable";
  status_reason: string | null;
  processing_ms: number | null;
  fact_check: FactCheckSourceResult;
  claimbuster: ClaimBusterSourceResult;
  news_coverage: NewsVerificationSourceResult;
}

export interface UrlExtractionSummary {
  submitted_url: string;
  final_url: string;
  page_title: string | null;
  content_type: string;
  content_length_bytes: number;
  extracted_text_chars: number;
  images_found: number;
  images_analyzed: number;
  primary_image_url: string | null;
}
