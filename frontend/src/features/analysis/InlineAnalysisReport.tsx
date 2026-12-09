import { ArrowUpRight } from "lucide-react";
import { useId } from "react";
import { Link } from "react-router-dom";
import { Badge } from "../../components/ui";
import type { AnalysisResponse } from "../../types";
import { AnalysisReportView } from "../results/AnalysisReportView";

export function InlineAnalysisReport({
  response,
}: {
  response: AnalysisResponse;
}) {
  const headingId = useId();

  return (
    <section aria-labelledby={headingId} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 id={headingId} className="text-sm font-semibold text-ink">
            Analysis results
          </h2>
          {response.status === "partial" && (
            <Badge variant="warning">Partial</Badge>
          )}
        </div>
        <Link
          to={"/results/" + encodeURIComponent(response.analysis_id)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-hover hover:underline"
        >
          Open full results report
          <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </div>
      <AnalysisReportView response={response} />
    </section>
  );
}
