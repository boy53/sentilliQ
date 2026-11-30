import { PageHeader } from "../components/common/PageHeader";
import { UrlAnalysisFeature } from "../features/url-analysis/UrlAnalysisFeature";

export function UrlAnalysisPage() {
  return (
    <div>
      <PageHeader
        title="URL analysis"
        description="Analyze an article or webpage URL with text, image, and fact-check evidence."
      />
      <UrlAnalysisFeature />
    </div>
  );
}
