import type { ModuleResultBase } from "./common";
import type {
  GeocoderProvider,
  LocationEntityType,
  LocationProvenance,
} from "./enums";

export interface ResolvedLocation {
  surface_form: string;
  resolved_name: string;
  entity_type: LocationEntityType;
  provenance: LocationProvenance;
  latitude: number;
  longitude: number;
  country_code: string | null;
  admin_level: string | null;
  provider: GeocoderProvider;
  confidence: number;
  context_snippet: string | null;
  ambiguity_note: string | null;
}

export type UnresolvedLocationReason =
  "rate_limited" | "geocoder_offline" | "no_match" | "ambiguous_low_confidence";

export interface UnresolvedLocationMention {
  surface_form: string;
  entity_type: LocationEntityType;
  provenance: LocationProvenance;
  reason: UnresolvedLocationReason;
}

export interface GeolocationResult extends ModuleResultBase {
  locations: ResolvedLocation[];
  unresolved_mentions: UnresolvedLocationMention[];
  exif_gps_present: boolean;
  coordinate_conflict_detected: boolean;
  conflict_summary: string | null;
}

export type GeoResult = GeolocationResult;
