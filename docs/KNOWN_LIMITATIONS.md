# Known limitations

- Continuous monitoring, shared event timelines, durable jobs, persisted source lineage,
  tenant isolation, analyst feedback and alert delivery are commercial release gaps.
- Standalone claim verification can omit relevant sources or return inconclusive evidence.
  It is request-scoped and uses an uncalibrated score. Legacy cached reports may still
  display previously computed metrics. Preserve historical records and record any re-analysis.
- Image and video results provide conditional forensic indicators from sampled frames,
  OCR and metadata. The runtime has no evidence reuse search, audio transcription,
  document ingestion or active cross-modal similarity check.
- English is the validated input scope for the current documented forensic flow. There
  is no representative Urdu or Roman Urdu evaluation for this workspace.
- Readiness does not prove successful model execution. The cold live verification smoke
  hit its deadline. Production throughput, disaster recovery and tenant isolation remain open.
- Development and build verification excludes third-party content reuse rights and
  commercial rights for research-only models. See [release readiness](PRODUCTION_READINESS.md).
