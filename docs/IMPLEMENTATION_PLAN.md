# Implementation and verification plan

| Priority | Increment | Completion evidence |
| --- | --- | --- |
| P0 | Stabilize the working tree and protect published surfaces. Finish access control, artifact scoping, outbound policy, approved models, status semantics and dependency fixes. | CI passes, authenticated read/delete integration tests pass across two distinct workspaces, and approved artifact manifests and source rights are recorded. |
| P1 | Connect authorized source polling to normalized reports, an incremental event timeline and an evidence review screen. Keep the existing upload and claim paths available. | Restart a worker mid-job and show one durable report version, one event membership and traceable source timestamps. Replay duplicate and conflicting items without erasing revisions. |
| P1 | Establish labeled temporal event and claim retrieval datasets, then tune stance thresholds and abstention. Add source lineage and near-duplicate handling. | Publish per-label precision and recall, citation precision, cluster false merges and splits, and scoped latency. Audit rights and train/test source/time separation. |
| P2 | Expose customer watch rules, explainable match reasons, a review queue and a delivery outbox. Trace every alert to a revision and source. | Verify delivery deduplication, human review, alert relevance and comparison with normal analyst work. See [pilot design](BUSINESS_VALUE.md). |
| P3 | Add concurrency controls, structured stage metrics, service alerts, capacity tests and artifact retention. | Show errors and recovery after simulated dependency failure. Record worker capacity and cold/warm latency with workload, hardware and limits. |
| P4 | Deploy isolated staging, practice restore and rollback, and verify the end-to-end release. | Record staged migration, test account use, authorized live-source ingestion, rollback and restored row/artifact checks. Obtain explicit production authorization. |

Proposed pilot test profile is one customer, five concurrent analysts, ten feeds polled
every five minutes, up to 500 reports/day, and 20 investigations/day. Candidate gates are
95% of permitted reports visible within ten minutes of source publication, p95 API history
under 750 ms, p95 evidence report under 45 s, at least 95% correct citations, and zero
cross-tenant disclosures. These are hypotheses to validate with a customer and an annotated
replay. No availability or capacity guarantee follows from these targets.
