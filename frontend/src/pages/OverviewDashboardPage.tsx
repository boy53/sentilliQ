import { PageHeader } from "../components/common/PageHeader";
import { OverviewDashboardFeature } from "../features/dashboard/OverviewDashboardFeature";

export function OverviewDashboardPage() {
  return (
    <div>
      <PageHeader
        title="Overview"
        description="Recent analyses and system status."
      />
      <OverviewDashboardFeature />
    </div>
  );
}
