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

export function FactVerifyPage() {
  return (
    <div>
      <PageHeader
        title="Verify a claim"
        description="Check a claim using cited evidence and save the report to History."
      />
      <TextAnalysisFeature verifyOnly />
    </div>
  );
}
