import { PageHeader } from "../components/common/PageHeader";
import { VideoAnalysisFeature } from "../features/video-analysis/VideoAnalysisFeature";

export function VideoAnalysisPage() {
  return (
    <div>
      <PageHeader
        title="Video analysis"
        description="Check a short clip for manipulated frames and on-screen text."
      />
      <VideoAnalysisFeature />
    </div>
  );
}
