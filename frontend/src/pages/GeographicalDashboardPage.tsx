import { PageHeader } from "../components/common/PageHeader";
import { GeographicalDashboardFeature } from "../features/map/GeographicalDashboardFeature";

export function GeographicalDashboardPage() {
  return (
    <div>
      <PageHeader
        title="Geographical dashboard"
        description="Places mentioned in analyzed content."
      />
      <GeographicalDashboardFeature />
    </div>
  );
}
