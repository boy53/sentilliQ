import { ArrowRight, MapPin, RotateCcw, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  BaseMapViewport,
  type MapAnalysisContext,
} from "../../components/map/BaseMapViewport";
import {
  Badge,
  Button,
  Card,
  ErrorAlert,
  LoadingState,
  RiskTierBadge,
  StatCard,
} from "../../components/ui";
import { useAnalysisSession } from "../../hooks";
import { getAnalysis, listAnalyses } from "../../services";
import type {
  AnalysisHistoryItem,
  AnalysisResponse,
  LocationEntityType,
  LocationProvenance,
} from "../../types";
import {
  deriveHistoryAssessmentLabel,
  formatLocationHierarchy,
  formatLocationProvenance,
  formatModuleStatus,
  formatScorePercent,
  formatTimestamp,
  isRequestCanceled,
  isValidCoordinatePair,
  normalizeApiError,
  resolveCountryName,
  type NormalizedApiError,
} from "../../utils";

const LEGEND_ITEMS = [
  { label: "Text", dotClass: "bg-teal-600" },
  { label: "OCR", dotClass: "bg-amber-500" },
  { label: "Photo GPS", dotClass: "bg-emerald-500" },
] as const;

export function GeographicalDashboardFeature() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { recentResponses, latestResponse, getCachedAnalysis } =
    useAnalysisSession();

  const requestedId = searchParams.get("analysisId") ?? "";

  const [historyItems, setHistoryItems] = useState<AnalysisHistoryItem[]>([]);
  const [activeReport, setActiveReport] = useState<AnalysisResponse | null>(
    () =>
      requestedId ? (getCachedAnalysis(requestedId) ?? null) : latestResponse,
  );
  const [provenanceFilter, setProvenanceFilter] = useState<
    LocationProvenance | "all"
  >("all");
  const [countryFilter, setCountryFilter] = useState<string>("all");
  const [entityTypeFilter, setEntityTypeFilter] = useState<
    LocationEntityType | "all"
  >("all");
  const [locationSearch, setLocationSearch] = useState("");
  const [selectedLocationIdx, setSelectedLocationIdx] = useState<number | null>(
    null,
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<NormalizedApiError | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      try {
        const res = await listAnalyses(
          { page: 1, page_size: 20 },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setHistoryItems(res.items);
          if (!requestedId && !latestResponse && res.items.length > 0) {
            const withGeo =
              res.items.find((item) => item.location_count > 0) ?? res.items[0];
            setSearchParams(
              { analysisId: withGeo.analysis_id },
              { replace: true },
            );
          }
        }
      } catch (err: unknown) {
        if (!isRequestCanceled(err) && !controller.signal.aborted) {
          setError(normalizeApiError(err));
        }
      }
    })();

    return () => controller.abort();
  }, [latestResponse, requestedId, setSearchParams]);

  useEffect(() => {
    setSelectedLocationIdx(null);
    if (!requestedId) {
      setActiveReport(latestResponse);
      return;
    }

    const cached = getCachedAnalysis(requestedId);
    if (cached) {
      setActiveReport(cached);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    void (async () => {
      try {
        const fetched = await getAnalysis(requestedId, controller.signal);
        if (!controller.signal.aborted) {
          setActiveReport(fetched);
          setLoading(false);
        }
      } catch (err: unknown) {
        if (!isRequestCanceled(err) && !controller.signal.aborted) {
          setError(normalizeApiError(err));
          setLoading(false);
        }
      }
    })();

    return () => controller.abort();
  }, [getCachedAnalysis, latestResponse, requestedId]);

  const geo = activeReport?.results.geolocation ?? null;

  const countryOptions = useMemo(() => {
    const map = new Map<string, string>();
    for (const loc of geo?.locations ?? []) {
      const code = loc.country_code?.trim().toUpperCase();
      if (code) {
        map.set(code, resolveCountryName(code) ?? code);
      }
    }
    return Array.from(map.entries()).sort((a, b) => a[1].localeCompare(b[1]));
  }, [geo?.locations]);

  const normalizedQuery = locationSearch.trim().toLowerCase();

  const resolvedLocations = useMemo(
    () =>
      (geo?.locations ?? []).filter((loc) => {
        if (!isValidCoordinatePair(loc.latitude, loc.longitude)) {
          return false;
        }
        if (provenanceFilter !== "all" && loc.provenance !== provenanceFilter) {
          return false;
        }
        if (
          countryFilter !== "all" &&
          (loc.country_code?.toUpperCase() ?? "") !== countryFilter
        ) {
          return false;
        }
        if (
          entityTypeFilter !== "all" &&
          loc.entity_type !== entityTypeFilter
        ) {
          return false;
        }
        if (normalizedQuery) {
          const countryName =
            resolveCountryName(loc.country_code)?.toLowerCase() ?? "";
          const haystack = [
            loc.resolved_name,
            loc.surface_form,
            loc.country_code ?? "",
            countryName,
            loc.context_snippet ?? "",
          ]
            .join(" ")
            .toLowerCase();
          if (!haystack.includes(normalizedQuery)) {
            return false;
          }
        }
        return true;
      }),
    [
      countryFilter,
      entityTypeFilter,
      geo?.locations,
      normalizedQuery,
      provenanceFilter,
    ],
  );

  const unresolvedMentions = useMemo(
    () =>
      (geo?.unresolved_mentions ?? []).filter((u) => {
        if (provenanceFilter !== "all" && u.provenance !== provenanceFilter) {
          return false;
        }
        if (entityTypeFilter !== "all" && u.entity_type !== entityTypeFilter) {
          return false;
        }
        if (normalizedQuery) {
          return u.surface_form.toLowerCase().includes(normalizedQuery);
        }
        return true;
      }),
    [
      entityTypeFilter,
      geo?.unresolved_mentions,
      normalizedQuery,
      provenanceFilter,
    ],
  );

  const hasActiveFilters =
    provenanceFilter !== "all" ||
    countryFilter !== "all" ||
    entityTypeFilter !== "all" ||
    locationSearch.trim() !== "";

  const resetFilters = () => {
    setProvenanceFilter("all");
    setCountryFilter("all");
    setEntityTypeFilter("all");
    setLocationSearch("");
    setSelectedLocationIdx(null);
  };

  const selectableIds = Array.from(
    new Map<string, string>([
      ...recentResponses.map((r): [string, string] => [
        r.analysis_id,
        `${r.input_type} · ${r.analysis_id.slice(0, 8)}`,
      ]),
      ...historyItems.map((h): [string, string] => [
        h.analysis_id,
        `${h.input_type} · ${h.title_or_snippet ? h.title_or_snippet.slice(0, 40) : h.analysis_id.slice(0, 8)}`,
      ]),
    ]).entries(),
  );

  const credibilityScore =
    activeReport?.final_result?.overall_risk_score !== null &&
    activeReport?.final_result?.overall_risk_score !== undefined
      ? Math.max(
          0,
          Math.min(1, 1 - activeReport.final_result.overall_risk_score),
        )
      : null;

  const analysisContext: MapAnalysisContext | null = activeReport
    ? {
        analysisId: activeReport.analysis_id,
        inputType: activeReport.input_type,
        status: activeReport.status,
        assessmentLabel: deriveHistoryAssessmentLabel(
          activeReport.final_result?.risk_tier ?? null,
          activeReport.status,
        ),
        riskTier: activeReport.final_result?.risk_tier ?? null,
        credibilityScore,
      }
    : null;

  const totalRawCoordinates = (geo?.locations ?? []).filter((loc) =>
    isValidCoordinatePair(loc.latitude, loc.longitude),
  ).length;
  const isFilteredOut =
    totalRawCoordinates > 0 && resolvedLocations.length === 0;

  return (
    <div className="space-y-6">
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Select analysis for geographical view"
          value={activeReport?.analysis_id ?? requestedId}
          onChange={(e) => {
            resetFilters();
            if (e.target.value) {
              setSearchParams({ analysisId: e.target.value });
            } else {
              setSearchParams({});
            }
          }}
          className="h-9 min-w-[210px] rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-800 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
        >
          {selectableIds.length === 0 && (
            <option value="">No analyses available</option>
          )}
          {selectableIds.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter locations by source"
          value={provenanceFilter}
          onChange={(e) => {
            setSelectedLocationIdx(null);
            setProvenanceFilter(e.target.value as LocationProvenance | "all");
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-800 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
        >
          <option value="all">All sources</option>
          <option value="user_text">Text</option>
          <option value="ocr_text">OCR</option>
          <option value="exif_gps">Photo GPS</option>
        </select>

        <select
          aria-label="Filter locations by country"
          value={countryFilter}
          onChange={(e) => {
            setSelectedLocationIdx(null);
            setCountryFilter(e.target.value);
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-800 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
        >
          <option value="all">All countries</option>
          {countryOptions.map(([code, name]) => (
            <option key={code} value={code}>
              {name} ({code})
            </option>
          ))}
        </select>

        <select
          aria-label="Filter locations by entity type"
          value={entityTypeFilter}
          onChange={(e) => {
            setSelectedLocationIdx(null);
            setEntityTypeFilter(e.target.value as LocationEntityType | "all");
          }}
          className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm text-slate-800 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
        >
          <option value="all">All entity types</option>
          <option value="GPE">GPE (City / Country)</option>
          <option value="LOC">LOC (Region / Feature)</option>
          <option value="FAC">FAC (Facility)</option>
          <option value="EXIF_GPS">EXIF GPS</option>
        </select>

        <label className="relative min-w-[190px] flex-1">
          <span className="sr-only">Search locations</span>
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            aria-label="Search locations"
            value={locationSearch}
            onChange={(e) => {
              setSelectedLocationIdx(null);
              setLocationSearch(e.target.value);
            }}
            placeholder="Filter by city, country, or mention..."
            className="h-9 w-full rounded-md border border-slate-200 bg-white pl-8 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-400"
          />
        </label>

        {hasActiveFilters && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={resetFilters}
            leftIcon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Reset filters
          </Button>
        )}
      </div>

      {error && (
        <ErrorAlert title="Couldn't load location data" error={error} />
      )}

      {loading && <LoadingState title="Loading locations" />}

      {activeReport && (
        <Card padding="sm">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                  Selected analysis
                </span>
                <Badge variant="outline" className="capitalize">
                  {activeReport.input_type}
                </Badge>
                <Badge variant="outline" className="capitalize">
                  {activeReport.status}
                </Badge>
                <RiskTierBadge
                  tier={activeReport.final_result?.risk_tier ?? null}
                />
                {geo && (
                  <Badge variant="info">
                    Geolocation: {formatModuleStatus(geo.status)}
                  </Badge>
                )}
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                Assessment:{" "}
                <span className="font-medium">
                  {deriveHistoryAssessmentLabel(
                    activeReport.final_result?.risk_tier ?? null,
                    activeReport.status,
                  )}
                </span>{" "}
                · Credibility{" "}
                <span className="tabular-nums font-medium">
                  {credibilityScore !== null
                    ? formatScorePercent(credibilityScore)
                    : "Unavailable"}
                </span>{" "}
                ·{" "}
                <time dateTime={activeReport.created_at}>
                  {formatTimestamp(activeReport.created_at)}
                </time>
              </p>
              {activeReport.final_result?.summary && (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {activeReport.final_result.summary}
                </p>
              )}
            </div>

            <Link
              to={`/results/${encodeURIComponent(activeReport.analysis_id)}`}
              className="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium text-sky-700 hover:underline dark:text-sky-400"
            >
              Open full report
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Resolved places"
          value={geo ? String(resolvedLocations.length) : "0"}
        />
        <StatCard
          label="Unresolved mentions"
          value={geo ? String(unresolvedMentions.length) : "0"}
        />
        <StatCard
          label="Photo GPS"
          value={geo?.exif_gps_present ? "Present" : "None"}
        />
        <StatCard
          label="Coordinate conflict"
          value={
            geo ? (geo.coordinate_conflict_detected ? "Detected" : "None") : "—"
          }
          status={geo?.coordinate_conflict_detected ? "warn" : "neutral"}
        />
      </div>

      {geo?.coordinate_conflict_detected && (
        <ErrorAlert
          title="Coordinate conflict detected"
          message={
            geo.conflict_summary ??
            "Photo GPS coordinates conflict with place mentions in text."
          }
        />
      )}

      <BaseMapViewport
        locations={resolvedLocations}
        selectedIndex={selectedLocationIdx}
        onSelectLocation={setSelectedLocationIdx}
        analysisContext={analysisContext}
        emptyTitle={
          isFilteredOut
            ? "No coordinates match active filters"
            : "No coordinates to display"
        }
        emptyDescription={
          isFilteredOut
            ? "Adjust or clear filters to see locations for this analysis."
            : activeReport
              ? "No coordinates found for this analysis."
              : "Run an analysis with place mentions or photo GPS to see locations here."
        }
        emptyAction={
          isFilteredOut ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={resetFilters}
            >
              Reset filters
            </Button>
          ) : !activeReport ? (
            <div className="flex flex-wrap justify-center gap-2">
              <Link
                to="/analyze/text"
                className="inline-flex h-8 items-center rounded-md bg-slate-900 px-3 text-xs font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
              >
                Analyze text
              </Link>
              <Link
                to="/analyze/image"
                className="inline-flex h-8 items-center rounded-md border border-slate-300 px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Analyze image
              </Link>
            </div>
          ) : undefined
        }
      />

      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500 dark:text-slate-400">
        <span>Sources:</span>
        {LEGEND_ITEMS.map((item) => (
          <span key={item.label} className="inline-flex items-center gap-1.5">
            <span
              className={`h-2 w-2 rounded-full ${item.dotClass}`}
              aria-hidden="true"
            />
            <span>{item.label}</span>
          </span>
        ))}
      </div>

      {geo &&
        (resolvedLocations.length > 0 || unresolvedMentions.length > 0) && (
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Resolved locations
              </h3>
              {resolvedLocations.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                  No resolved coordinates for the selected filter.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-200 dark:divide-slate-800">
                  {resolvedLocations.map((loc, idx) => {
                    const { cityOrPlace, countryLabel } =
                      formatLocationHierarchy(loc);
                    const isSelected = selectedLocationIdx === idx;
                    return (
                      <li
                        key={`${loc.resolved_name}-${idx}`}
                        className="flex flex-col gap-2 py-3 text-xs sm:flex-row sm:items-start sm:justify-between"
                      >
                        <div className="min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="font-medium text-slate-900 dark:text-slate-100">
                              {cityOrPlace}
                            </p>
                            {countryLabel && (
                              <Badge variant="outline">
                                {countryLabel}
                                {loc.country_code
                                  ? ` (${loc.country_code})`
                                  : ""}
                              </Badge>
                            )}
                          </div>
                          <p className="text-slate-500 dark:text-slate-400">
                            Mention: {loc.surface_form} ·{" "}
                            {formatLocationProvenance(loc.provenance)} ·{" "}
                            {loc.entity_type}
                            {loc.admin_level
                              ? ` · ${loc.admin_level}`
                              : ""} · {loc.provider}
                          </p>
                          {loc.context_snippet && (
                            <p className="text-[11px] italic text-slate-500 dark:text-slate-400">
                              &ldquo;{loc.context_snippet}&rdquo;
                            </p>
                          )}
                          {loc.ambiguity_note && (
                            <p className="text-[11px] text-amber-700 dark:text-amber-300">
                              {loc.ambiguity_note}
                            </p>
                          )}
                        </div>
                        <div className="flex shrink-0 items-center gap-3 sm:flex-col sm:items-end sm:gap-1">
                          <div className="text-right font-mono text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
                            <p>
                              {loc.latitude.toFixed(3)},{" "}
                              {loc.longitude.toFixed(3)}
                            </p>
                            <p>{formatScorePercent(loc.confidence)}</p>
                          </div>
                          <Button
                            type="button"
                            variant={isSelected ? "primary" : "ghost"}
                            size="sm"
                            onClick={() => setSelectedLocationIdx(idx)}
                            leftIcon={
                              <MapPin className="h-3 w-3" aria-hidden="true" />
                            }
                          >
                            {isSelected ? "Focused" : "Focus pin"}
                          </Button>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Card>

            <Card>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Unresolved mentions
              </h3>
              {unresolvedMentions.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                  No unresolved place mentions.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-200 dark:divide-slate-800">
                  {unresolvedMentions.map((u, idx) => (
                    <li
                      key={`${u.surface_form}-${idx}`}
                      className="flex items-center justify-between gap-3 py-2.5 text-xs"
                    >
                      <span className="font-medium text-slate-900 dark:text-slate-100">
                        {u.surface_form} ({u.entity_type} ·{" "}
                        {formatLocationProvenance(u.provenance)})
                      </span>
                      <span className="text-slate-500 dark:text-slate-400">
                        {u.reason}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        )}
    </div>
  );
}
