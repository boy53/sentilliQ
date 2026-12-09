# SentinelIQ repository audit

Assessed 7 December 2026. Implementation target confirmed as `G:/My Drive/final fyp`, Git
baseline `c379771` plus substantial existing working-tree changes. The sibling `sentilliQ`
checkout informed the [proposal alignment](PROJECT_ALIGNMENT.md). The table gives release
findings for the selected repository.

| Severity | Component and code evidence | Finding and required follow-through |
| --- | --- | --- |
| Critical | `backend/app/api/v1/analyses.py::list_analyses/get_analysis/delete_analysis`, `backend/app/api/v1/media.py::get_ela_heatmap`, `backend/app/db/models.py::Analysis` | Caller identity and ownership are absent. Existing records and derived media are shared across callers. Add workspace access, tenant scoping, deletion authorization and isolation tests before exposure. |
| Critical | `model_artifacts/registry.yaml`, role `nlp_credibility` | The active TinyBERT v2.2 entry declares a research-only combined corpus. Commercial rights and trained artifact distribution need clearance or an approved replacement. |
| High | `backend/app/services/url_fetcher.py::validate_and_normalize_url/_stream_get_with_redirects` | URL and redirect checks exist, while validation-time resolution and the HTTP connection use separate resolution paths. Enforce public-address policy at connection time and on network egress before exposing outbound URL ingestion. |
| High | `backend/app/api/v1/analyses.py::verify_fact`, `backend/app/middleware/rate_limit.py` | The existing limiter missed standalone verification and accepted raw proxy input. Patched both paths to share the ASGI peer limit and expire idle entries. It remains per process. Threaded work can outlive a timed-out request. |
| High | `backend/app/workers/__init__.py`, `backend/app/services/news_scraper.py::discover/enrich`, `backend/app/db/models.py` | Publisher and search retrieval occur on demand. There is no continuous ingestion job, cursor, durable retry state, report corpus or source-health history. |
| High | `backend/app/services/event_clustering.py::cluster_events`, `rag_retrieval.py::rerank_evidence_passages/build_event_clusters` | Clusters are request-local outputs. Reusing them as production event IDs would lose identity, revisions and history. Representative precision, recall and split/merge error are unknown. |
| High | `backend/app/services/rag_retrieval.py::evaluate_claims_and_synthesize`, `analysis_orchestrator.py::_merge_verification_findings` | The previous path discarded some qualifying contradictory passages and blended an uncalibrated score into forensic confidence. Patched the two issues. Document counts and labels still require provenance validation and analyst review. |
| High | `backend/app/services/health_service.py::get_readiness`, `render.yaml` | Readiness checks DB connectivity and registry metadata only. Hosting uses a liveness probe and starts with model delivery and schema upgrade in the web process. Verify schema, required artifacts and recovery during staging. |
| High | `backend/app/services/analysis_orchestrator.py::_execute_with_timeout`, `backend/app/workers` | Request threads perform inference and media processing. Submission hashing can reuse completed reports. The system lacks durable execution, workload recovery after restart, and tenant-level job quotas. |
| Medium | `ai/nlp`, `ai/ocr`, `ai/vision`, `ai/geolocation`, `ai/fusion` | These modules have connected analysis paths with failure states. Active-checkpoint, language, and forensic accuracy need representative evaluation. The orchestrator passes `cross_modal=None`; media reuse search, audio transcription and OCR-to-image semantic matching are absent. |
| Medium | `backend/app/db/migrations`, `backend/app/repositories` | Schema tracks analyses, model outputs, resolved locations and file metadata. PostgreSQL and SQLite migration execution have separate evidence. Production backup/restore, job state and multi-tenant consistency remain unverified. |
| Medium | `frontend/src/app/router.tsx`, `frontend/src/features/dashboard`, `features/map`, `features/history` | UI routes are wired to APIs. Dashboard and map read analysis history. Neither is a live event feed. Compare contract wiring and runtime results in the [test report](TEST_REPORT.md). |
| Medium | `.github/workflows/ci.yml`, `render.yaml`, `frontend/netlify.toml` | Existing CI, a frontend lockfile and deploy definitions are present. Python pins, supply-chain scans, provisioned staging, persistent media, restore and rollout evidence are incomplete. |
| Medium | `shared/constants.py`, migration `20261207_0003`, `docs/REQUIREMENTS.md` | The working tree permits up to 300 seconds, while the earlier repository spec listed 60 seconds. Resolved: all specification documents now state the `300s` cap matching `MAX_VIDEO_DURATION_SECONDS` and migration `20261207_0003`. Validate load before setting a customer workload promise. |

The code supports a local request-driven investigation product with multimodal indicators.
Production continuity, licensed operation, isolated customer use, and a Google-based
workflow advantage remain unverified. See [architecture](ARCHITECTURE.md),
[product direction](PRODUCT_DIRECTION.md), [performance](PERFORMANCE_REPORT.md) and
[release assessment](PRODUCTION_READINESS.md).

## Engineering decision

| Release question | Answer from this pass |
| --- | --- |
| Is the product solving a worthwhile problem? | Reducing repeated incident triage and documenting evidence is a credible problem. The pilot must confirm frequency, cost and willingness to pay with a named team. |
| Is SentinelIQ functional? | The local submission-to-report workflow and warm live evidence retrieval ran. Cold verification, language coverage, and representative relevance remain open. |
| Does it beat the existing workflow? | A commercial advantage has no measured baseline. Evaluate the paired replay described in [Business value](BUSINESS_VALUE.md). |
| Does event correlation serve the workflow? | Yes. Longitudinal event identity can carry evidence and decisions across reports and shifts. Existing request-local grouping only covers one step of that workflow. |
| Can real customer teams use it securely and continuously? | A local single-workspace operator can run it. Tenant authorization, approved model and source rights, durable processing, retention and sustained operations are release conditions. |
| Is the system maintainable and ready to release? | The typed monolith, migration fixes, regression checks and current audit support incremental work. Commercial release remains blocked. See [Production readiness](PRODUCTION_READINESS.md). |
