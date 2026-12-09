# Data pipeline

Text and local media use FastAPI validation and `analysis_orchestrator.py`. Uploads run
signature checks, stage in a temporary workspace, and feed OCR and visual forensics.
Video shares sampled keyframes. Extracted text and EXIF GPS can generate geolocation
findings. Analysis, module and location outputs persist in the relational schema.
The ELA PNG is a separate derivative file.

URL analysis and verification use `url_fetcher.py`, `news_scraper.py`,
`verification_service.py`, `rag_retrieval.py` and `event_clustering.py`. Query-driven
Wikipedia, publisher RSS and article passages, news providers, fact-check sources and
ClaimBuster are conditional on availability and settings. Extractors produce titles,
snippets, source URLs, publication dates where supplied and stance estimates. Evidence
clusters live within a result. A normalized URL or distinct link establishes a document
identity for counting. Publisher, syndication and primary-source lineage require
additional evidence.

For continuous operation, introduce permitted-source registration with license, interval,
status, conditional request metadata and incremental cursor. Store canonical URL, source
identifier, publication and retrieval times, content hash, and a permitted excerpt or
content pointer. Store retries and freshness metrics with each run. Preserve document
versions, quarantine malformed items, and link citations to the exact version reviewed.
Publish only content authorized for the audience and record retention at source onboarding.
