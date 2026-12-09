# FYDP proposal alignment

The two SentinelIQ FYDP proposal drafts available in the parent Drive folder describe an
event-centric analyst workspace derived from InsightWire. The titles, problem statement, and
implementation phases agree. The documents establish the design intent. Formal sign-off on
either draft and on architecture changes could not be verified.

| Proposal commitment | Evidence in the selected workspace | Finding |
| --- | --- | --- |
| Extend InsightWire's Node/Express, MongoDB, BERT/HDBSCAN and retrieval architecture | The selected working tree at `c379771` is FastAPI, SQLAlchemy, PostgreSQL and React. The sibling `sentilliQ` checkout at `5959b43` has Express, a MongoDB-capable store, an ingestion worker and a Python ML service. | Architecture differs from the written commitment. The selected workspace is the implementation target per the user's direction. A change in academic architecture should be recorded with the supervisor. |
| Detect emerging events and track changes and contradictions across time | `backend/app/services/event_clustering.py` clusters evidence within a verification call. | Partial. No source schedule, stable event identity, persistent event revisions, or cross-run change detection. |
| Ground assistant answers in exact evidence | `backend/app/api/v1/analyses.py::verify_fact` and `frontend/src/features/fact-proof` return a cited claim report. | Partial. No durable investigation history for standalone verification, and no general event-scoped assistant. |
| Link entities, events, documents and geography | The map consumes report geocoding and EXIF locations via analysis history. | Partial. No persisted event geography, entity relationships, or knowledge graph. |
| Add multilingual and multimodal collection incrementally | Image and video uploads, English OCR, metadata, and sampled forensics are connected through the orchestrator. No document or audio onboarding or representative Urdu evaluation found. | Partial. The older repository requirements describe an English forensic slice. They do not supersede the FYDP proposal. |
| Provide alerts, monitoring, analyst feedback and a unified dashboard | Dashboard, map, history and claim report views exist. No watch rules, alert delivery, analyst review records or tenant membership tables found. | Partial. |

Preserve the image, video, OCR, NLP and geolocation modules as evidence-producing tools.
Implement the proposal's source-to-event-to-analyst workflow through the selected repository's
existing service and persistence layers. Treat the sibling checkout as reference material for
implementation and migration decisions. Proposal scope, evidence of completion and required
verification belong in the academic submission as separate claims.
