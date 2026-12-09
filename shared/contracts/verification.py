"""Contracts for external fact-check/news verification evidence and URL extraction."""

from typing import Literal

from pydantic import Field

from shared.contracts.base import (
    SCHEMA_VERSION,
    ContractBaseModel,
    NonNegativeInt,
    Score01,
    SemVerStr,
)

VerificationSourceStatus = Literal["available", "unavailable", "disabled", "error"]
NewsStanceHint = Literal["corroborating", "contradicting", "related"]
EvidenceVerdict = Literal[
    "supported",
    "partially_supported",
    "contested",
    "refuted",
    "unverified",
]
EvidenceSourceType = Literal["fact_check", "wikipedia", "news"]
ClaimVerificationStatus = Literal["supported", "contested", "refuted", "unverified"]
EventClusterStance = Literal["corroborating", "contradicting", "contested", "related"]


class FactCheckMatch(ContractBaseModel):
    """Single claim-review entry returned by the Google Fact Check Tools API."""

    claim_text: str = Field(min_length=1, max_length=1000)
    claimant: str | None = Field(default=None, max_length=255)
    textual_rating: str | None = Field(default=None, max_length=255)
    publisher_name: str | None = Field(default=None, max_length=255)
    publisher_site: str | None = Field(default=None, max_length=255)
    review_url: str | None = Field(default=None, max_length=2048)
    title: str | None = Field(default=None, max_length=500)
    review_date: str | None = Field(default=None, max_length=64)


class FactCheckSourceResult(ContractBaseModel):
    """Status and matched claim reviews from Google Fact Check API."""

    status: VerificationSourceStatus
    status_reason: str | None = Field(default=None, max_length=500)
    queries_searched: list[str] = Field(default_factory=list, max_length=5)
    matches: list[FactCheckMatch] = Field(default_factory=list, max_length=10)


class ClaimBusterClaimScore(ContractBaseModel):
    """Sentence-level check-worthiness score produced by ClaimBuster."""

    sentence: str = Field(min_length=1, max_length=1000)
    score: Score01


class ClaimBusterSourceResult(ContractBaseModel):
    """Status and top check-worthy claims from ClaimBuster."""

    status: VerificationSourceStatus
    status_reason: str | None = Field(default=None, max_length=500)
    max_score: Score01 | None = None
    mean_score: Score01 | None = None
    top_claims: list[ClaimBusterClaimScore] = Field(default_factory=list, max_length=5)


class NewsCoverageArticle(ContractBaseModel):
    """Article metadata returned by news corroboration/contradiction search."""

    title: str = Field(min_length=1, max_length=500)
    source_name: str | None = Field(default=None, max_length=255)
    author: str | None = Field(default=None, max_length=255)
    url: str = Field(min_length=1, max_length=2048)
    published_at: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=1000)
    stance_hint: NewsStanceHint = "related"
    relevance_score: Score01 | None = None


class NewsVerificationSourceResult(ContractBaseModel):
    """Status and retrieved news articles from NewsAPI or open news RSS/GDELT."""

    status: VerificationSourceStatus
    status_reason: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=64)
    query: str | None = Field(default=None, max_length=300)
    total_results: NonNegativeInt = 0
    articles: list[NewsCoverageArticle] = Field(default_factory=list, max_length=10)


class KnowledgeArticle(ContractBaseModel):
    """Encyclopedic reference summary retrieved without API keys (e.g., Wikipedia)."""

    title: str = Field(min_length=1, max_length=500)
    extract: str = Field(min_length=1, max_length=4000)
    url: str = Field(min_length=1, max_length=2048)
    source_name: str = Field(default="Wikipedia", min_length=1, max_length=128)
    relevance_score: Score01 | None = None


class KnowledgeSourceResult(ContractBaseModel):
    """Status and reference summaries from open encyclopedic knowledge retrieval."""

    status: VerificationSourceStatus
    status_reason: str | None = Field(default=None, max_length=500)
    queries_searched: list[str] = Field(default_factory=list, max_length=5)
    articles: list[KnowledgeArticle] = Field(default_factory=list, max_length=6)


class EvidencePassage(ContractBaseModel):
    """Ranked evidence passage with claim link, stance, and optional event group."""

    id: str = Field(min_length=1, max_length=16)
    source_type: EvidenceSourceType
    provider: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=500)
    snippet: str = Field(min_length=1, max_length=1000)
    url: str | None = Field(default=None, max_length=2048)
    publisher: str | None = Field(default=None, max_length=255)
    published_at: str | None = Field(default=None, max_length=64)
    relevance_score: Score01
    semantic_score: Score01 | None = None
    stance: NewsStanceHint = "related"
    matched_claim_index: NonNegativeInt | None = None
    event_cluster: int | None = Field(default=None, ge=1)
    rating: str | None = Field(default=None, max_length=255)


class EventClusterSummary(ContractBaseModel):
    """HDBSCAN event/narrative cluster aggregating related evidence passages."""

    cluster_id: int = Field(ge=1)
    label: str = Field(min_length=1, max_length=300)
    event_date: str | None = Field(default=None, max_length=64)
    stance: EventClusterStance = "related"
    passage_ids: list[str] = Field(default_factory=list, max_length=12)
    source_count: NonNegativeInt = 0
    publishers: list[str] = Field(default_factory=list, max_length=6)
    coherence_score: Score01 | None = None
    summary: str | None = Field(default=None, max_length=500)


class ClaimVerificationItem(ContractBaseModel):
    """Extracted check-worthy claim evaluated against ranked retrieved passages."""

    claim_text: str = Field(min_length=1, max_length=1000)
    check_worthiness: Score01
    status: ClaimVerificationStatus = "unverified"
    supporting_count: NonNegativeInt = 0
    contradicting_count: NonNegativeInt = 0
    related_count: NonNegativeInt = 0
    evidence_ids: list[str] = Field(default_factory=list, max_length=12)
    rationale: str = Field(min_length=1, max_length=600)


class EvidenceVerificationResult(ContractBaseModel):
    """Combined external evidence and grounded RAG envelope."""

    schema_version: SemVerStr = SCHEMA_VERSION
    status: Literal["completed", "partial", "unavailable"]
    status_reason: str | None = Field(default=None, max_length=500)
    processing_ms: NonNegativeInt | None = None
    cache_hit: bool = False
    overall_verdict: EvidenceVerdict = "unverified"
    evidence_confidence: Score01 | None = Field(
        default=None,
        description="Legacy heuristic score retained for previously stored reports.",
    )
    grounded_summary: str | None = Field(default=None, max_length=1500)
    fact_check: FactCheckSourceResult
    claimbuster: ClaimBusterSourceResult
    news_coverage: NewsVerificationSourceResult
    knowledge_base: KnowledgeSourceResult | None = None
    claims: list[ClaimVerificationItem] = Field(default_factory=list, max_length=5)
    evidence_passages: list[EvidencePassage] = Field(default_factory=list, max_length=12)
    event_clusters: list[EventClusterSummary] = Field(default_factory=list, max_length=8)


class UrlExtractionSummary(ContractBaseModel):
    """Safe metadata describing fetched HTML article text and extracted page images."""

    submitted_url: str = Field(min_length=1, max_length=2048)
    final_url: str = Field(min_length=1, max_length=2048)
    page_title: str | None = Field(default=None, max_length=500)
    content_type: str = Field(min_length=1, max_length=200)
    content_length_bytes: NonNegativeInt
    extracted_text_chars: NonNegativeInt
    images_found: NonNegativeInt = 0
    images_analyzed: NonNegativeInt = 0
    primary_image_url: str | None = Field(default=None, max_length=2048)
