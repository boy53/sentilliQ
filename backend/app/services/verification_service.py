"""External fact-check and news verification integrations with graceful degradation."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from app.core.logging import get_logger
from shared.contracts.nlp import NamedEntity
from shared.contracts.verification import (
    ClaimBusterClaimScore,
    ClaimBusterSourceResult,
    EvidenceVerificationResult,
    FactCheckMatch,
    FactCheckSourceResult,
    NewsCoverageArticle,
    NewsStanceHint,
    NewsVerificationSourceResult,
)

logger = get_logger(__name__)

_GOOGLE_FACT_CHECK_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
_CLAIMBUSTER_ENDPOINT = "https://idir.uta.edu/claimbuster/api/v2/score/text/"
_NEWSAPI_ENDPOINT = "https://newsapi.org/v2/everything"

_STOP_WORDS = frozenset(
    {
        "about",
        "after",
        "against",
        "amid",
        "among",
        "another",
        "around",
        "because",
        "before",
        "being",
        "between",
        "could",
        "during",
        "early",
        "first",
        "former",
        "from",
        "have",
        "into",
        "just",
        "latest",
        "more",
        "most",
        "news",
        "officials",
        "over",
        "people",
        "report",
        "reported",
        "reports",
        "said",
        "says",
        "since",
        "some",
        "still",
        "such",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "today",
        "under",
        "until",
        "very",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "would",
    }
)
_CONTRADICTION_HINTS = (
    "false",
    "fake",
    "hoax",
    "debunk",
    "debunked",
    "misleading",
    "unfounded",
    "fabricated",
    "not true",
    "no evidence",
    "fact check",
    "fact-check",
    "rumor",
    "disputed",
    "baseless",
)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, round(float(value), 4)))


def _extract_candidate_claims(text: str, *, title: str | None = None) -> list[str]:
    sentences = [
        re.sub(r"\s+", " ", part).strip()
        for part in re.split(r"(?<=[.!?])\s+", text.strip())
        if part and part.strip()
    ]
    candidates: list[str] = []
    if title and title.strip():
        candidates.append(re.sub(r"\s+", " ", title.strip())[:180])
    for sent in sentences:
        if len(sent) < 25:
            continue
        trimmed = sent[:180].strip()
        if trimmed not in candidates:
            candidates.append(trimmed)
        if len(candidates) >= 3:
            break
    if not candidates and text.strip():
        candidates.append(re.sub(r"\s+", " ", text.strip())[:180])
    return candidates


def _build_news_query(
    text: str,
    *,
    title: str | None = None,
    entities: Sequence[NamedEntity] | None = None,
) -> str:
    if title and title.strip():
        clean_title = re.sub(r"[^\w\s-]", " ", title.strip())
        words = [w for w in clean_title.split() if len(w) >= 3 and w.lower() not in _STOP_WORDS]
        if len(words) >= 2:
            return " ".join(words[:7])[:120]

    entity_terms: list[str] = []
    if entities:
        for ent in entities:
            term = re.sub(r"[^\w\s-]", " ", ent.text).strip()
            if term and term not in entity_terms:
                entity_terms.append(term)
            if len(entity_terms) >= 3:
                break

    body_words = [
        w
        for w in re.sub(r"[^\w\s-]", " ", text[:600]).split()
        if len(w) >= 4 and w.lower() not in _STOP_WORDS
    ]
    combined: list[str] = []
    for token in [*entity_terms, *body_words]:
        if token.lower() not in {x.lower() for x in combined}:
            combined.append(token)
        if len(combined) >= 6:
            break
    return (" ".join(combined) or re.sub(r"\s+", " ", text).strip())[:120]


def _classify_news_stance(
    query_terms: set[str], title: str, description: str | None
) -> NewsStanceHint:
    haystack = f"{title} {description or ''}".lower()
    if any(hint in haystack for hint in _CONTRADICTION_HINTS):
        return "contradicting"
    article_terms = {tok for tok in re.findall(r"[a-z0-9]{4,}", haystack) if tok not in _STOP_WORDS}
    overlap = len(query_terms & article_terms)
    if overlap >= 2:
        return "corroborating"
    return "related"


class EvidenceVerificationService:
    """Queries Google Fact Check, ClaimBuster, and NewsAPI without blocking verdicts."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        enable_google_fact_check: bool = True,
        google_fact_check_api_key: str | None = None,
        enable_claimbuster: bool = True,
        claimbuster_api_key: str | None = None,
        enable_newsapi: bool = True,
        newsapi_api_key: str | None = None,
        client_factory: Callable[[], httpx.Client] | None = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._enable_fact_check = enable_google_fact_check
        self._fact_check_key = (google_fact_check_api_key or "").strip() or None
        self._enable_claimbuster = enable_claimbuster
        self._claimbuster_key = (claimbuster_api_key or "").strip() or None
        self._enable_newsapi = enable_newsapi
        self._newsapi_key = (newsapi_api_key or "").strip() or None
        self._client_factory = client_factory

    def _build_client(self) -> httpx.Client:
        if self._client_factory is not None:
            return self._client_factory()
        return httpx.Client(timeout=httpx.Timeout(self._timeout), trust_env=True)

    def _run_claimbuster(self, text: str) -> ClaimBusterSourceResult:
        if not self._enable_claimbuster:
            return ClaimBusterSourceResult(
                status="disabled",
                status_reason="ClaimBuster source is disabled in configuration.",
            )
        if not self._claimbuster_key:
            return ClaimBusterSourceResult(
                status="unavailable",
                status_reason="CLAIMBUSTER_API_KEY is not configured.",
            )

        excerpt = re.sub(r"\s+", " ", text.strip())[:1500]
        if not excerpt:
            return ClaimBusterSourceResult(
                status="unavailable",
                status_reason="No text available to score with ClaimBuster.",
            )

        try:
            with self._build_client() as client:
                resp = client.post(
                    _CLAIMBUSTER_ENDPOINT,
                    headers={"x-api-key": self._claimbuster_key},
                    json={"input_text": excerpt},
                )
            if resp.status_code >= 400:
                return ClaimBusterSourceResult(
                    status="error",
                    status_reason=f"ClaimBuster returned HTTP {resp.status_code}.",
                )
            data = resp.json()
            raw_results = data.get("results", []) if isinstance(data, dict) else []
            scored: list[ClaimBusterClaimScore] = []
            for item in raw_results:
                if not isinstance(item, dict):
                    continue
                sentence = str(item.get("text") or "").strip()
                raw_score = item.get("score")
                if not sentence or raw_score is None:
                    continue
                try:
                    score_val = _clamp01(float(raw_score))
                except (TypeError, ValueError):
                    continue
                scored.append(ClaimBusterClaimScore(sentence=sentence[:1000], score=score_val))

            scored.sort(key=lambda item: item.score, reverse=True)
            if not scored:
                return ClaimBusterSourceResult(
                    status="available",
                    status_reason="ClaimBuster returned no scored sentences.",
                    max_score=None,
                    mean_score=None,
                    top_claims=[],
                )
            max_score = scored[0].score
            mean_score = _clamp01(sum(item.score for item in scored) / float(len(scored)))
            return ClaimBusterSourceResult(
                status="available",
                status_reason=(
                    f"Scored {len(scored)} sentence(s); peak check-worthiness {max_score:.2f}."
                ),
                max_score=max_score,
                mean_score=mean_score,
                top_claims=scored[:5],
            )
        except httpx.HTTPError as exc:
            logger.warning(
                "ClaimBuster verification request failed.",
                extra={"error_type": type(exc).__name__},
            )
            return ClaimBusterSourceResult(
                status="error",
                status_reason=f"ClaimBuster request failed ({type(exc).__name__}).",
            )
        except Exception as exc:
            logger.warning(
                "ClaimBuster response parsing failed.",
                extra={"error_type": type(exc).__name__},
            )
            return ClaimBusterSourceResult(
                status="error",
                status_reason=f"ClaimBuster error ({type(exc).__name__}).",
            )

    def _run_fact_check(self, queries: list[str]) -> FactCheckSourceResult:
        if not self._enable_fact_check:
            return FactCheckSourceResult(
                status="disabled",
                status_reason="Google Fact Check source is disabled in configuration.",
            )
        if not self._fact_check_key:
            return FactCheckSourceResult(
                status="unavailable",
                status_reason="GOOGLE_FACT_CHECK_API_KEY is not configured.",
            )
        if not queries:
            return FactCheckSourceResult(
                status="available",
                status_reason="No claim text available to search.",
            )

        searched: list[str] = []
        matches: list[FactCheckMatch] = []
        seen_keys: set[tuple[str, str | None]] = set()
        last_http_error: str | None = None

        try:
            with self._build_client() as client:
                for q in queries[:2]:
                    clean_q = q.strip()[:200]
                    if not clean_q or clean_q in searched:
                        continue
                    searched.append(clean_q)
                    resp = client.get(
                        _GOOGLE_FACT_CHECK_ENDPOINT,
                        params={
                            "query": clean_q,
                            "languageCode": "en",
                            "pageSize": 5,
                            "key": self._fact_check_key,
                        },
                    )
                    if resp.status_code >= 400:
                        last_http_error = f"Google Fact Check returned HTTP {resp.status_code}."
                        continue
                    payload = resp.json()
                    claims = payload.get("claims", []) if isinstance(payload, dict) else []
                    for claim in claims:
                        if not isinstance(claim, dict):
                            continue
                        claim_text = str(claim.get("text") or "").strip()
                        if not claim_text:
                            continue
                        claimant = str(claim.get("claimant") or "").strip() or None
                        reviews = claim.get("claimReview") or []
                        if not reviews:
                            reviews = [{}]
                        for review in reviews[:2]:
                            if not isinstance(review, dict):
                                continue
                            pub = review.get("publisher") or {}
                            review_url = str(review.get("url") or "").strip() or None
                            key = (claim_text, review_url)
                            if key in seen_keys:
                                continue
                            seen_keys.add(key)
                            matches.append(
                                FactCheckMatch(
                                    claim_text=claim_text[:1000],
                                    claimant=claimant[:255] if claimant else None,
                                    textual_rating=(
                                        str(review.get("textualRating") or "").strip()[:255] or None
                                    ),
                                    publisher_name=(
                                        str(pub.get("name") or "").strip()[:255]
                                        if isinstance(pub, dict)
                                        else None
                                    )
                                    or None,
                                    publisher_site=(
                                        str(pub.get("site") or "").strip()[:255]
                                        if isinstance(pub, dict)
                                        else None
                                    )
                                    or None,
                                    review_url=review_url[:2048] if review_url else None,
                                    title=str(review.get("title") or "").strip()[:500] or None,
                                    review_date=(
                                        str(review.get("reviewDate") or "").strip()[:64] or None
                                    ),
                                )
                            )
                            if len(matches) >= 10:
                                break
                        if len(matches) >= 10:
                            break
        except httpx.HTTPError as exc:
            # Never log raw httpx exception string because query params contain the API key.
            logger.warning(
                "Google Fact Check request failed.",
                extra={"error_type": type(exc).__name__},
            )
            return FactCheckSourceResult(
                status="error",
                status_reason=f"Google Fact Check request failed ({type(exc).__name__}).",
                queries_searched=searched,
            )
        except Exception as exc:
            logger.warning(
                "Google Fact Check parsing failed.",
                extra={"error_type": type(exc).__name__},
            )
            return FactCheckSourceResult(
                status="error",
                status_reason=f"Google Fact Check error ({type(exc).__name__}).",
                queries_searched=searched,
            )

        if not matches and last_http_error:
            return FactCheckSourceResult(
                status="error",
                status_reason=last_http_error,
                queries_searched=searched,
            )

        reason = (
            f"Matched {len(matches)} fact-check review(s)."
            if matches
            else "No matching fact-checks found for extracted claims."
        )
        return FactCheckSourceResult(
            status="available",
            status_reason=reason,
            queries_searched=searched,
            matches=matches,
        )

    def _run_newsapi(
        self,
        query: str,
        *,
        exclude_url: str | None = None,
    ) -> NewsVerificationSourceResult:
        if not self._enable_newsapi:
            return NewsVerificationSourceResult(
                status="disabled",
                status_reason="NewsAPI source is disabled in configuration.",
            )
        if not self._newsapi_key:
            return NewsVerificationSourceResult(
                status="unavailable",
                status_reason="NEWSAPI_API_KEY is not configured.",
            )
        clean_query = query.strip()[:200]
        if not clean_query:
            return NewsVerificationSourceResult(
                status="available",
                status_reason="No topic keywords available for NewsAPI search.",
            )

        try:
            with self._build_client() as client:
                resp = client.get(
                    _NEWSAPI_ENDPOINT,
                    headers={"X-Api-Key": self._newsapi_key},
                    params={
                        "q": clean_query,
                        "language": "en",
                        "sortBy": "relevancy",
                        "pageSize": 6,
                    },
                )
            if resp.status_code >= 400:
                return NewsVerificationSourceResult(
                    status="error",
                    status_reason=f"NewsAPI returned HTTP {resp.status_code}.",
                    query=clean_query,
                )
            data: dict[str, Any] = resp.json() if resp.content else {}
            query_terms = {
                tok
                for tok in re.findall(r"[a-z0-9]{4,}", clean_query.lower())
                if tok not in _STOP_WORDS
            }
            articles: list[NewsCoverageArticle] = []
            for raw in data.get("articles", []) or []:
                if not isinstance(raw, dict):
                    continue
                art_url = str(raw.get("url") or "").strip()
                art_title = str(raw.get("title") or "").strip()
                if not art_url or not art_title or art_title == "[Removed]":
                    continue
                if exclude_url and art_url.rstrip("/") == exclude_url.rstrip("/"):
                    continue
                src = raw.get("source")
                source_name = (
                    str(src.get("name") or "").strip()[:255] if isinstance(src, dict) else None
                ) or None
                desc = str(raw.get("description") or "").strip()[:1000] or None
                stance = _classify_news_stance(query_terms, art_title, desc)
                articles.append(
                    NewsCoverageArticle(
                        title=art_title[:500],
                        source_name=source_name,
                        author=str(raw.get("author") or "").strip()[:255] or None,
                        url=art_url[:2048],
                        published_at=str(raw.get("publishedAt") or "").strip()[:64] or None,
                        description=desc,
                        stance_hint=stance,
                    )
                )
                if len(articles) >= 6:
                    break

            total_results = max(len(articles), int(data.get("totalResults") or 0))
            reason = (
                f"Retrieved {len(articles)} related news article(s)."
                if articles
                else "No related English news coverage matched the query."
            )
            return NewsVerificationSourceResult(
                status="available",
                status_reason=reason,
                query=clean_query,
                total_results=total_results,
                articles=articles,
            )
        except httpx.HTTPError as exc:
            logger.warning(
                "NewsAPI verification request failed.",
                extra={"error_type": type(exc).__name__},
            )
            return NewsVerificationSourceResult(
                status="error",
                status_reason=f"NewsAPI request failed ({type(exc).__name__}).",
                query=clean_query,
            )
        except Exception as exc:
            logger.warning(
                "NewsAPI response parsing failed.",
                extra={"error_type": type(exc).__name__},
            )
            return NewsVerificationSourceResult(
                status="error",
                status_reason=f"NewsAPI error ({type(exc).__name__}).",
                query=clean_query,
            )

    def verify(
        self,
        *,
        text: str | None,
        title: str | None = None,
        entities: Sequence[NamedEntity] | None = None,
        source_url: str | None = None,
    ) -> EvidenceVerificationResult:
        """Query enabled verification providers concurrently and aggregate results safely."""
        started = time.perf_counter()
        cleaned_text = (text or "").strip()
        if not cleaned_text:
            unavailable_reason = "No extracted or user text supplied for external verification."
            return EvidenceVerificationResult(
                status="unavailable",
                status_reason=unavailable_reason,
                processing_ms=0,
                fact_check=FactCheckSourceResult(
                    status="unavailable" if self._enable_fact_check else "disabled",
                    status_reason=unavailable_reason,
                ),
                claimbuster=ClaimBusterSourceResult(
                    status="unavailable" if self._enable_claimbuster else "disabled",
                    status_reason=unavailable_reason,
                ),
                news_coverage=NewsVerificationSourceResult(
                    status="unavailable" if self._enable_newsapi else "disabled",
                    status_reason=unavailable_reason,
                ),
            )

        claim_queries = _extract_candidate_claims(cleaned_text, title=title)
        claimbuster_res = self._run_claimbuster(cleaned_text)
        if claimbuster_res.top_claims:
            top_sentence = claimbuster_res.top_claims[0].sentence[:180].strip()
            if top_sentence:
                claim_queries = [
                    top_sentence,
                    *(q for q in claim_queries if q != top_sentence),
                ][:2]

        news_query = _build_news_query(cleaned_text, title=title, entities=entities)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fc_future = pool.submit(self._run_fact_check, claim_queries)
            news_future = pool.submit(self._run_newsapi, news_query, exclude_url=source_url)
            fact_check_res = fc_future.result()
            news_res = news_future.result()

        statuses = [fact_check_res.status, claimbuster_res.status, news_res.status]
        if all(st in {"unavailable", "disabled"} for st in statuses):
            overall_status = "unavailable"
            overall_reason = (
                "External fact-check, ClaimBuster, and NewsAPI sources are unconfigured "
                "or disabled."
            )
        elif any(st in {"unavailable", "error"} for st in statuses):
            overall_status = "partial"
            available_count = sum(1 for st in statuses if st == "available")
            overall_reason = (
                f"{available_count} of 3 external verification source(s) returned live data."
            )
        else:
            overall_status = "completed"
            overall_reason = "All enabled external verification sources completed."

        elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
        return EvidenceVerificationResult(
            status=overall_status,
            status_reason=overall_reason,
            processing_ms=elapsed_ms,
            fact_check=fact_check_res,
            claimbuster=claimbuster_res,
            news_coverage=news_res,
        )


def build_verification_key_findings(verification: EvidenceVerificationResult) -> list[str]:
    """Summarize active external verification outcomes into Fusion key findings."""
    findings: list[str] = []
    if verification.fact_check.status == "available":
        count = len(verification.fact_check.matches)
        if count > 0:
            first = verification.fact_check.matches[0]
            rating = f" ({first.textual_rating})" if first.textual_rating else ""
            findings.append(f"Google Fact Check matched {count} existing review(s){rating}.")
        else:
            findings.append("Google Fact Check found no prior published reviews for top claims.")

    if (
        verification.claimbuster.status == "available"
        and verification.claimbuster.max_score is not None
    ):
        peak_pct = round(verification.claimbuster.max_score * 100.0)
        findings.append(f"ClaimBuster scored peak claim check-worthiness at {peak_pct}%.")

    if verification.news_coverage.status == "available":
        count = len(verification.news_coverage.articles)
        if count > 0:
            contradicting = sum(
                1
                for item in verification.news_coverage.articles
                if item.stance_hint == "contradicting"
            )
            corroborating = sum(
                1
                for item in verification.news_coverage.articles
                if item.stance_hint == "corroborating"
            )
            findings.append(
                f"NewsAPI found {count} related article(s) "
                f"({corroborating} corroborating, {contradicting} contradicting)."
            )
        else:
            findings.append("NewsAPI found no matching English news coverage for this story.")

    return findings
