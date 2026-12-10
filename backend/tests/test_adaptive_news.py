"""Test that weak retrieval gets one focused retry and keeps source provenance."""

from types import SimpleNamespace

from app.services.rag_retrieval import (
    RawCandidatePassage,
    build_search_queries,
    rerank_evidence_passages,
    respect_news_headline_rating,
    tokenize_terms,
)
from app.services.verification_service import EvidenceVerificationService

from shared.contracts.verification import NewsCoverageArticle, NewsVerificationSourceResult


class _ReplaySearch(EvidenceVerificationService):
    def __init__(
        self, *, adaptive: bool, followup_article: NewsCoverageArticle | None = None
    ) -> None:
        super().__init__(
            timeout_seconds=30,
            enable_claimbuster=False,
            enable_google_fact_check=False,
            enable_newsapi=False,
            enable_open_news_rag=True,
            enable_adaptive_news=adaptive,
        )
        self.queries: list[str] = []
        self.followup_article = followup_article

    def _run_news(
        self, news_query: str, *, claim_text: str, exclude_url: str | None = None
    ) -> NewsVerificationSourceResult:
        self.queries.append(news_query)
        bridge = NewsCoverageArticle(
            title="Zurich engineers reopened the downtown bridge after completing inspections",
            description=(
                "Zurich engineers reopened the downtown bridge after completing inspections."
            ),
            source_name="City News",
            url="https://news.example/bridge",
        )
        if len(self.queries) == 1:
            return NewsVerificationSourceResult(
                status="available", provider="google_news_rss", query=news_query, articles=[bridge]
            )
        if self.followup_article is not None:
            return NewsVerificationSourceResult(
                status="available",
                provider="gdelt",
                query=news_query,
                articles=[self.followup_article],
            )
        clinic = NewsCoverageArticle(
            title="Geneva health officials opened a pediatric clinic in Plainpalais",
            description="Geneva health officials opened a pediatric clinic in Plainpalais.",
            source_name="Local News",
            url="https://news.example/clinic",
        )
        duplicate = bridge.model_copy(update={"url": f"{bridge.url}?utm_source=search"})
        return NewsVerificationSourceResult(
            status="available", provider="gdelt", query=news_query, articles=[duplicate, clinic]
        )


def test_adaptive_retrieval_targets_the_uncovered_claim_once() -> None:
    bridge = "Zurich engineers reopened the downtown bridge after completing inspections."
    clinic = "Geneva health officials opened a pediatric clinic in Plainpalais."
    baseline = _ReplaySearch(adaptive=False)
    tuned = _ReplaySearch(adaptive=True)
    arguments = {"text": f"{bridge} {clinic}", "title": bridge, "include_title_as_claim": False}
    before = baseline.verify(**arguments)
    after = tuned.verify(**arguments)

    assert len(baseline.queries) == 1
    assert len(tuned.queries) == 2
    assert "geneva" in tuned.queries[1].lower()
    assert {a.url for a in after.news_coverage.articles} == {
        "https://news.example/bridge",
        "https://news.example/clinic",
    }
    assert any(
        claim.status == "unverified" and "Geneva" in claim.claim_text for claim in before.claims
    )
    assert any(
        claim.status == "unverified" and "Geneva" in claim.claim_text and claim.evidence_ids
        for claim in after.claims
    )
    assert any(
        p.provider == "GDELT News" and p.url == "https://news.example/clinic"
        for p in after.evidence_passages
    )


def test_adaptive_retrieval_can_turn_one_citation_into_a_supported_verdict() -> None:
    confirmation = NewsCoverageArticle(
        title="Engineers reopened Zurich downtown bridge after inspections",
        description=(
            "Zurich engineers reopened the downtown bridge to cyclists and pedestrians. "
            "The public works department published its inspection results on Wednesday."
        ),
        source_name="Regional Review",
        url="https://regional.example/bridge",
    )
    claim = "Zurich engineers reopened the downtown bridge after completing inspections."
    baseline = _ReplaySearch(adaptive=False, followup_article=confirmation)
    service = _ReplaySearch(adaptive=True, followup_article=confirmation)
    before = baseline.verify(text=claim, include_title_as_claim=False)
    after = service.verify(text=claim, include_title_as_claim=False)

    assert len(baseline.queries) == 1
    assert before.overall_verdict == "unverified"
    assert len(service.queries) == 2
    assert after.overall_verdict == "supported"
    assert {p.url for p in after.evidence_passages} == {
        "https://news.example/bridge",
        confirmation.url,
    }


def test_typed_and_published_market_figures_match_across_formats() -> None:
    claim = "The Saudi stock index closed lower at 10,190."
    query, _ = build_search_queries(claim)
    assert "10,190" in query.split()
    assert tokenize_terms(claim) == tokenize_terms(claim.replace("10,190", "10190"))


def test_explicit_false_headline_is_not_counted_as_support() -> None:
    class AgreementModel:
        def is_available(self):
            return True

        def predict_stance_batch(self, pairs):
            return [SimpleNamespace(stance="corroborating") for _ in pairs]

    claim = "The city council sent fake travel cards to school students."
    for title, expected in (
        (
            "Report claiming city council sent fake travel cards to school students FAKE",
            "contradicting",
        ),
        ("City council sent fake travel cards to school students", "corroborating"),
    ):
        passage = RawCandidatePassage(
            source_type="news",
            provider="Search",
            title=title,
            snippet=title,
            url="https://news.example/cards",
            publisher="Example News",
            published_at=None,
        )
        [rated] = rerank_evidence_passages(
            [(claim, 0.9)], [passage], nli_classifier=AgreementModel()
        )
        assert rated.stance == expected


def test_headline_rating_matches_large_quantity_written_in_shorthand() -> None:
    claim = "The city sent 20,000 travel cards to students to relieve commuter delays."
    title = "Report claiming city sent 20k cards FAKE"
    assert respect_news_headline_rating(claim, title, title, "corroborating") == "contradicting"
    other = title.replace("20k", "60k")
    assert respect_news_headline_rating(claim, other, other, "corroborating") == "corroborating"
