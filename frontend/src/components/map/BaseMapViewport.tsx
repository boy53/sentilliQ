import { latLngBounds } from "leaflet";
import { Info, MapPin } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import {
  CircleMarker,
  MapContainer,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import { Link } from "react-router-dom";
import type {
  AnalysisStatus,
  InputType,
  LocationProvenance,
  ResolvedLocation,
  RiskTier,
} from "../../types";
import {
  cn,
  formatLocationHierarchy,
  formatLocationProvenance,
  formatScorePercent,
  isValidCoordinatePair,
} from "../../utils";
import { Badge, Card, RiskTierBadge } from "../ui";

const MARKER_COLORS: Record<LocationProvenance, string> = {
  user_text: "#6366f1",
  ocr_text: "#f59e0b",
  exif_gps: "#10b981",
};

export interface MapAnalysisContext {
  analysisId: string;
  inputType: InputType;
  status: AnalysisStatus;
  assessmentLabel: string;
  riskTier: RiskTier | null;
  credibilityScore: number | null;
}

export interface BaseMapViewportProps {
  locations?: ResolvedLocation[];
  selectedIndex?: number | null;
  onSelectLocation?: (index: number) => void;
  analysisContext?: MapAnalysisContext | null;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyAction?: ReactNode;
}

function MapViewportSync({
  locations,
  selectedIndex,
}: {
  locations: ResolvedLocation[];
  selectedIndex: number | null;
}) {
  const map = useMap();

  useEffect(() => {
    if (locations.length === 0) {
      return;
    }
    try {
      const size = map.getSize();
      if (size.x <= 0 || size.y <= 0) {
        return;
      }

      if (selectedIndex !== null && locations[selectedIndex]) {
        const target = locations[selectedIndex];
        map.setView(
          [target.latitude, target.longitude],
          Math.max(map.getZoom(), 6),
          { animate: false },
        );
        return;
      }

      if (locations.length === 1) {
        map.setView([locations[0].latitude, locations[0].longitude], 5, {
          animate: false,
        });
        return;
      }

      const bounds = latLngBounds(
        locations.map(
          (loc) => [loc.latitude, loc.longitude] as [number, number],
        ),
      );
      map.fitBounds(bounds, {
        padding: [36, 36],
        maxZoom: 8,
        animate: false,
      });
    } catch {
      // Ignore viewport sizing errors in headless/zero-size DOM environments.
    }
  }, [locations, map, selectedIndex]);

  return null;
}

export function BaseMapViewport({
  locations = [],
  selectedIndex = null,
  onSelectLocation,
  analysisContext = null,
  emptyTitle = "No coordinates to display",
  emptyDescription = "No locations found for this selection.",
  emptyAction,
}: BaseMapViewportProps) {
  const validLocations = locations.filter((loc) =>
    isValidCoordinatePair(loc.latitude, loc.longitude),
  );

  const center: [number, number] =
    validLocations.length > 0
      ? [validLocations[0].latitude, validLocations[0].longitude]
      : [20, 0];
  const zoom = validLocations.length > 0 ? 4 : 2;

  return (
    <Card padding="none" className="overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Locations
          </h3>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {validLocations.length > 0
              ? `${validLocations.length} ${validLocations.length === 1 ? "location" : "locations"}`
              : "No coordinates"}
          </p>
        </div>

        <p className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-300">
          <Info
            className="h-3.5 w-3.5 shrink-0 text-slate-500"
            aria-hidden="true"
          />
          <span>
            Markers show places mentioned in the content, not where it came
            from.
          </span>
        </p>
      </div>

      {validLocations.length === 0 ? (
        <div
          role="status"
          aria-live="polite"
          className="flex min-h-[16rem] flex-col items-center justify-center bg-slate-50/70 px-6 py-10 text-center dark:bg-slate-950/40"
        >
          <MapPin
            className="h-6 w-6 text-slate-400 dark:text-slate-500"
            aria-hidden="true"
          />
          <p className="mt-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
            {emptyTitle}
          </p>
          <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-500 dark:text-slate-400">
            {emptyDescription}
          </p>
          {emptyAction && <div className="mt-4">{emptyAction}</div>}
        </div>
      ) : (
        <>
          <div className="leaflet-pane-contained h-96 w-full bg-slate-100 dark:bg-slate-950">
            <MapContainer
              center={center}
              zoom={zoom}
              scrollWheelZoom
              className="h-full w-full"
            >
              <MapViewportSync
                locations={validLocations}
                selectedIndex={selectedIndex}
              />
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              {validLocations.map((loc, idx) => {
                const isSelected = selectedIndex === idx;
                const { cityOrPlace, countryLabel, cityCountryLabel } =
                  formatLocationHierarchy(loc);

                return (
                  <CircleMarker
                    key={`${loc.resolved_name}-${loc.latitude}-${loc.longitude}-${idx}`}
                    center={[loc.latitude, loc.longitude]}
                    radius={isSelected ? 10 : 7}
                    eventHandlers={{
                      click: () => onSelectLocation?.(idx),
                    }}
                    pathOptions={{
                      color: MARKER_COLORS[loc.provenance],
                      fillColor: MARKER_COLORS[loc.provenance],
                      fillOpacity: isSelected ? 0.95 : 0.75,
                      weight: isSelected ? 3 : 2,
                    }}
                  >
                    <Tooltip direction="top" offset={[0, -8]}>
                      <div className="text-[11px]">
                        <p className="font-semibold">
                          {cityCountryLabel}
                          {loc.country_code ? ` (${loc.country_code})` : ""}
                        </p>
                        <p>{formatLocationProvenance(loc.provenance)}</p>
                      </div>
                    </Tooltip>
                    <Popup>
                      <div className="min-w-[200px] space-y-1.5 text-xs text-slate-800">
                        <div>
                          <p className="font-semibold text-slate-900">
                            {cityOrPlace}
                          </p>
                          {countryLabel && (
                            <p className="text-[11px] text-slate-600">
                              {countryLabel}
                              {loc.country_code ? ` · ${loc.country_code}` : ""}
                            </p>
                          )}
                        </div>

                        <div className="space-y-0.5 text-[11px] text-slate-600">
                          <p>
                            <span className="font-medium text-slate-800">
                              Mention:
                            </span>{" "}
                            {loc.surface_form}
                          </p>
                          <p>
                            <span className="font-medium text-slate-800">
                              Source:
                            </span>{" "}
                            {formatLocationProvenance(loc.provenance)} ·{" "}
                            {loc.entity_type}
                            {loc.admin_level ? ` (${loc.admin_level})` : ""}
                          </p>
                          <p className="font-mono tabular-nums">
                            {loc.latitude.toFixed(4)},{" "}
                            {loc.longitude.toFixed(4)} · {loc.provider} ·{" "}
                            {formatScorePercent(loc.confidence)}
                          </p>
                        </div>

                        {loc.context_snippet && (
                          <p className="rounded bg-slate-100 px-2 py-1 text-[11px] italic text-slate-700">
                            &ldquo;{loc.context_snippet}&rdquo;
                          </p>
                        )}

                        {loc.ambiguity_note && (
                          <p className="text-[11px] text-amber-700">
                            {loc.ambiguity_note}
                          </p>
                        )}

                        {analysisContext && (
                          <div className="space-y-1 border-t border-slate-200 pt-1.5 text-[11px]">
                            <p className="font-medium text-slate-800">
                              Analysis ({analysisContext.inputType}):{" "}
                              {analysisContext.assessmentLabel}
                            </p>
                            <p className="text-slate-600">
                              Credibility:{" "}
                              {analysisContext.credibilityScore !== null
                                ? formatScorePercent(
                                    analysisContext.credibilityScore,
                                  )
                                : "Unavailable"}
                            </p>
                            <Link
                              to={`/results/${encodeURIComponent(analysisContext.analysisId)}`}
                              className="inline-block font-medium text-slate-900 hover:underline dark:text-slate-100"
                            >
                              Open full report
                            </Link>
                          </div>
                        )}

                        <p className="border-t border-slate-200 pt-1 text-[10px] text-slate-500">
                          Mentioned location
                        </p>
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>
          </div>

          <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-800">
            <ul
              aria-label="Map marker locations"
              className="flex flex-wrap items-center gap-2"
            >
              {validLocations.map((loc, idx) => {
                const isSelected = selectedIndex === idx;
                const { cityCountryLabel } = formatLocationHierarchy(loc);
                return (
                  <li
                    key={`${loc.resolved_name}-${loc.latitude}-${loc.longitude}-pill-${idx}`}
                  >
                    <button
                      type="button"
                      onClick={() => onSelectLocation?.(idx)}
                      aria-pressed={isSelected}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors",
                        isSelected
                          ? "border-slate-500 bg-slate-100 text-slate-800 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200"
                          : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800",
                      )}
                    >
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{
                          backgroundColor: MARKER_COLORS[loc.provenance],
                        }}
                        aria-hidden="true"
                      />
                      <span>{cityCountryLabel}</span>
                      {loc.country_code && (
                        <Badge
                          variant="outline"
                          className="px-1.5 py-0 text-[10px]"
                        >
                          {loc.country_code}
                        </Badge>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
            {analysisContext && (
              <div className="mt-2.5 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2 text-[11px] text-slate-500 dark:border-slate-800/80 dark:text-slate-400">
                <span>Linked report:</span>
                <RiskTierBadge tier={analysisContext.riskTier} />
                <span className="capitalize">
                  {analysisContext.inputType} ·{" "}
                  {analysisContext.assessmentLabel}
                </span>
              </div>
            )}
          </div>
        </>
      )}
    </Card>
  );
}
