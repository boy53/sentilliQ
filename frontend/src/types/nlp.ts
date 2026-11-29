import type { ModuleResultBase } from "./common";
import type { BiasSlant, LocationEntityType, RiskTier } from "./enums";

export type EvidenceSignalType =
  "misinformation_risk" | "bias_framing" | "sensationalism" | "loaded_language";

export type EvidenceSource = "user_text" | "ocr_text" | "combined";

export type NLPVerdict =
  | "potentially_fake"
  | "potentially_reliable"
  | "uncertain"
  | "insufficient_information";

export interface NamedEntity {
  text: string;
  label: string;
  start_char: number;
  end_char: number;
  source: EvidenceSource;
  is_geographic: boolean;
  location_entity_type: Exclude<LocationEntityType, "EXIF_GPS"> | null;
  confidence: number | null;
}

export interface EvidenceSpan {
  text: string;
  start_char: number | null;
  end_char: number | null;
  impact_score: number;
  signal_type: EvidenceSignalType;
  source: EvidenceSource;
}

export interface CredibilityPrediction {
  risk_score: number;
  risk_tier: Exclude<RiskTier, "inconclusive">;
  confidence: number;
}

export interface BiasProbabilities {
  left: number;
  center: number;
  right: number;
}

export interface MediaBiasPrediction {
  slant: BiasSlant;
  probabilities: BiasProbabilities;
  loaded_language_score: number | null;
  confidence: number;
}

export interface NLPResult extends ModuleResultBase {
  alphabetic_token_count: number;
  verdict: NLPVerdict | null;
  predicted_label: string | null;
  label_probabilities: Record<string, number>;
  credibility: CredibilityPrediction | null;
  bias: MediaBiasPrediction | null;
  sensationalism_score: number | null;
  evidence_spans: EvidenceSpan[];
  entities: NamedEntity[];
}
