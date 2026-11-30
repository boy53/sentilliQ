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
    """Article metadata returned by NewsAPI corroboration/contradiction search."""

    title: str = Field(min_length=1, max_length=500)
    source_name: str | None = Field(default=None, max_length=255)
    author: str | None = Field(default=None, max_length=255)
    url: str = Field(min_length=1, max_length=2048)
    published_at: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=1000)
    stance_hint: NewsStanceHint = "related"


class NewsVerificationSourceResult(ContractBaseModel):
    """Status and retrieved news articles from NewsAPI."""

    status: VerificationSourceStatus
    status_reason: str | None = Field(default=None, max_length=500)
    query: str | None = Field(default=None, max_length=300)
    total_results: NonNegativeInt = 0
    articles: list[NewsCoverageArticle] = Field(default_factory=list, max_length=10)


class EvidenceVerificationResult(ContractBaseModel):
    """Combined external evidence envelope attached without penalizing missing keys."""

    schema_version: SemVerStr = SCHEMA_VERSION
    status: Literal["completed", "partial", "unavailable"]
    status_reason: str | None = Field(default=None, max_length=500)
    processing_ms: NonNegativeInt | None = None
    fact_check: FactCheckSourceResult
    claimbuster: ClaimBusterSourceResult
    news_coverage: NewsVerificationSourceResult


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
