import { PageHeader } from "../components/common/PageHeader";
import { TextAnalysisFeature } from "../features/text-analysis/TextAnalysisFeature";

export function TextAnalysisPage() {
  return (
    <div>
      <PageHeader
        title="Text analysis"
        description="Check a claim or news excerpt for credibility signals."
      />
      <TextAnalysisFeature />
    </div>
  );
}
