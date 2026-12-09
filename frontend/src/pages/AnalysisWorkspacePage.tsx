import { FileText, Film, Image as ImageIcon, Link2 } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { ImageAnalysisFeature } from "../features/image-analysis/ImageAnalysisFeature";
import { TextAnalysisFeature } from "../features/text-analysis/TextAnalysisFeature";
import { UrlAnalysisFeature } from "../features/url-analysis/UrlAnalysisFeature";
import { VideoAnalysisFeature } from "../features/video-analysis/VideoAnalysisFeature";
import { cn } from "../utils";

const MODES = [
  { id: "text", label: "Text", icon: FileText, Feature: TextAnalysisFeature },
  { id: "url", label: "URL", icon: Link2, Feature: UrlAnalysisFeature },
  {
    id: "image",
    label: "Image",
    icon: ImageIcon,
    Feature: ImageAnalysisFeature,
  },
  { id: "video", label: "Video", icon: Film, Feature: VideoAnalysisFeature },
] as const;

type AnalysisMode = (typeof MODES)[number]["id"];

export function AnalysisWorkspacePage() {
  const [params, setParams] = useSearchParams();
  const activeIndex = Math.max(
    0,
    MODES.findIndex(({ id }) => id === params.get("mode")),
  );
  const activeMode = MODES[activeIndex].id;
  const [openedModes, setOpenedModes] = useState<Set<AnalysisMode>>(
    () => new Set([activeMode]),
  );
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    setOpenedModes((current) =>
      current.has(activeMode) ? current : new Set([...current, activeMode]),
    );
  }, [activeMode]);

  function selectMode(mode: AnalysisMode) {
    if (mode !== activeMode) {
      setParams({ mode });
    }
  }

  function handleTabKey(
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) {
    const last = MODES.length - 1;
    let nextIndex: number;
    switch (event.key) {
      case "ArrowLeft":
        nextIndex = index === 0 ? last : index - 1;
        break;
      case "ArrowRight":
        nextIndex = index === last ? 0 : index + 1;
        break;
      case "Home":
        nextIndex = 0;
        break;
      case "End":
        nextIndex = last;
        break;
      default:
        return;
    }
    event.preventDefault();
    selectMode(MODES[nextIndex].id);
    tabRefs.current[nextIndex]?.focus();
  }

  return (
    <div>
      <div className="mx-auto mb-7 max-w-3xl pt-3 text-center sm:mb-9 sm:pt-8">
        <h1 className="font-display text-3xl font-medium tracking-tight text-ink sm:text-4xl">
          What would you like to analyze?
        </h1>
        <p className="mt-2 text-sm text-ink-secondary">
          Check a claim, webpage, image, or video.
        </p>
      </div>

      <div
        role="tablist"
        aria-label="Analysis type"
        className="mx-auto grid w-full max-w-3xl grid-cols-4 gap-1 rounded-t-2xl border border-border-subtle bg-surface p-2"
      >
        {MODES.map(({ id, label, icon: Icon }, index) => {
          const selected = id === activeMode;
          return (
            <button
              key={id}
              ref={(element) => {
                tabRefs.current[index] = element;
              }}
              id={"analysis-tab-" + id}
              role="tab"
              type="button"
              aria-controls={"analysis-panel-" + id}
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              className={cn(
                "flex min-h-11 min-w-0 items-center justify-center gap-1.5 rounded-lg px-2 text-xs font-medium transition-colors sm:gap-2 sm:text-sm",
                selected
                  ? "bg-accent/10 text-accent"
                  : "text-ink-secondary hover:bg-elevated hover:text-ink",
              )}
              onClick={() => selectMode(id)}
              onKeyDown={(event) => handleTabKey(event, index)}
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
              {label}
            </button>
          );
        })}
      </div>

      {MODES.map(({ id, Feature }) => (
        <section
          key={id}
          role="tabpanel"
          id={"analysis-panel-" + id}
          aria-labelledby={"analysis-tab-" + id}
          hidden={id !== activeMode}
        >
          {(id === activeMode || openedModes.has(id)) && <Feature />}
        </section>
      ))}
    </div>
  );
}
