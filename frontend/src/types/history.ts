import type { AnalysisStatus, InputType, RiskTier } from "./enums";

export interface AnalysisHistoryItem {
  analysis_id: string;
  input_type: InputType;
  status: AnalysisStatus;
  risk_tier: RiskTier | null;
  overall_risk_score: number | null;
  confidence: number | null;
  title_or_snippet: string | null;
  location_count: number;
  created_at: string;
  completed_at: string | null;
}

export interface AnalysisHistoryQuery {
  page?: number;
  page_size?: number;
  input_type?: InputType | null;
  status?: AnalysisStatus | null;
  risk_tier?: RiskTier | null;
  search?: string | null;
}

export interface AnalysisHistory {
  schema_version: string;
  items: AnalysisHistoryItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
}
