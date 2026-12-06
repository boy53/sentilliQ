# DESIGN.md — sentilliQ

## Identity
- **Product:** sentilliQ — multimodal misinformation verification workspace (text, URL, image, video, geolocation).
- **Visual Language:** Editorial verification desk. Warm archival paper and crisp charcoal ink in light mode; deep slate-charcoal ink in dark mode. Calm, evidence-first, newsroom precision.
- **Dial:** ENERGY 2 / RHYTHM 2 / MOTION 1

## Palette
- **Light Surfaces:** Canvas `#F7F6F2`, Surface `#FFFFFF`, Elevated `#EFECE5`, Hairline `#E2DFD6`
- **Dark Surfaces:** Canvas `#111214`, Surface `#181A1F`, Elevated `#21242B`, Hairline `#2A2E37`
- **Ink:** Primary `#14161A` (light) / `#F3F2EE` (dark); Secondary `#474B54` (light) / `#B6B9C2` (dark); Muted `#636873` (light) / `#8F95A3` (dark)
- **Deliberate Accent (1):** Editorial cobalt (`#1D4ED8` light / `#60A5FA` dark; hover `#1E40AF` / `#93C5FD`) used only for primary actions, active nav markers, focus rings, and interactive links.
- **Semantic Status (reserved for risk & health only):** Low `#047857` / `#34D399`, Moderate `#B45309` / `#FBBF24`, High `#BE123C` / `#FB7185`.
- **Neutral Chart Tones:** Cobalt-to-stone steps for non-risk categories (content types) so they never collide with risk tiers.

## Typography
- **Display (`font-display`):** Newsreader — editorial serif for page titles (`<h1>`) and primary verdict headings.
- **UI Sans (`font-sans`):** Plus Jakarta Sans — crisp geometric-humanist sans for body copy, controls, and dense tables.
- **Mono (`font-mono`):** IBM Plex Mono — tabular figures for scores, latencies, coordinates, and analysis IDs.

## Theme
- Respects system color scheme by default (`system`), with a working Light / Dark / System toggle. Both modes maintain WCAG AA contrast (>= 4.5:1 normal text, >= 3:1 large text).

## Identity Motif
- Crisp 2px cobalt left indicator on the active navigation destination (preserved in expanded, collapsed icon-only, and mobile drawer states), paired with serif page headings and tabular monospace evidence telemetry.
