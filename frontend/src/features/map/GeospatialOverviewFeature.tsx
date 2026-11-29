import { BaseMapViewport } from "../../components/map/BaseMapViewport";

const LEGEND_ITEMS = [
  { label: "Text", dotClass: "bg-indigo-500" },
  { label: "OCR", dotClass: "bg-amber-500" },
  { label: "Photo GPS", dotClass: "bg-emerald-500" },
] as const;

export function GeospatialOverviewFeature() {
  return (
    <div className="space-y-4">
      <BaseMapViewport />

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
    </div>
  );
}
