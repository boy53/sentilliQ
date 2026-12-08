"""Multi-source external evidence retrieval and grounded RAG verification service."""

from __future__ import annotations

import hashlib
import html
import re
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from threading import Lock
from urllib.parse import quote, urlparse

import httpx

from app.core.logging import get_logger
from app.services.rag_retrieval import (
    NLIStancePredictorProtocol,
    RawCandidatePassage,
    build_search_queries,
    chunk_extract_passages,
    classify_stance,
    evaluate_claims_and_synthesize,
    evidence_date_weight,
    extract_prioritized_claims,
    normalize_fact_check_rating,
    rerank_evidence_passages,
)
from app.services.reference_evidence import find_reference_passages
from shared.contracts.nlp import NamedEntity
from shared.contracts.verification import (
    ClaimBusterClaimScore,
    ClaimBusterSourceResult,
    EvidenceVerificationResult,
    FactCheckMatch,
    FactCheckSourceResult,
    KnowledgeArticle,
    KnowledgeSourceResult,
    NewsCoverageArticle,
    NewsStanceHint,
    NewsVerificationSourceResult,
)

logger = get_logger(__name__)

_GOOGLE_FACT_CHECK_ENDPOINT = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
_CLAIMBUSTER_ENDPOINT = "https://idir.uta.edu/claimbuster/api/v2/score/text/"
_NEWSAPI_ENDPOINT = "https://newsapi.org/v2/everything"
_WIKIPEDIA_API_ENDPOINT = "https://en.wikipedia.org/w/api.php"
_GDELT_DOC_ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
_GOOGLE_NEWS_RSS_ENDPOINT = "https://news.google.com/rss/search"
_USER_AGENT = "sentilliQ-EvidenceVerifier/1.0 (+https://sentilliq.netlify.app)"
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _safe_http_url(raw_url: str | None) -> str | None:
    """Validate an untrusted external URL allowing only HTTP(S) destinations."""
    if not raw_url or not isinstance(raw_url, str):
        return None
    cleaned = raw_url.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return None
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return cleaned[:2048]


def _normalize_compare_url(raw_url: str | None) -> str | None:
    safe = _safe_http_url(raw_url)
    return safe.rstrip("/").lower() if safe else None


def _mask_secrets(message: str, secrets: Sequence[str | None]) -> str:
    redacted = message
    for secret in secrets:
        if secret and len(secret) >= 3:
            redacted = redacted.replace(secret, "[REDACTED]")
    redacted = re.sub(r"([?&](?:key|apiKey|token)=)[^&\s]+", r"\1[REDACTED]", redacted)
    return redacted


def _format_gdelt_seendate(raw_date: object) -> str | None:
    if not isinstance(raw_date, str):
        return None
    cleaned = raw_date.strip()
    if re.fullmatch(r"\d{8}T\d{6}Z", cleaned):
        try:
            dt = datetime.strptime(cleaned, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            return None
    return cleaned[:64] or None


def _format_rss_pubdate(raw_date: str | None) -> str | None:
    if not raw_date:
        return None
    cleaned = raw_date.strip()
    try:
        dt = parsedate_to_datetime(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        else:
            dt = dt.astimezone(UTC)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, IndexError):
        return cleaned[:64] or None


def _clean_html_snippet(raw_html: str | None) -> str | None:
    if not raw_html:
        return None
    stripped = html.unescape(_TAG_STRIP_RE.sub(" ", raw_html))
    normalized = re.sub(r"\s+", " ", stripped).strip()
    return normalized[:1000] or None


def _classify_news_stance(
    query_terms: set[str],
    title: str,
    description: str | None,
) -> NewsStanceHint:
    """Thin public compatibility wrapper over negation-aware stance classification."""
    query_text = " ".join(sorted(query_terms))
    passage_text = f"{title} {description or ''}".strip()
    return classify_stance(query_text, passage_text)


class EvidenceVerificationService:
    """Queries public RAG and optional keyed verification APIs with strict fault isolation."""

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
        enable_wikipedia_rag: bool = False,
        enable_open_news_rag: bool = False,
        cache_ttl_seconds: int = 600,
        cache_max_entries: int = 256,
        client_factory: Callable[[], httpx.Client] | None = None,
        nli_classifier: NLIStancePredictorProtocol | None = None,
    ) -> None:
        self._timeout_seconds = max(1.0, float(timeout_seconds))
        self._enable_google_fact_check = bool(enable_google_fact_check)
        self._google_fact_check_api_key = (google_fact_check_api_key or "").strip() or None
        self._enable_claimbuster = bool(enable_claimbuster)
        self._claimbuster_api_key = (claimbuster_api_key or "").strip() or None
        self._enable_newsapi = bool(enable_newsapi)
        self._newsapi_api_key = (newsapi_api_key or "").strip() or None
        self._enable_wikipedia_rag = bool(enable_wikipedia_rag)
        self._enable_open_news_rag = bool(enable_open_news_rag)
        self._cache_ttl_seconds = max(0, int(cache_ttl_seconds))
        self._cache_max_entries = max(0, int(cache_max_entries))
        self._client_factory = client_factory
        self._nli_classifier = nli_classifier
        self._cache_lock = Lock()
        self._cache: OrderedDict[str, tuple[float, EvidenceVerificationResult]] = OrderedDict()

    def _create_client(self) -> httpx.Client:
        if self._client_factory is not None:
            return self._client_factory()
        per_call_timeout = min(self._timeout_seconds, 6.0)
        return httpx.Client(
            timeout=httpx.Timeout(per_call_timeout, connect=min(4.0, per_call_timeout)),
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        )

    def _build_cache_key(
        self,
        *,
        text: str,
        title: str | None,
        entities: Sequence[NamedEntity] | None,
        source_url: str | None,
    ) -> str:
        ent_sig = "|".join(
            sorted({e.text.strip().lower() for e in (entities or ()) if e.text.strip()})[:12]
        )
        source_sig = (
            f"fc={int(self._enable_google_fact_check and bool(self._google_fact_check_api_key))},"
            f"cb={int(self._enable_claimbuster and bool(self._claimbuster_api_key))},"
            f"newsapi={int(self._enable_newsapi and bool(self._newsapi_api_key))},"
            f"wiki={int(self._enable_wikipedia_rag)},"
            f"opennews={int(self._enable_open_news_rag)},"
            f"nli={int(bool(self._nli_classifier and self._nli_classifier.is_available()))}"
        )
        raw = "\n".join(
            [
                source_sig,
                (title or "").strip().lower(),
                ent_sig,
                _normalize_compare_url(source_url) or "",
                re.sub(r"\s+", " ", text).strip(),
            ]
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _get_cached(self, key: str) -> EvidenceVerificationResult | None:
        if self._cache_ttl_seconds <= 0 or self._cache_max_entries <= 0:
            return None
        now = time.monotonic()
        with self._cache_lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._cache.pop(key, None)
                return None
            self._cache.move_to_end(key)
            return value

    def _put_cached(self, key: str, value: EvidenceVerificationResult) -> None:
        if self._cache_ttl_seconds <= 0 or self._cache_max_entries <= 0:
            return
        if value.status == "unavailable":
            return
        now = time.monotonic()
        with self._cache_lock:
            self._cache[key] = (now + self._cache_ttl_seconds, value)
            self._cache.move_to_end(key)
            while len(self._cache) > self._cache_max_entries:
                self._cache.popitem(last=False)

    def _run_claimbuster(self, text: str) -> ClaimBusterSourceResult:
        if not self._enable_claimbuster:
            return ClaimBusterSourceResult(
                status="disabled",
                status_reason="ClaimBuster source is disabled by configuration.",
            )
        if not self._claimbuster_api_key:
            return ClaimBusterSourceResult(
                status="unavailable",
                status_reason=(
                    "ClaimBuster API key not configured; built-in claim extractor used instead."
                ),
            )

        snippet = text[:1500].strip()
        try:
            with self._create_client() as client:
                response = client.post(
                    _CLAIMBUSTER_ENDPOINT,
                    headers={"x-api-key": self._claimbuster_api_key},
                    json={"input_text": snippet},
                )
            if response.status_code == 429:
                return ClaimBusterSourceResult(
                    status="error",
                    status_reason="ClaimBuster rate-limited (HTTP 429); using built-in claims.",
                )
            if response.status_code != 200:
                return ClaimBusterSourceResult(
                    status="error",
                    status_reason=f"ClaimBuster API returned HTTP {response.status_code}.",
                )
            payload = response.json()
            raw_results = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(raw_results, list):
                return ClaimBusterSourceResult(
                    status="available",
                    status_reason="ClaimBuster returned no check-worthy sentence scores.",
                )
            scored: list[ClaimBusterClaimScore] = []
            for item in raw_results:
                if not isinstance(item, dict):
                    continue
                sentence = str(item.get("text") or "").strip()
                raw_score = item.get("score")
                if not sentence or not isinstance(raw_score, (int, float)):
                    continue
                clamped = min(1.0, max(0.0, float(raw_score)))
                scored.append(
                    ClaimBusterClaimScore(sentence=sentence[:1000], score=round(clamped, 4))
                )
            scored.sort(key=lambda c: c.score, reverse=True)
            if not scored:
                return ClaimBusterSourceResult(
                    status="available",
                    status_reason="ClaimBuster scored text with zero factual sentences.",
                )
            scores = [c.score for c in scored]
            return ClaimBusterSourceResult(
                status="available",
                status_reason=f"Scored {len(scored)} sentence(s) via ClaimBuster.",
                max_score=round(max(scores), 4),
                mean_score=round(sum(scores) / len(scores), 4),
                top_claims=scored[:5],
            )
        except Exception as exc:
            logger.warning(
                "ClaimBuster lookup failed cleanly.",
                extra={"error_type": type(exc).__name__},
            )
            return ClaimBusterSourceResult(
                status="error",
                status_reason=_mask_secrets(
                    f"ClaimBuster lookup failed ({type(exc).__name__}).",
                    (self._claimbuster_api_key,),
                ),
            )

    def _run_fact_check(self, queries: list[str]) -> FactCheckSourceResult:
        if not self._enable_google_fact_check:
            return FactCheckSourceResult(
                status="disabled",
                status_reason="Google Fact Check source is disabled by configuration.",
            )
        if not self._google_fact_check_api_key:
            return FactCheckSourceResult(
                status="unavailable",
                status_reason="Optional GOOGLE_FACT_CHECK_API_KEY is not configured.",
            )
        if not queries:
            return FactCheckSourceResult(
                status="available",
                status_reason="No claim queries extracted for fact-check search.",
            )

        searched: list[str] = []
        matches: list[FactCheckMatch] = []
        seen_keys: set[tuple[str, str | None]] = set()
        last_error: str | None = None

        try:
            with self._create_client() as client:
                for query in queries[:2]:
                    searched.append(query)
                    response = client.get(
                        _GOOGLE_FACT_CHECK_ENDPOINT,
                        params={
                            "query": query,
                            "languageCode": "en",
                            "pageSize": 5,
                            "key": self._google_fact_check_api_key,
                        },
                    )
                    if response.status_code == 429:
                        last_error = "Google Fact Check API rate-limited (HTTP 429)."
                        continue
                    if response.status_code != 200:
                        last_error = f"Google Fact Check API returned HTTP {response.status_code}."
                        continue
                    payload = response.json()
                    claims = payload.get("claims") if isinstance(payload, dict) else None
                    if not isinstance(claims, list):
                        continue
                    for claim in claims:
                        if not isinstance(claim, dict):
                            continue
                        claim_text = str(claim.get("text") or "").strip()
                        claimant = (
                            str(claim.get("claimant")).strip()[:255]
                            if claim.get("claimant")
                            else None
                        )
                        reviews = claim.get("claimReview")
                        if not claim_text or not isinstance(reviews, list) or not reviews:
                            continue
                        review = reviews[0] if isinstance(reviews[0], dict) else {}
                        publisher = review.get("publisher")
                        pub_name = (
                            str(publisher.get("name")).strip()[:255]
                            if isinstance(publisher, dict) and publisher.get("name")
                            else None
                        )
                        pub_site = (
                            str(publisher.get("site")).strip()[:255]
                            if isinstance(publisher, dict) and publisher.get("site")
                            else None
                        )
                        review_url = _safe_http_url(review.get("url"))
                        dedup_key = (claim_text.lower(), review_url)
                        if dedup_key in seen_keys:
                            continue
                        seen_keys.add(dedup_key)
                        matches.append(
                            FactCheckMatch(
                                claim_text=claim_text[:1000],
                                claimant=claimant,
                                textual_rating=(
                                    str(review.get("textualRating")).strip()[:255]
                                    if review.get("textualRating")
                                    else None
                                ),
                                publisher_name=pub_name,
                                publisher_site=pub_site,
                                review_url=review_url,
                                title=(
                                    str(review.get("title")).strip()[:500]
                                    if review.get("title")
                                    else None
                                ),
                                review_date=(
                                    str(review.get("reviewDate")).strip()[:64]
                                    if review.get("reviewDate")
                                    else None
                                ),
                            )
                        )
                        if len(matches) >= 10:
                            break
                    if len(matches) >= 10:
                        break

            if last_error and not matches:
                return FactCheckSourceResult(
                    status="error",
                    status_reason=last_error,
                    queries_searched=searched,
                )
            reason = (
                f"Matched {len(matches)} fact-check review(s)."
                if matches
                else "No matching published fact-checks found."
            )
            return FactCheckSourceResult(
                status="available",
                status_reason=reason,
                queries_searched=searched,
                matches=matches,
            )
        except Exception as exc:
            logger.warning(
                "Google Fact Check lookup failed cleanly.",
                extra={"error_type": type(exc).__name__},
            )
            return FactCheckSourceResult(
                status="error",
                status_reason=_mask_secrets(
                    f"Google Fact Check lookup failed ({type(exc).__name__}).",
                    (self._google_fact_check_api_key,),
                ),
                queries_searched=searched,
            )

    def _run_wikipedia(self, wiki_queries: list[str]) -> KnowledgeSourceResult:
        if not self._enable_wikipedia_rag:
            return KnowledgeSourceResult(
                status="disabled",
                status_reason="Wikipedia RAG retrieval is disabled.",
            )
        if not wiki_queries:
            return KnowledgeSourceResult(
                status="available",
                status_reason="No salient entities or topic keywords found for Wikipedia lookup.",
            )

        searched: list[str] = []
        articles: list[KnowledgeArticle] = []
        seen_titles: set[str] = set()
        last_error: str | None = None

        try:
            with self._create_client() as client:
                for query in wiki_queries[:2]:
                    searched.append(query)
                    response = client.get(
                        _WIKIPEDIA_API_ENDPOINT,
                        params={
                            "action": "query",
                            "generator": "search",
                            "gsrsearch": query,
                            "gsrlimit": 4,
                            "prop": "extracts|info",
                            "exintro": 1,
                            "explaintext": 1,
                            "exchars": 900,
                            "inprop": "url",
                            "format": "json",
                            "formatversion": 2,
                        },
                    )
                    if response.status_code == 429:
                        last_error = "Wikipedia API rate-limited (HTTP 429)."
                        continue
                    if response.status_code != 200:
                        last_error = f"Wikipedia API returned HTTP {response.status_code}."
                        continue
                    payload = response.json()
                    query_obj = payload.get("query") if isinstance(payload, dict) else None
                    raw_pages = query_obj.get("pages") if isinstance(query_obj, dict) else None
                    if isinstance(raw_pages, dict):
                        page_iter = list(raw_pages.values())
                    elif isinstance(raw_pages, list):
                        page_iter = raw_pages
                    else:
                        page_iter = []

                    page_iter.sort(
                        key=lambda p: int(p.get("index", 999)) if isinstance(p, dict) else 999
                    )
                    for page in page_iter:
                        if not isinstance(page, dict):
                            continue
                        page_title = str(page.get("title") or "").strip()
                        extract = re.sub(r"\s+", " ", str(page.get("extract") or "")).strip()
                        if not page_title or not extract:
                            continue
                        norm_title = page_title.lower()
                        if norm_title in seen_titles:
                            continue
                        seen_titles.add(norm_title)
                        raw_url = page.get("canonicalurl") or page.get("fullurl")
                        slug = quote(page_title.replace(" ", "_"))
                        fallback_url = f"https://en.wikipedia.org/wiki/{slug}"
                        safe_url = _safe_http_url(str(raw_url) if raw_url else fallback_url)
                        if not safe_url:
                            continue
                        articles.append(
                            KnowledgeArticle(
                                title=page_title[:500],
                                extract=extract[:2000],
                                url=safe_url,
                                source_name="Wikipedia",
                            )
                        )
                        if len(articles) >= 6:
                            break
                    if len(articles) >= 6:
                        break

            if last_error and not articles:
                return KnowledgeSourceResult(
                    status="error",
                    status_reason=last_error,
                    queries_searched=searched,
                )
            reason = (
                f"Retrieved {len(articles)} Wikipedia reference summary page(s)."
                if articles
                else "No matching Wikipedia reference articles found."
            )
            return KnowledgeSourceResult(
                status="available",
                status_reason=reason,
                queries_searched=searched,
                articles=articles,
            )
        except Exception as exc:
            logger.warning(
                "Wikipedia RAG lookup failed cleanly.",
                extra={"error_type": type(exc).__name__},
            )
            return KnowledgeSourceResult(
                status="error",
                status_reason=f"Wikipedia lookup failed ({type(exc).__name__}).",
                queries_searched=searched,
            )

    def _run_newsapi(
        self,
        news_query: str,
        *,
        claim_text: str,
        exclude_url: str | None = None,
    ) -> NewsVerificationSourceResult:
        exclude_norm = _normalize_compare_url(exclude_url)
        try:
            with self._create_client() as client:
                response = client.get(
                    _NEWSAPI_ENDPOINT,
                    headers={"x-api-key": self._newsapi_api_key or ""},
                    params={
                        "q": news_query,
                        "language": "en",
                        "sortBy": "relevancy",
                        "pageSize": 6,
                    },
                )
            if response.status_code == 429:
                return NewsVerificationSourceResult(
                    status="error",
                    status_reason="NewsAPI rate-limited (HTTP 429).",
                    provider="newsapi",
                    query=news_query,
                )
            if response.status_code != 200:
                return NewsVerificationSourceResult(
                    status="error",
                    status_reason=f"NewsAPI returned HTTP {response.status_code}.",
                    provider="newsapi",
                    query=news_query,
                )
            payload = response.json()
            raw_articles = payload.get("articles") if isinstance(payload, dict) else None
            total_results = (
                int(payload.get("totalResults") or 0) if isinstance(payload, dict) else 0
            )
            articles: list[NewsCoverageArticle] = []
            if isinstance(raw_articles, list):
                for raw in raw_articles:
                    if not isinstance(raw, dict):
                        continue
                    art_url = _safe_http_url(raw.get("url"))
                    art_title = str(raw.get("title") or "").strip()
                    if not art_url or not art_title or art_title == "[Removed]":
                        continue
                    if exclude_norm and _normalize_compare_url(art_url) == exclude_norm:
                        continue
                    source_obj = raw.get("source")
                    source_name = (
                        str(source_obj.get("name")).strip()[:255]
                        if isinstance(source_obj, dict) and source_obj.get("name")
                        else None
                    )
                    description = (
                        str(raw.get("description")).strip()[:1000]
                        if raw.get("description")
                        else None
                    )
                    stance = classify_stance(claim_text, f"{art_title} {description or ''}")
                    raw_author = raw.get("author")
                    author = str(raw_author).strip()[:255] if raw_author else None
                    articles.append(
                        NewsCoverageArticle(
                            title=art_title[:500],
                            source_name=source_name,
                            author=author,
                            url=art_url,
                            published_at=(
                                str(raw.get("publishedAt")).strip()[:64]
                                if raw.get("publishedAt")
                                else None
                            ),
                            description=description,
                            stance_hint=stance,
                        )
                    )
                    if len(articles) >= 6:
                        break
            reason = (
                f"Retrieved {len(articles)} NewsAPI article(s)."
                if articles
                else "No matching NewsAPI articles found."
            )
            return NewsVerificationSourceResult(
                status="available",
                status_reason=reason,
                provider="newsapi",
                query=news_query,
                total_results=max(0, total_results),
                articles=articles,
            )
        except Exception as exc:
            logger.warning(
                "NewsAPI lookup failed cleanly.",
                extra={"error_type": type(exc).__name__},
            )
            return NewsVerificationSourceResult(
                status="error",
                status_reason=_mask_secrets(
                    f"NewsAPI lookup failed ({type(exc).__name__}).",
                    (self._newsapi_api_key,),
                ),
                provider="newsapi",
                query=news_query,
            )

    def _query_gdelt(
        self,
        news_query: str,
        *,
        claim_text: str,
        exclude_norm: str | None,
    ) -> NewsVerificationSourceResult:
        with self._create_client() as client:
            response = client.get(
                _GDELT_DOC_ENDPOINT,
                params={
                    "query": f"{news_query} sourcelang:english",
                    "mode": "ArtList",
                    "format": "json",
                    "maxrecords": 8,
                    "sort": "HybridRel",
                },
            )
        if response.status_code == 429:
            return NewsVerificationSourceResult(
                status="error",
                status_reason="GDELT Doc API rate-limited (HTTP 429).",
                provider="gdelt",
                query=news_query,
            )
        if response.status_code != 200:
            return NewsVerificationSourceResult(
                status="error",
                status_reason=f"GDELT Doc API returned HTTP {response.status_code}.",
                provider="gdelt",
                query=news_query,
            )
        payload = response.json()
        raw_articles = payload.get("articles") if isinstance(payload, dict) else None
        articles: list[NewsCoverageArticle] = []
        seen_urls: set[str] = set()
        if isinstance(raw_articles, list):
            for raw in raw_articles:
                if not isinstance(raw, dict):
                    continue
                art_url = _safe_http_url(raw.get("url"))
                art_title = str(raw.get("title") or "").strip()
                if not art_url or not art_title:
                    continue
                norm = _normalize_compare_url(art_url) or art_url.lower()
                if (exclude_norm and norm == exclude_norm) or norm in seen_urls:
                    continue
                seen_urls.add(norm)
                domain = str(raw.get("domain") or "").strip()[:255] or None
                stance = classify_stance(claim_text, art_title)
                articles.append(
                    NewsCoverageArticle(
                        title=art_title[:500],
                        source_name=domain,
                        author=None,
                        url=art_url,
                        published_at=_format_gdelt_seendate(raw.get("seendate")),
                        description=None,
                        stance_hint=stance,
                    )
                )
                if len(articles) >= 6:
                    break
        return NewsVerificationSourceResult(
            status="available",
            status_reason=(
                f"Retrieved {len(articles)} open-web news article(s) via GDELT."
                if articles
                else "GDELT returned no matching English news articles."
            ),
            provider="gdelt",
            query=news_query,
            total_results=len(articles),
            articles=articles,
        )

    def _query_google_news_rss(
        self,
        news_query: str,
        *,
        claim_text: str,
        exclude_norm: str | None,
    ) -> NewsVerificationSourceResult:
        with self._create_client() as client:
            response = client.get(
                _GOOGLE_NEWS_RSS_ENDPOINT,
                params={
                    "q": news_query,
                    "hl": "en-US",
                    "gl": "US",
                    "ceid": "US:en",
                },
            )
        if response.status_code == 429:
            return NewsVerificationSourceResult(
                status="error",
                status_reason="Google News RSS rate-limited (HTTP 429).",
                provider="google_news_rss",
                query=news_query,
            )
        if response.status_code != 200:
            return NewsVerificationSourceResult(
                status="error",
                status_reason=f"Google News RSS returned HTTP {response.status_code}.",
                provider="google_news_rss",
                query=news_query,
            )

        xml_text = response.text or ""
        upper_head = xml_text[:2048].upper()
        if "<!DOCTYPE" in upper_head or "<!ENTITY" in upper_head:
            return NewsVerificationSourceResult(
                status="error",
                status_reason="Rejected unsafe XML DTD/ENTITY declarations in RSS feed.",
                provider="google_news_rss",
                query=news_query,
            )

        root = ET.fromstring(xml_text)
        articles: list[NewsCoverageArticle] = []
        seen_urls: set[str] = set()
        for item in root.findall("./channel/item"):
            art_url = _safe_http_url(item.findtext("link"))
            art_title = re.sub(r"\s+", " ", item.findtext("title") or "").strip()
            if not art_url or not art_title:
                continue
            norm = _normalize_compare_url(art_url) or art_url.lower()
            if (exclude_norm and norm == exclude_norm) or norm in seen_urls:
                continue
            seen_urls.add(norm)
            source_el = item.find("source")
            source_name = (
                source_el.text.strip()[:255] if source_el is not None and source_el.text else None
            )
            description = _clean_html_snippet(item.findtext("description"))
            stance = classify_stance(claim_text, f"{art_title} {description or ''}")
            articles.append(
                NewsCoverageArticle(
                    title=art_title[:500],
                    source_name=source_name,
                    author=None,
                    url=art_url,
                    published_at=_format_rss_pubdate(item.findtext("pubDate")),
                    description=description,
                    stance_hint=stance,
                )
            )
            if len(articles) >= 6:
                break

        return NewsVerificationSourceResult(
            status="available",
            status_reason=(
                f"Retrieved {len(articles)} open-web news article(s) via Google News RSS."
                if articles
                else "Google News RSS returned no matching articles."
            ),
            provider="google_news_rss",
            query=news_query,
            total_results=len(articles),
            articles=articles,
        )

    def _run_news(
        self,
        news_query: str,
        *,
        claim_text: str,
        exclude_url: str | None = None,
    ) -> NewsVerificationSourceResult:
        if not news_query:
            return NewsVerificationSourceResult(
                status="available",
                status_reason="Insufficient keywords to query external news sources.",
                query=None,
            )

        if self._enable_newsapi and self._newsapi_api_key:
            return self._run_newsapi(news_query, claim_text=claim_text, exclude_url=exclude_url)

        if not self._enable_open_news_rag:
            if not self._enable_newsapi:
                return NewsVerificationSourceResult(
                    status="disabled",
                    status_reason="News search is disabled by configuration.",
                )
            return NewsVerificationSourceResult(
                status="unavailable",
                status_reason="Optional NEWSAPI_API_KEY is not configured.",
            )

        exclude_norm = _normalize_compare_url(exclude_url)
        try:
            rss_res = self._query_google_news_rss(
                news_query, claim_text=claim_text, exclude_norm=exclude_norm
            )
            if rss_res.status == "available" and rss_res.articles:
                return rss_res
        except Exception as exc:
            logger.warning(
                "Google News RSS lookup failed; trying GDELT fallback.",
                extra={"error_type": type(exc).__name__},
            )
            rss_res = NewsVerificationSourceResult(
                status="error",
                status_reason=f"Google News RSS lookup failed ({type(exc).__name__}).",
                provider="google_news_rss",
                query=news_query,
            )

        if rss_res.status == "error" and "DTD/ENTITY" in (rss_res.status_reason or ""):
            return rss_res

        try:
            gdelt_res = self._query_gdelt(
                news_query, claim_text=claim_text, exclude_norm=exclude_norm
            )
            if gdelt_res.status == "available":
                return gdelt_res
            return rss_res if rss_res.status == "available" else gdelt_res
        except Exception as exc:
            logger.warning(
                "GDELT news fallback failed cleanly.",
                extra={"error_type": type(exc).__name__},
            )
            if rss_res.status == "available":
                return rss_res
            return NewsVerificationSourceResult(
                status="error",
                status_reason=f"Open news lookup failed ({type(exc).__name__}).",
                provider="gdelt",
                query=news_query,
            )

    def _compute_overall_status(
        self,
        *,
        fact_check_res: FactCheckSourceResult,
        claimbuster_res: ClaimBusterSourceResult,
        news_res: NewsVerificationSourceResult,
        knowledge_res: KnowledgeSourceResult | None,
    ) -> tuple[str, str]:
        eligible: list[tuple[str, str]] = []
        if self._enable_google_fact_check and self._google_fact_check_api_key:
            eligible.append(("Google Fact Check", fact_check_res.status))
        if self._enable_claimbuster and self._claimbuster_api_key:
            eligible.append(("ClaimBuster", claimbuster_res.status))
        if (self._enable_newsapi and self._newsapi_api_key) or self._enable_open_news_rag:
            eligible.append(("News cross-check", news_res.status))
        if self._enable_wikipedia_rag and knowledge_res is not None:
            eligible.append(("Wikipedia RAG", knowledge_res.status))

        if not eligible:
            return (
                "unavailable",
                "External verification sources are unconfigured; numerical risk score unaffected.",
            )

        available_names = [name for name, st in eligible if st == "available"]
        error_names = [name for name, st in eligible if st == "error"]
        if not available_names:
            return (
                "unavailable",
                f"External verification sources returned no live data ({', '.join(error_names)}).",
            )
        if not error_names and len(available_names) == len(eligible):
            return (
                "completed",
                f"Live RAG verification completed across {', '.join(available_names)}.",
            )
        return (
            "partial",
            f"Live verification succeeded for {', '.join(available_names)} "
            f"({len(error_names)} source error(s)).",
        )

    def verify(
        self,
        *,
        text: str | None,
        title: str | None = None,
        entities: Sequence[NamedEntity] | None = None,
        source_url: str | None = None,
        skip_cache: bool = False,
        single_claim: bool = False,
    ) -> EvidenceVerificationResult:
        """Run concurrent multi-source RAG verification without throwing to callers."""
        started = time.perf_counter()
        cleaned_text = (text or "").strip()
        if not cleaned_text:
            return EvidenceVerificationResult(
                status="unavailable",
                verdict="UNCERTAIN",
                status_reason="No text available for external evidence verification.",
                processing_ms=0,
                fact_check=FactCheckSourceResult(
                    status="unavailable",
                    status_reason="No claim text extracted.",
                ),
                claimbuster=ClaimBusterSourceResult(
                    status="unavailable",
                    status_reason="No claim text extracted.",
                ),
                news_coverage=NewsVerificationSourceResult(
                    status="unavailable",
                    status_reason="No claim text extracted.",
                ),
                knowledge_base=(
                    KnowledgeSourceResult(
                        status="unavailable",
                        status_reason="No claim text extracted.",
                    )
                    if self._enable_wikipedia_rag
                    else None
                ),
            )

        cache_key = self._build_cache_key(
            text=cleaned_text,
            title=title,
            entities=entities,
            source_url=source_url,
        )
        if single_claim:
            cache_key += ":claim"
        cached = None if skip_cache else self._get_cached(cache_key)
        if cached is not None:
            elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
            return cached.model_copy(update={"cache_hit": True, "processing_ms": elapsed_ms})

        local_claims = extract_prioritized_claims(
            cleaned_text, title=title, entities=entities, limit=3
        )
        if single_claim and len(cleaned_text) <= 1000:
            local_claims = [(cleaned_text[:1000], local_claims[0][1] if local_claims else 0.5)]
        claim_queries = [claim_text for claim_text, _ in local_claims[:2]]
        news_query, wiki_queries = build_search_queries(
            cleaned_text, title=title, entities=entities
        )
        lead_claim = claim_queries[0] if claim_queries else (title or news_query)

        pool = ThreadPoolExecutor(max_workers=4)
        try:
            cb_future = pool.submit(self._run_claimbuster, cleaned_text)
            fc_future = pool.submit(self._run_fact_check, claim_queries)
            news_future = pool.submit(
                self._run_news,
                news_query,
                claim_text=lead_claim,
                exclude_url=source_url,
            )
            wiki_future = (
                pool.submit(self._run_wikipedia, wiki_queries)
                if self._enable_wikipedia_rag
                else None
            )
            futures = [cb_future, fc_future, news_future]
            if wiki_future is not None:
                futures.append(wiki_future)
            wait(futures, timeout=self._timeout_seconds * 0.70)
            timeout_reason = "Source lookup exceeded its time budget."
            claimbuster_res = (
                cb_future.result()
                if cb_future.done()
                else ClaimBusterSourceResult(status="error", status_reason=timeout_reason)
            )
            fact_check_res = (
                fc_future.result()
                if fc_future.done()
                else FactCheckSourceResult(status="error", status_reason=timeout_reason)
            )
            news_res = (
                news_future.result()
                if news_future.done()
                else NewsVerificationSourceResult(status="error", status_reason=timeout_reason)
            )
            knowledge_res = None
            if wiki_future is not None:
                knowledge_res = (
                    wiki_future.result()
                    if wiki_future.done()
                    else KnowledgeSourceResult(status="error", status_reason=timeout_reason)
                )
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        external_scores = {c.sentence.lower(): c.score for c in claimbuster_res.top_claims}
        prioritized_claims = extract_prioritized_claims(
            cleaned_text,
            title=title,
            entities=entities,
            external_scores=external_scores or None,
            limit=3,
        )

        if single_claim and len(cleaned_text) <= 1000:
            prioritized_claims = local_claims
        raw_passages = find_reference_passages(prioritized_claims)
        for match in fact_check_res.matches:
            snippet_parts = [f'Claim checked: "{match.claim_text}"']
            if match.textual_rating:
                snippet_parts.append(f"Rating: {match.textual_rating}.")
            if match.title and match.title != match.claim_text:
                snippet_parts.append(match.title)
            raw_passages.append(
                RawCandidatePassage(
                    source_type="fact_check",
                    provider="Google Fact Check",
                    title=match.title or match.claim_text,
                    snippet=" ".join(snippet_parts)[:1000],
                    url=match.review_url,
                    publisher=match.publisher_name or match.publisher_site,
                    published_at=match.review_date,
                    rating=match.textual_rating,
                    explicit_stance=normalize_fact_check_rating(match.textual_rating),
                )
            )

        if knowledge_res is not None:
            for wiki_art in knowledge_res.articles:
                chunks = chunk_extract_passages(wiki_art.extract, max_chunks=2)
                for chunk in chunks:
                    raw_passages.append(
                        RawCandidatePassage(
                            source_type="wikipedia",
                            provider="Wikipedia",
                            title=wiki_art.title,
                            snippet=chunk,
                            url=wiki_art.url,
                            publisher="Wikipedia",
                            published_at=None,
                        )
                    )

        news_provider_label = {
            "newsapi": "NewsAPI",
            "gdelt": "GDELT News",
            "google_news_rss": "Google News",
        }.get(news_res.provider or "", news_res.provider or "News")
        for article in news_res.articles:
            raw_passages.append(
                RawCandidatePassage(
                    source_type="news",
                    provider=news_provider_label,
                    title=article.title,
                    snippet=article.description or article.title,
                    url=article.url,
                    publisher=article.source_name,
                    published_at=article.published_at,
                )
            )

        evidence_passages = rerank_evidence_passages(
            prioritized_claims,
            raw_passages,
            entities=entities,
            limit=8,
            nli_classifier=self._nli_classifier,
        )

        # Backfill passage-derived relevance/stance onto structured source items.
        passage_by_url = {p.url: p for p in evidence_passages if p.url}
        if news_res.articles:
            updated_articles: list[NewsCoverageArticle] = []
            for article in news_res.articles:
                matched_p = passage_by_url.get(article.url)
                if matched_p is not None:
                    updated_articles.append(
                        article.model_copy(
                            update={
                                "relevance_score": matched_p.relevance_score,
                                "stance_hint": matched_p.stance,
                            }
                        )
                    )
                else:
                    weight = evidence_date_weight(
                        lead_claim,
                        f"{article.title} {article.description or ''}",
                        article.published_at,
                    )
                    updated_articles.append(
                        article.model_copy(update={"stance_hint": "related"})
                        if weight < 1.0
                        else article
                    )
            news_res = news_res.model_copy(update={"articles": updated_articles})

        if knowledge_res is not None and knowledge_res.articles:
            updated_wiki: list[KnowledgeArticle] = []
            for wiki_art in knowledge_res.articles:
                best_rel = max(
                    (p.relevance_score for p in evidence_passages if p.url == wiki_art.url),
                    default=wiki_art.relevance_score,
                )
                updated_wiki.append(wiki_art.model_copy(update={"relevance_score": best_rel}))
            knowledge_res = knowledge_res.model_copy(update={"articles": updated_wiki})

        claims, overall_verdict, evidence_confidence, grounded_summary = (
            evaluate_claims_and_synthesize(prioritized_claims, evidence_passages)
        )
        overall_status, status_reason = self._compute_overall_status(
            fact_check_res=fact_check_res,
            claimbuster_res=claimbuster_res,
            news_res=news_res,
            knowledge_res=knowledge_res,
        )

        if overall_status == "unavailable" and evidence_passages:
            overall_status = "partial"
            status_reason = "Evidence was retrieved from the primary-source reference index."
        elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
        result = EvidenceVerificationResult(
            status=overall_status,  # type: ignore[arg-type]
            status_reason=status_reason,
            processing_ms=elapsed_ms,
            cache_hit=False,
            overall_verdict=overall_verdict,
            verdict={
                "supported": "REAL",
                "refuted": "FAKE",
                "contested": "SUSPICIOUS",
                "partially_supported": "UNCERTAIN",
                "unverified": "UNCERTAIN",
            }[overall_verdict],
            evidence_confidence=evidence_confidence,
            grounded_summary=grounded_summary,
            fact_check=fact_check_res,
            claimbuster=claimbuster_res,
            news_coverage=news_res,
            knowledge_base=knowledge_res,
            claims=claims,
            evidence_passages=evidence_passages,
        )
        if overall_status == "completed" or evidence_confidence is not None:
            self._put_cached(cache_key, result)
        return result


def build_verification_key_findings(verification: EvidenceVerificationResult) -> list[str]:
    """Generate concise fusion key-finding lines for retrieved external RAG evidence."""
    findings: list[str] = []
    if verification.grounded_summary and verification.evidence_passages:
        verdict_label = verification.overall_verdict.replace("_", " ").title()
        findings.append(
            f"Live RAG verification ({verdict_label}): {verification.grounded_summary}"[:300]
        )

    if verification.fact_check.status == "available" and verification.fact_check.matches:
        top = verification.fact_check.matches[0]
        rating = f" ({top.textual_rating})" if top.textual_rating else ""
        publisher = f" by {top.publisher_name}" if top.publisher_name else ""
        findings.append(
            f"Google Fact Check match(es): {len(verification.fact_check.matches)} review(s) "
            f"found, including rating{rating}{publisher}."
        )
    if (
        verification.claimbuster.status == "available"
        and verification.claimbuster.max_score is not None
    ):
        peak_pct = round(verification.claimbuster.max_score * 100.0)
        findings.append(f"ClaimBuster peak check-worthiness score: {peak_pct}%.")
    if verification.news_coverage.status == "available" and verification.news_coverage.articles:
        count = len(verification.news_coverage.articles)
        provider_name = verification.news_coverage.provider or "news search"
        corroborating = sum(
            1 for item in verification.news_coverage.articles if item.stance_hint == "corroborating"
        )
        contradicting = sum(
            1 for item in verification.news_coverage.articles if item.stance_hint == "contradicting"
        )
        findings.append(
            f"News cross-check ({provider_name}) retrieved {count} article(s) "
            f"({corroborating} corroborating, {contradicting} contradicting/fact-check)."
        )
    if (
        verification.knowledge_base is not None
        and verification.knowledge_base.status == "available"
        and verification.knowledge_base.articles
    ):
        titles = ", ".join(art.title for art in verification.knowledge_base.articles[:2])
        findings.append(
            f"Wikipedia reference retrieval matched {len(verification.knowledge_base.articles)} "
            f"page(s): {titles}."
        )
    return findings[:5]
