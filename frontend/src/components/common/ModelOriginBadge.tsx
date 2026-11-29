import type { ModelMetadata, ModuleStatus } from "../../types";
import { formatLatency, formatModuleStatus } from "../../utils";
import { Badge, type BadgeVariant } from "../ui";

export interface ModelOriginBadgeProps {
  status: ModuleStatus;
  modelMeta: ModelMetadata | null;
  className?: string;
}

export function ModelOriginBadge({
  status,
  modelMeta,
  className,
}: ModelOriginBadgeProps) {
  let variant: BadgeVariant = "outline";
  let label = formatModuleStatus(status);

  if (status === "unavailable_model") {
    variant = "neutral";
    label = "Model not loaded";
  } else if (modelMeta?.is_baseline) {
    variant = "warning";
    label = "Baseline heuristic";
  } else if (
    modelMeta &&
    (status === "success" || status === "low_confidence")
  ) {
    variant = "success";
    label = "Trained model";
  } else if (status === "missing_results") {
    variant = "outline";
    label = "Not applicable";
  }

  return (
    <Badge variant={variant} className={className}>
      {label}
    </Badge>
  );
}

export function ModelMetadataLine({
  modelMeta,
  status,
  statusReason,
}: {
  modelMeta: ModelMetadata | null;
  status: ModuleStatus;
  statusReason: string | null;
}) {
  if (status === "unavailable_model") {
    return (
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {statusReason || "Model not loaded."}
      </p>
    );
  }

  if (modelMeta) {
    const latencySuffix =
      modelMeta.latency_ms !== null
        ? ` · ${formatLatency(modelMeta.latency_ms)}`
        : "";
    if (modelMeta.is_baseline) {
      return (
        <p className="text-xs text-amber-700 dark:text-amber-300">
          Baseline rule ({modelMeta.model_id} v{modelMeta.model_version}
          {latencySuffix})
        </p>
      );
    }
    return (
      <p className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
        {modelMeta.model_id} v{modelMeta.model_version} · {modelMeta.runtime}
        {modelMeta.calibrated ? " · calibrated" : ""}
        {latencySuffix}
      </p>
    );
  }

  if (statusReason) {
    return (
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {statusReason}
      </p>
    );
  }

  return null;
}
