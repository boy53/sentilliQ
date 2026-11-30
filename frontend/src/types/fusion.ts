import type { ModelMetadata, ModuleResultBase } from "./common";
import type { ModalityName, ModuleStatus, RiskTier } from "./enums";

export const DEFAULT_AI_DISCLAIMER =
  "Outputs reflect linguistic credibility signals, not fact-checking against live sources, and probabilistic linguistic and forensic indicators." as const;

export type FusionAssessmentLabel =
  | "higher_credibility_indicators"
  | "needs_verification"
  | "suspicious_indicators"
  | "insufficient_evidence";

export interface CrossModalConsistency {
  status: ModuleStatus;
  similarity_score: number | null;
  confidence: number | null;
  mismatch_suspected: boolean | null;
  summary: string | null;
  model_meta: ModelMetadata | null;
}

export interface ModalityContribution {
  modality: ModalityName;
  module_status: ModuleStatus;
  included_in_score: boolean;
  raw_risk_score: number | null;
  base_weight: number;
  normalized_weight: number;
  rationale: string | null;
}

export interface FusionResult extends ModuleResultBase {
  overall_risk_score: number | null;
  risk_tier: RiskTier;
  assessment_label?: FusionAssessmentLabel | null;
  summary: string;
  disclaimer: string;
  cross_modal: CrossModalConsistency | null;
  contributions: ModalityContribution[];
  evaluated_modalities: ModalityName[];
  unavailable_modalities: ModalityName[];
  key_findings: string[];
}
