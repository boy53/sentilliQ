import { PageHeader } from "../components/common/PageHeader";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../components/ui";
import { DEFAULT_AI_DISCLAIMER } from "../types";

const MODULE_ROWS = [
  {
    name: "NLP",
    role: "Assesses text credibility signals and extracts named places and people (media-bias and loaded-language classifiers are currently unavailable).",
  },
  {
    name: "Vision",
    role: "Checks images and video frames for editing, deepfake faces, and suspicious metadata.",
  },
  {
    name: "OCR",
    role: "Reads text inside images, screenshots, and video frames.",
  },
  {
    name: "Geolocation",
    role: "Turns place names and photo GPS into map coordinates.",
  },
  {
    name: "Score fusion",
    role: "Combines module scores (default weights: NLP 50%, Vision 35%, OCR 15%).",
  },
] as const;

const LIMITATIONS = [
  DEFAULT_AI_DISCLAIMER,
  "Models detect patterns; they don't fact-check against live news sources.",
  "Modules that aren't loaded are skipped and don't lower the score.",
  "'Baseline heuristic' results come from fallback rules, not trained models.",
  "Limits: English text 50–10,000 characters; images up to 10 MB (JPEG, PNG, WebP); videos up to 50 MB and 60 s (MP4, WebM).",
] as const;

export function AboutProjectPage() {
  return (
    <div>
      <PageHeader
        title="About project"
        description="How the system works and what it can't do."
      />

      <div className="space-y-6">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Pipeline modules</CardTitle>
              <CardDescription>
                Five modules run by the backend.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <ul className="divide-y divide-slate-200 dark:divide-slate-800">
              {MODULE_ROWS.map((row) => (
                <li
                  key={row.name}
                  className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[140px_1fr] sm:gap-4"
                >
                  <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {row.name}
                  </span>
                  <span className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                    {row.role}
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Result labels</CardTitle>
              <CardDescription>
                Each result shows where it came from.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-2 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            <p>
              <strong className="font-medium text-slate-800 dark:text-slate-200">
                Trained model:
              </strong>{" "}
              Produced by a trained checkpoint.
            </p>
            <p>
              <strong className="font-medium text-slate-800 dark:text-slate-200">
                Baseline heuristic:
              </strong>{" "}
              Produced by a simple fallback rule; no trained model is loaded.
            </p>
            <p>
              <strong className="font-medium text-slate-800 dark:text-slate-200">
                Model not loaded:
              </strong>{" "}
              The module didn&apos;t run and is left out of the score.
            </p>
          </CardContent>
        </Card>

        <Card variant="subtle">
          <CardHeader>
            <div>
              <CardTitle>Known limitations</CardTitle>
            </div>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-2 pl-4 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
              {LIMITATIONS.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
