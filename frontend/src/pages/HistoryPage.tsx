import { PageHeader } from "../components/common/PageHeader";
import { HistoryListFeature } from "../features/history/HistoryListFeature";

export function HistoryPage() {
  return (
    <div>
      <PageHeader title="History" description="Past analyses." />
      <HistoryListFeature />
    </div>
  );
}
