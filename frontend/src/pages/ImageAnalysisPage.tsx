import { PageHeader } from "../components/common/PageHeader";
import { ImageAnalysisFeature } from "../features/image-analysis/ImageAnalysisFeature";

export function ImageAnalysisPage() {
  return (
    <div>
      <PageHeader
        title="Image analysis"
        description="Check an image, meme, or screenshot for signs of manipulation."
      />
      <ImageAnalysisFeature />
    </div>
  );
}
