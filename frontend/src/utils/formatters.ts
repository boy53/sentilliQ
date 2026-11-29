import type {
  AnalysisStatus,
  FusionAssessmentLabel,
  LocationProvenance,
  ModuleStatus,
  ResolvedLocation,
  RiskTier,
} from "../types";

export function formatScorePercent(
  score: number | null | undefined,
  fractionDigits = 1,
): string {
  if (score === null || score === undefined || Number.isNaN(score)) {
    return "—";
  }
  const bounded = Math.max(0, Math.min(1, score));
  return `${(bounded * 100).toFixed(fractionDigits)}%`;
}

export function formatLatency(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || Number.isNaN(ms)) {
    return "—";
  }
  if (ms < 1000) {
    return `${Math.round(ms)} ms`;
  }
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (
    bytes === null ||
    bytes === undefined ||
    Number.isNaN(bytes) ||
    bytes < 0
  ) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unitIdx = 0;
  while (value >= 1024 && unitIdx < units.length - 1) {
    value /= 1024;
    unitIdx += 1;
  }
  return `${value.toFixed(1)} ${units[unitIdx]}`;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) {
    return "—";
  }
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return "—";
  }
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

const RISK_TIER_LABELS: Record<RiskTier, string> = {
  low: "Low risk",
  moderate: "Moderate risk",
  high: "High risk",
  inconclusive: "Inconclusive",
};

export function formatRiskTierLabel(tier: RiskTier | null | undefined): string {
  if (!tier) {
    return "Not scored";
  }
  return RISK_TIER_LABELS[tier];
}

const ASSESSMENT_LABELS: Record<FusionAssessmentLabel, string> = {
  higher_credibility_indicators: "Higher credibility",
  needs_verification: "Needs verification",
  suspicious_indicators: "Suspicious",
  insufficient_evidence: "Insufficient evidence",
};

export function formatAssessmentLabel(
  label: FusionAssessmentLabel | null | undefined,
): string {
  if (!label) {
    return "Not scored";
  }
  return ASSESSMENT_LABELS[label];
}

const MODULE_STATUS_LABELS: Record<ModuleStatus, string> = {
  success: "Done",
  low_confidence: "Low confidence",
  processing: "Running",
  unavailable_model: "Model unavailable",
  insufficient_input: "Not enough input",
  missing_results: "Not run",
  failure: "Failed",
};

export function formatModuleStatus(status: ModuleStatus): string {
  return MODULE_STATUS_LABELS[status];
}

export function isValidCoordinatePair(
  lat: number | null | undefined,
  lon: number | null | undefined,
): boolean {
  return (
    typeof lat === "number" &&
    typeof lon === "number" &&
    Number.isFinite(lat) &&
    Number.isFinite(lon) &&
    lat >= -90 &&
    lat <= 90 &&
    lon >= -180 &&
    lon <= 180
  );
}

export function resolveCountryName(
  countryCode: string | null | undefined,
): string | null {
  if (!countryCode || !countryCode.trim()) {
    return null;
  }
  const normalized = countryCode.trim().toUpperCase();
  try {
    if (
      typeof Intl !== "undefined" &&
      typeof Intl.DisplayNames === "function"
    ) {
      const displayNames = new Intl.DisplayNames(["en"], { type: "region" });
      return displayNames.of(normalized) ?? normalized;
    }
  } catch {
    return normalized;
  }
  return normalized;
}

export function formatLocationHierarchy(
  loc: Pick<
    ResolvedLocation,
    | "resolved_name"
    | "surface_form"
    | "country_code"
    | "admin_level"
    | "entity_type"
  >,
): {
  cityOrPlace: string;
  countryLabel: string | null;
  cityCountryLabel: string;
} {
  const parts = loc.resolved_name
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
  const countryFromIso = resolveCountryName(loc.country_code);
  const cityOrPlace =
    parts.length >= 2
      ? parts.slice(0, -1).join(", ")
      : parts[0] || loc.surface_form;
  const countryLabel =
    countryFromIso ?? (parts.length >= 2 ? parts[parts.length - 1] : null);
  const cityCountryLabel =
    countryLabel &&
    !cityOrPlace.toLowerCase().includes(countryLabel.toLowerCase())
      ? `${cityOrPlace}, ${countryLabel}`
      : cityOrPlace;

  return {
    cityOrPlace,
    countryLabel,
    cityCountryLabel,
  };
}

const LOCATION_PROVENANCE_LABELS: Record<LocationProvenance, string> = {
  user_text: "Mentioned in text",
  ocr_text: "Extracted via OCR",
  exif_gps: "Photo EXIF GPS",
};

export function formatLocationProvenance(
  provenance: LocationProvenance,
): string {
  return LOCATION_PROVENANCE_LABELS[provenance];
}

export function deriveHistoryAssessmentLabel(
  riskTier: RiskTier | null | undefined,
  status?: AnalysisStatus,
): string {
  if (status === "failed") {
    return "Analysis failed";
  }
  if (riskTier === "low") {
    return "Higher credibility";
  }
  if (riskTier === "moderate") {
    return "Needs verification";
  }
  if (riskTier === "high") {
    return "Suspicious";
  }
  if (riskTier === "inconclusive") {
    return "Insufficient evidence";
  }
  return "Not scored";
}
