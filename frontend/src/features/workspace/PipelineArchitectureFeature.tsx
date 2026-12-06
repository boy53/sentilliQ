import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ModalityWeightBar,
  type ModalityWeightSegment,
} from "../../components/ui";

const PIPELINES = [
  {
    name: "Text",
    steps: "NLP → Geolocation → Fusion",
  },
  {
    name: "Image",
    steps: "Vision + OCR → NLP → Geolocation → Fusion",
  },
  {
    name: "Video",
    steps: "Frame sampling → Vision + OCR → NLP → Geolocation → Fusion",
  },
] as const;

const DEFAULT_WEIGHTS: ModalityWeightSegment[] = [
  { modality: "NLP", weight: 0.5, active: true, tone: "cobalt" },
  { modality: "Vision", weight: 0.35, active: true, tone: "sky" },
  { modality: "OCR", weight: 0.15, active: true, tone: "stone" },
];

export function PipelineArchitectureFeature() {
  return (
    <section aria-labelledby="pipelines-heading" className="space-y-4">
      <h3 id="pipelines-heading" className="text-sm font-semibold text-ink">
        Pipelines
      </h3>

      <Card padding="none">
        <ul className="divide-y divide-border-subtle">
          {PIPELINES.map((pipeline) => (
            <li key={pipeline.name} className="space-y-0.5 px-5 py-4">
              <p className="text-sm font-medium text-ink">{pipeline.name}</p>
              <p className="text-sm text-ink-muted">{pipeline.steps}</p>
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Fusion weights</CardTitle>
            <CardDescription>
              How module scores are combined. Unavailable modules are left out
              and the rest are rescaled.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <ModalityWeightBar items={DEFAULT_WEIGHTS} label="Default weights" />
        </CardContent>
      </Card>
    </section>
  );
}
