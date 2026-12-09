# Changelog

## 7 December 2026

- Added standalone verification to the analysis rate limit, using the ASGI client peer
  and retiring expired buckets.
- Kept qualifying contradictory evidence visible and cited. Evidence scores no longer
  modify fused forensic outputs. Labeled evidence scores as heuristic and counts as
  documents. Renamed the user-facing workflow and export to claim investigation.
- Suppressed outbound HTTP request query logging and duplicate Uvicorn access logging.
  Kept structured access metadata and sanitized provider failures.
- Serialized lazy imports of Transformers runtime classes. Sanitized inference errors and
  made HTTPX a runtime dependency. Updated the Render build command to include NLP extras.
- Updated React Router, Vite and Vitest to address dependency advisories. Aligned CI and
  Netlify on Node 24 and added an npm audit gate.
- Fixed the PostgreSQL video-duration migration and aligned the duration contract tests
  with the working tree's 300-second limit. Added a real PostgreSQL migration check to CI.
- Added a proposal alignment and release audit, product and competitor review, and
  deployment and recovery documentation.
