"""Discover publisher stories and extract relevant, citable article passages."""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from threading import Lock
from urllib.parse import parse_qsl, quote_plus, urlencode, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import numpy as np

from ai.base.fetch import ModelChecksumError
from app.core.exceptions import AppError
from app.services.outbound_http import PublicHTTPTransport, clean_external_text, parse_external_xml
from app.services.rag_retrieval import (
    chunk_extract_passages,
    compute_bm25_scores,
    extract_surface_query_tokens,
    tokenize_terms,
)
from app.services.url_fetcher import UrlFetcherService
from shared.contracts.verification import NewsCoverageArticle, NewsVerificationSourceResult

logger = logging.getLogger(__name__)

# Publisher coverage adapted from Jamil255/new_scraper_pipeline (faa99f0).
_PUBLISHERS = {
    "abcnews.go.com": "ABC News",
    "aljazeera.com": "Al Jazeera",
    "apnews.com": "Associated Press",
    "arabnews.com": "Arab News",
    "bbc.co.uk": "BBC News",
    "bbc.com": "BBC News",
    "breitbart.com": "Breitbart",
    "cbsnews.com": "CBS News",
    "cnn.com": "CNN",
    "dawn.com": "Dawn",
    "dw.com": "DW",
    "euronews.com": "Euronews",
    "factcheck.org": "FactCheck.org",
    "foxnews.com": "Fox News",
    "france24.com": "France 24",
    "fullfact.org": "Full Fact",
    "middleeasteye.net": "Middle East Eye",
    "nasa.gov": "NASA",
    "nbcnews.com": "NBC News",
    "npr.org": "NPR",
    "pbs.org": "PBS",
    "politifact.com": "PolitiFact",
    "reuters.com": "Reuters",
    "snopes.com": "Snopes",
    "theguardian.com": "The Guardian",
    "time.com": "TIME",
    "who.int": "WHO",
}
_UNREADABLE_HOSTS = frozenset(
    {
        "news.google.com",
        "google.com",
        "youtube.com",
        "youtu.be",
        "twitter.com",
        "x.com",
        "facebook.com",
        "instagram.com",
        "tiktok.com",
        "reddit.com",
        "t.co",
    }
)
_DAWN_SECTION_URL = "https://www.dawn.com/pakistan"
_DAWN_STORY_PATH = re.compile(r"^(/news/[0-9]+)(?:/[^/]*)?/?$")
_PUBLISHER_LISTINGS: dict[str, tuple[str, ...]] = {
    "theguardian.com": ("https://www.theguardian.com/world/rss",),
    "aljazeera.com": ("https://www.aljazeera.com/xml/rss/all.xml",),
    "bbc.co.uk": ("https://feeds.bbci.co.uk/news/world/rss.xml",),
    "dawn.com": (
        "https://www.dawn.com/feeds/pakistan",
        "https://www.dawn.com/feeds/home",
        "https://www.dawn.com/feeds/latest-news",
        _DAWN_SECTION_URL,
        "https://www.dawn.com/feeds/sitemap",
    ),
    "npr.org": ("https://feeds.npr.org/1001/rss.xml",),
    "dw.com": ("https://rss.dw.com/xml/rss-en-world",),
    "foxnews.com": ("https://moxie.foxnews.com/google-publisher/world.xml",),
    "time.com": ("https://time.com/feed/",),
}
_FEED_DOMAIN_ALIASES: dict[str, set[str]] = {
    "bbc.co.uk": {"bbc.co.uk", "bbc.com"},
    "bbc.com": {"bbc.co.uk", "bbc.com"},
}
_FEED_MAX_BYTES = 1536 * 1024
_CONTENT_ENCODED_TAG = "{http://purl.org/rss/1.0/modules/content/}encoded"
_RSS_BOILERPLATE_CLASSES = frozenset(
    {
        "raw-html-embed-wrapper",
        "related-articles",
        "related-content",
        "newsletter-signup",
        "ad-container",
        "article-share",
    }
)
_RSS_SKIP_TAGS = frozenset({"script", "style", "noscript", "template", "svg", "iframe"})
_RSS_BLOCK_TAGS = frozenset({"p", "div", "li", "blockquote", "h1", "h2", "h3", "h4"})
_RSS_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_RSS_BOILERPLATE_LINE = re.compile(
    r"^(?:published in dawn,|read (?:more|also)\s*:|sign up for (?:our|the)\b|"
    r"subscribe to (?:our|the)\b|follow us on\b|advertisement$)",
    re.IGNORECASE,
)
_GOOGLE_SITE_RSS_ENDPOINT = "https://news.google.com/rss/search"
_TRACKING_PARAMS = {"fbclid", "gclid", "cmp", "ito"}
_USER_AGENT = "sentilliQ-URLAnalyzer/1.0"
_XML_DECLARATION = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _is_readable_article_url(url: str) -> str | None:
    """Return normalized host when a URL points to a direct public HTTPS webpage."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().removeprefix("www.")
        if (
            parts.scheme == "https"
            and parts.port in (None, 443)
            and parts.username is None
            and not parts.fragment
            and "." in host
            and host not in _UNREADABLE_HOSTS
        ):
            return host
    except ValueError:
        pass
    return None


def _publisher_domain(url: str) -> str | None:
    host = _is_readable_article_url(url)
    return host if host in _PUBLISHERS else None


def news_url_key(url: str) -> str:
    """Identify the same story across common tracking and permalink variants."""
    try:
        parts = urlsplit(url)
        query = sorted(
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
        )
        return parts._replace(
            scheme="",
            netloc=parts.netloc.lower().removeprefix("www."),
            path=parts.path.rstrip("/"),
            fragment="",
            query=urlencode(query),
        ).geturl()
    except ValueError:
        return url


def news_story_key(url: str) -> str:
    """Match Dawn short links and headline slugs to the same verification source."""
    key = news_url_key(url)
    try:
        parts = urlsplit(key)
    except ValueError:
        return key
    if parts.netloc in {"dawn.com", "dawn.com:443"} and (
        story := _DAWN_STORY_PATH.fullmatch(parts.path)
    ):
        return f"//dawn.com{story[1]}"
    return key


def _headline_key(article: NewsCoverageArticle) -> str | None:
    title = article.title.casefold()
    if article.source_name:
        title = title.removesuffix(f" - {article.source_name.casefold()}")
    words = re.findall(r"[^\W_]+", title)
    return " ".join(words) if len(words) >= 5 else None


def _rss_date(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        return parsed.replace(tzinfo=parsed.tzinfo or UTC).astimezone(UTC).isoformat()
    except (TypeError, ValueError, OverflowError, IndexError):
        return None


def _parse_iso_or_rss_date(value: str) -> str | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        parsed = datetime.fromisoformat(cleaned)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        else:
            parsed = parsed.astimezone(UTC)
        return parsed.isoformat()
    except ValueError:
        return _rss_date(cleaned)


@dataclass
class _DawnStoryCard:
    url: str = ""
    title: list[str] = field(default_factory=list)
    excerpt: list[str] = field(default_factory=list)
    published_at: str | None = None


class _DawnSectionParser(HTMLParser):
    """Read Dawn story cards in the main section, excluding navigation and paid cards."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._scopes: list[tuple[str, str]] = []
        self._card: _DawnStoryCard | None = None
        self.articles: list[NewsCoverageArticle] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _RSS_VOID_TAGS:
            return
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        scope = ""
        # The section's Branded Content panel uses the bg-beige-300 class.
        if tag in _RSS_SKIP_TAGS or tag in {"aside", "nav", "footer"} or "bg-beige-300" in classes:
            scope = "skip"
        elif tag == "main":
            scope = "main"
        elif not any(s == "skip" for _, s in self._scopes):
            if self._card is None:
                if (
                    tag == "article"
                    and "story" in classes
                    and ("main", "main") in self._scopes
                    and len(self.articles) < 80
                ):
                    self._card = _DawnStoryCard()
                    scope = "card"
            elif tag == "a" and "story__link" in classes and not self._card.url:
                href = attributes.get("href") or ""
                try:
                    parts = urlsplit(urljoin(_DAWN_SECTION_URL, href))
                    url = (
                        parts._replace(query="", fragment="").geturl()
                        if _DAWN_STORY_PATH.fullmatch(parts.path)
                        else ""
                    )
                except ValueError:
                    url = ""
                if len(url) <= 2048 and _publisher_domain(url) == "dawn.com":
                    self._card.url = url
                    scope = "title"
            elif "story__excerpt" in classes:
                scope = "excerpt"
            elif tag == "time" and not self._card.published_at:
                self._card.published_at = _parse_iso_or_rss_date(attributes.get("datetime") or "")
        self._scopes.append((tag, scope))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._scopes) - 1, -1, -1):
            if self._scopes[index][0] != tag:
                continue
            closed = self._scopes[index:]
            del self._scopes[index:]
            if any(scope == "card" for _, scope in closed) and self._card is not None:
                card, self._card = self._card, None
                title = " ".join("".join(card.title).replace("\u00ad", "").split())
                if title and card.url:
                    excerpt = " ".join("".join(card.excerpt).replace("\u00ad", "").split())
                    self.articles.append(
                        NewsCoverageArticle(
                            title=title[:500],
                            source_name="Dawn",
                            url=card.url,
                            description=excerpt[:1000] or None,
                            published_at=card.published_at,
                        )
                    )
            break

    def handle_data(self, data: str) -> None:
        if self._card is None:
            return
        for _, scope in reversed(self._scopes):
            if scope in {"skip", "card"}:
                return
            if scope == "title":
                self._card.title.append(data)
                return
            if scope == "excerpt":
                self._card.excerpt.append(data)
                return


class _RssHtmlTextExtractor(HTMLParser):
    """Extract clean article paragraphs from RSS HTML while skipping embedded widget scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._scopes: list[tuple[str, bool]] = []
        self._current_block: list[str] = []
        self._paragraphs: list[str] = []

    def _flush_block(self) -> None:
        if not self._current_block:
            return
        text = " ".join(unescape("".join(self._current_block)).replace("\u00ad", "").split())
        self._current_block = []
        if not text or _RSS_BOILERPLATE_LINE.match(text):
            return
        if not self._paragraphs or self._paragraphs[-1] != text:
            self._paragraphs.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower == "br":
            if self._skip_depth == 0:
                self._flush_block()
            return
        if lower in _RSS_VOID_TAGS:
            return
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs if k}
        classes = set(attr_map.get("class", "").lower().split())
        skipped = lower in _RSS_SKIP_TAGS or bool(classes & _RSS_BOILERPLATE_CLASSES)
        self._scopes.append((lower, skipped))
        if skipped:
            self._skip_depth += 1
            return
        if self._skip_depth == 0 and lower in _RSS_BLOCK_TAGS:
            self._flush_block()

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _RSS_VOID_TAGS:
            return
        if self._skip_depth == 0 and lower in _RSS_BLOCK_TAGS:
            self._flush_block()
        for index in range(len(self._scopes) - 1, -1, -1):
            if self._scopes[index][0] == lower:
                closed = self._scopes[index:]
                self._skip_depth -= sum(skipped for _, skipped in closed)
                del self._scopes[index:]
                break

    def handle_data(self, data: str) -> None:
        if data and self._skip_depth == 0:
            self._current_block.append(data)

    def close(self) -> None:
        self._flush_block()
        super().close()

    def text(self) -> str:
        return "\n\n".join(self._paragraphs)


def _extract_rss_html_text(raw_html: str) -> str:
    if not raw_html or not raw_html.strip():
        return ""
    extractor = _RssHtmlTextExtractor()
    extractor.feed(raw_html)
    extractor.close()
    return extractor.text()


def _parse_feed_entries(
    payload: bytes, domain: str
) -> list[tuple[NewsCoverageArticle, str | None]]:
    if b"\x00" in payload or _XML_DECLARATION.search(payload):
        return []
    allowed_domains = _FEED_DOMAIN_ALIASES.get(domain, {domain})
    root = parse_external_xml(payload)
    entries: list[tuple[NewsCoverageArticle, str | None]] = []

    if root.tag.rsplit("}", 1)[-1] == "urlset":
        for url_el in root:
            if url_el.tag.rsplit("}", 1)[-1] != "url":
                continue
            loc = ""
            lastmod = ""
            news_title = ""
            pub_date = ""
            for child in url_el:
                local = child.tag.rsplit("}", 1)[-1]
                if local == "loc":
                    loc = (child.text or "").strip().partition("#")[0]
                elif local == "lastmod":
                    lastmod = (child.text or "").strip()
                elif local == "news":
                    for news_child in child:
                        news_local = news_child.tag.rsplit("}", 1)[-1]
                        if news_local == "title":
                            news_title = " ".join((news_child.text or "").split())
                        elif news_local == "publication_date":
                            pub_date = (news_child.text or "").strip()
            if not news_title or len(loc) > 2048 or _publisher_domain(loc) not in allowed_domains:
                continue
            entries.append(
                (
                    NewsCoverageArticle(
                        title=news_title[:500],
                        source_name=_PUBLISHERS[domain],
                        url=loc,
                        description=None,
                        published_at=_parse_iso_or_rss_date(pub_date or lastmod),
                    ),
                    None,
                )
            )
            if len(entries) >= 100:
                break
        return entries

    for item in root.findall("./channel/item")[:40]:
        url = (item.findtext("link") or "").strip().partition("#")[0]
        title = " ".join((item.findtext("title") or "").split())
        if not title or len(url) > 2048 or _publisher_domain(url) not in allowed_domains:
            continue
        desc_text = _extract_rss_html_text(item.findtext("description") or "")
        enc_text = _extract_rss_html_text(item.findtext(_CONTENT_ENCODED_TAG) or "")
        cleaned_body = enc_text if len(enc_text) > len(desc_text) else desc_text
        raw_author = " ".join((item.findtext("author") or "").split())
        author = (
            raw_author[:255]
            if raw_author and not raw_author.lower().startswith("none@none.com")
            else None
        )
        description = " ".join(cleaned_body.split())[:1000] or None
        full_body = cleaned_body[:20000] if len(cleaned_body) >= 100 else None
        entries.append(
            (
                NewsCoverageArticle(
                    title=title[:500],
                    source_name=_PUBLISHERS[domain],
                    author=author,
                    url=url,
                    description=description,
                    published_at=_parse_iso_or_rss_date(item.findtext("pubDate") or ""),
                ),
                full_body,
            )
        )
    return entries


def _rss_articles(payload: bytes, domain: str) -> list[NewsCoverageArticle]:
    return [article for article, _ in _parse_feed_entries(payload, domain)]


def _google_site_rss_articles(payload: bytes, domain: str) -> list[NewsCoverageArticle]:
    """Parse site-scoped Google News RSS leads when direct publisher XML feeds fail."""
    if b"\x00" in payload or _XML_DECLARATION.search(payload):
        return []
    publisher_name = _PUBLISHERS.get(domain, domain)
    allowed_domains = _FEED_DOMAIN_ALIASES.get(domain, {domain})
    root = parse_external_xml(payload)
    articles: list[NewsCoverageArticle] = []
    for item in root.findall("./channel/item")[:40]:
        url = (item.findtext("link") or "").strip().partition("#")[0]
        title = " ".join((item.findtext("title") or "").split())
        if not title or not url or len(url) > 2048:
            continue
        source_el = item.find("source")
        src_text = (source_el.text or "").strip() if source_el is not None else ""
        src_url = (source_el.attrib.get("url") or "").strip() if source_el is not None else ""
        src_host = (_is_readable_article_url(src_url) or "") if src_url else ""
        matches_domain = (
            (_publisher_domain(url) in allowed_domains)
            or (src_host in allowed_domains)
            or (publisher_name.casefold() in src_text.casefold())
        )
        if not matches_domain:
            continue
        for suffix in (f" - {src_text}", f" - {publisher_name}"):
            if suffix != " - " and title.endswith(suffix):
                title = title[: -len(suffix)].strip()
                break
        if not title:
            continue
        cleaned_desc = " ".join(_extract_rss_html_text(item.findtext("description") or "").split())
        articles.append(
            NewsCoverageArticle(
                title=title[:500],
                source_name=publisher_name,
                url=url,
                description=cleaned_desc[:1000] or None,
                published_at=_parse_iso_or_rss_date(item.findtext("pubDate") or ""),
            )
        )
    return articles


class PublisherNewsScraper:
    """Fetch a small number of public stories for each claim verification request."""

    def __init__(
        self,
        *,
        timeout_seconds: float,
        client_factory: Callable[[], httpx.Client] | None = None,
        article_fetcher: UrlFetcherService | None = None,
        sentence_embedder: object | None = None,
    ) -> None:
        self._timeout = min(timeout_seconds, 5.0)
        self._client_factory = client_factory
        self._articles = article_fetcher or UrlFetcherService(
            timeout_seconds=min(self._timeout, 3.0),
            max_images_to_inspect=0,
        )
        self._sentence_embedder = sentence_embedder
        self._lock = Lock()
        self._feed_cache: dict[str, tuple[float, list[NewsCoverageArticle]]] = {}
        self._feed_bodies: dict[str, tuple[float, str]] = {}
        self._site_lead_cache: dict[tuple[str, str], tuple[float, list[NewsCoverageArticle]]] = {}
        self._robots_cache: dict[str, tuple[float, RobotFileParser | None]] = {}

    def _store_feed_body(self, url: str, body: str) -> None:
        key = news_story_key(url)
        now = time.monotonic()
        with self._lock:
            self._feed_bodies[key] = (now + 300.0, body)
            if len(self._feed_bodies) > 500:
                expired = [k for k, (exp, _) in self._feed_bodies.items() if exp <= now]
                for k in expired:
                    self._feed_bodies.pop(k, None)
                while len(self._feed_bodies) > 500:
                    oldest_key = next(iter(self._feed_bodies))
                    self._feed_bodies.pop(oldest_key, None)

    def _get_feed_body(self, url: str) -> str | None:
        key = news_story_key(url)
        now = time.monotonic()
        with self._lock:
            cached = self._feed_bodies.get(key)
            if not cached:
                return None
            if cached[0] <= now:
                self._feed_bodies.pop(key, None)
                return None
            return cached[1]

    def _get_bytes(self, url: str, max_bytes: int) -> tuple[int, bytes]:
        with (
            self._client_factory()
            if self._client_factory
            else httpx.Client(
                timeout=self._timeout,
                trust_env=False,
                transport=PublicHTTPTransport(
                    timeout_seconds=self._timeout, max_body_bytes=max_bytes
                ),
            )
        ) as client:
            with client.stream(
                "GET", url, headers={"User-Agent": _USER_AGENT}, follow_redirects=False
            ) as response:
                if response.status_code != 200:
                    return response.status_code, b""
                payload = bytearray()
                for chunk in response.iter_bytes(chunk_size=8192):
                    if len(payload) + len(chunk) > max_bytes:
                        return 413, b""
                    payload.extend(chunk)
                return 200, bytes(payload)

    def _fetch_listing(
        self, feed_url: str, domain: str
    ) -> list[tuple[NewsCoverageArticle, str | None]]:
        try:
            if feed_url == _DAWN_SECTION_URL:
                robots = self._robots(feed_url)
                if robots is None or not robots.can_fetch(_USER_AGENT, feed_url):
                    return []
            status, payload = self._get_bytes(feed_url, max_bytes=_FEED_MAX_BYTES)
            if status != 200:
                return []
            if feed_url == _DAWN_SECTION_URL:
                parser = _DawnSectionParser()
                parser.feed(clean_external_text(payload.decode("utf-8-sig", errors="replace")))
                parser.close()
                return [(article, None) for article in parser.articles]
            return _parse_feed_entries(payload, domain)
        except (httpx.HTTPError, ET.ParseError, ValueError):
            return []

    def _feed_articles(self, domain: str) -> list[NewsCoverageArticle]:
        with self._lock:
            cached = self._feed_cache.get(domain)
        if cached and cached[0] > time.monotonic():
            return cached[1]

        listing_urls = _PUBLISHER_LISTINGS[domain]
        if len(listing_urls) == 1:
            feed_batches = [self._fetch_listing(listing_urls[0], domain)]
        else:
            with ThreadPoolExecutor(max_workers=len(listing_urls)) as pool:
                feed_batches = list(
                    pool.map(lambda url: self._fetch_listing(url, domain), listing_urls)
                )

        merged: dict[str, NewsCoverageArticle] = {}
        for batch in feed_batches:
            for article, full_body in batch:
                key = news_story_key(article.url)
                if key not in merged:
                    merged[key] = article
                if full_body:
                    self._store_feed_body(article.url, full_body)
        articles = list(merged.values())

        if domain in {"aljazeera.com", "dawn.com"} and not articles:
            try:
                fallback_url = (
                    f"{_GOOGLE_SITE_RSS_ENDPOINT}?q=site:{domain}&hl=en-US&gl=US&ceid=US:en"
                )
                fb_status, fb_payload = self._get_bytes(fallback_url, max_bytes=_FEED_MAX_BYTES)
                if fb_status == 200:
                    articles = _google_site_rss_articles(fb_payload, domain)
            except (httpx.HTTPError, ET.ParseError, ValueError):
                articles = []
        with self._lock:
            self._feed_cache[domain] = (time.monotonic() + (300 if articles else 60), articles)
        return articles

    def discover_site_leads(
        self, domain: str, claims: Sequence[str], *, limit: int = 3
    ) -> list[NewsCoverageArticle]:
        """Discover claim-targeted publisher leads via site-scoped public RSS search."""
        if not claims:
            return []
        raw_terms = extract_surface_query_tokens(claims[0], max_terms=5)
        q_set = set(tokenize_terms(" ".join(raw_terms)))
        if len(q_set) < 2:
            raw_terms = list(dict.fromkeys(tokenize_terms(claims[0])))[:5]
            q_set = set(raw_terms)
        if len(q_set) < 2:
            return []
        query = " ".join(raw_terms)
        cache_key = (domain, query)
        with self._lock:
            cached = self._site_lead_cache.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return list(cached[1])[:limit]

        leads: list[NewsCoverageArticle] = []
        try:
            search_url = (
                f"{_GOOGLE_SITE_RSS_ENDPOINT}"
                f"?q=site:{domain}+{quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
            )
            status, payload = self._get_bytes(search_url, max_bytes=1024 * 1024)
            if status == 200:
                parsed = _google_site_rss_articles(payload, domain)
                scored_leads: list[tuple[int, float, NewsCoverageArticle]] = []
                docs = [f"{art.title} {art.description or ''}" for art in parsed]
                bm25 = compute_bm25_scores(sorted(q_set), docs) if docs else []
                for idx, art in enumerate(parsed):
                    overlap = len(q_set & set(tokenize_terms(docs[idx])))
                    if overlap >= min(2, len(q_set)):
                        scored_leads.append((overlap, bm25[idx], art))
                scored_leads.sort(key=lambda row: (row[0], row[1]), reverse=True)
                leads = [row[2] for row in scored_leads[:limit]]
        except (httpx.HTTPError, ET.ParseError, ValueError):
            leads = []

        with self._lock:
            self._site_lead_cache[cache_key] = (
                time.monotonic() + (300 if leads else 60),
                leads,
            )
        return list(leads)

    def discover_aljazeera_leads(
        self, claims: Sequence[str], *, limit: int = 3
    ) -> list[NewsCoverageArticle]:
        """Discover claim-targeted Al Jazeera leads via site-scoped public RSS search."""
        return self.discover_site_leads("aljazeera.com", claims, limit=limit)

    def discover_dawn_leads(
        self, claims: Sequence[str], *, limit: int = 3
    ) -> list[NewsCoverageArticle]:
        """Discover claim-targeted Dawn leads via site-scoped public RSS search."""
        return self.discover_site_leads("dawn.com", claims, limit=limit)

    def discover(self, claims: Sequence[str]) -> list[NewsCoverageArticle]:
        """Select topical results from first-party listings and publisher leads."""
        with ThreadPoolExecutor(max_workers=min(10, len(_PUBLISHER_LISTINGS) + 2)) as pool:
            feed_future = pool.map(self._feed_articles, _PUBLISHER_LISTINGS)
            aj_future = (
                pool.submit(self.discover_site_leads, "aljazeera.com", claims, limit=3)
                if claims
                else None
            )
            dawn_future = (
                pool.submit(self.discover_site_leads, "dawn.com", claims, limit=3)
                if claims
                else None
            )
            articles = [article for feed in feed_future for article in feed]
            site_leads = [
                *(aj_future.result() if aj_future is not None else ()),
                *(dawn_future.result() if dawn_future is not None else ()),
            ]
        if claims and site_leads:
            seen_urls = {news_story_key(art.url) for art in articles}
            seen_heads = {hk for art in articles if (hk := _headline_key(art))}
            for lead in site_leads:
                ukey = news_story_key(lead.url)
                hkey = _headline_key(lead)
                if ukey not in seen_urls and (hkey is None or hkey not in seen_heads):
                    articles.append(lead)
                    seen_urls.add(ukey)
                    if hkey:
                        seen_heads.add(hkey)
        short_docs = [f"{article.title} {article.description or ''}" for article in articles]
        full_docs = [
            f"{article.title} "
            f"{(self._get_feed_body(article.url) or article.description or '')[:6000]}"
            for article in articles
        ]
        scores = [0.0] * len(articles)
        for claim in claims:
            query = set(tokenize_terms(claim))
            if not query:
                continue
            sorted_query = sorted(query)
            short_bm25 = compute_bm25_scores(sorted_query, short_docs)
            full_bm25 = compute_bm25_scores(sorted_query, full_docs)
            min_overlap = min(2, len(query))
            for index in range(len(articles)):
                short_overlap = len(query.intersection(tokenize_terms(short_docs[index])))
                if short_overlap >= min_overlap and short_overlap / len(query) >= 0.30:
                    scores[index] = max(scores[index], short_bm25[index])
                full_overlap = len(query.intersection(tokenize_terms(full_docs[index])))
                if (full_overlap >= min_overlap and full_overlap / len(query) >= 0.30) or (
                    len(query) >= 10 and full_overlap >= 4 and full_overlap / len(query) >= 0.22
                ):
                    scores[index] = max(scores[index], full_bm25[index])
        ranked = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
        return [articles[index] for index in ranked[:5] if scores[index] > 0]

    def _robots(self, url: str) -> RobotFileParser | None:
        origin = f"https://{urlsplit(url).hostname}"
        with self._lock:
            cached = self._robots_cache.get(origin)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        robots = None
        try:
            status, payload = self._get_bytes(f"{origin}/robots.txt", max_bytes=256 * 1024)
            if status in (200, 404, 410):
                robots = RobotFileParser()
                robots.parse(payload.decode("utf-8-sig", errors="replace").splitlines())
        except httpx.HTTPError:
            pass
        with self._lock:
            self._robots_cache[origin] = (time.monotonic() + (600 if robots else 60), robots)
        return robots

    def _rank_chunks(self, claims: Sequence[str], chunks: Sequence[str]) -> list[int]:
        """Rank extracted article chunks with BM25 blended with local BERT similarity."""
        ranked_bm25 = [
            compute_bm25_scores(sorted(set(tokenize_terms(claim))), chunks) for claim in claims
        ]
        per_claim_norm = [
            [score / (score + 2.0) if score > 0.0 else 0.0 for score in row] for row in ranked_bm25
        ]

        sim_matrix: np.ndarray | None = None
        embed_fn = getattr(self._sentence_embedder, "embed_texts", None)
        is_avail = getattr(self._sentence_embedder, "is_available", None)
        if callable(embed_fn) and (not callable(is_avail) or is_avail()):
            try:
                raw_vectors = np.asarray(embed_fn([*claims, *chunks]), dtype=np.float64)
                if raw_vectors.ndim == 2 and len(raw_vectors) == len(claims) + len(chunks):
                    if (
                        getattr(self._sentence_embedder, "embedding_centering", False)
                        and len(raw_vectors) >= 3
                    ):
                        raw_vectors = raw_vectors - raw_vectors.mean(axis=0, keepdims=True)
                    norms = np.linalg.norm(raw_vectors, axis=1, keepdims=True)
                    raw_vectors = raw_vectors / np.maximum(norms, 1e-12)
                    claim_vecs = raw_vectors[: len(claims)]
                    chunk_vecs = raw_vectors[len(claims) :]
                    sim_matrix = np.clip(claim_vecs @ chunk_vecs.T, 0.0, 1.0)
            except ModelChecksumError:
                raise
            except Exception as exc:
                logger.warning(
                    "Article chunk BERT scoring failed cleanly; using BM25.",
                    extra={"error_type": type(exc).__name__},
                )

        indices = list(range(len(chunks)))
        claim_scores: list[list[float]] = []
        for c_idx, bm25_row in enumerate(per_claim_norm):
            if sim_matrix is not None:
                claim_scores.append(
                    [
                        (0.55 * bm25_row[idx]) + (0.45 * float(sim_matrix[c_idx, idx]))
                        for idx in indices
                    ]
                )
            else:
                claim_scores.append(bm25_row)

        top_per_claim = [max(indices, key=scores.__getitem__) for scores in claim_scores]
        by_relevance = sorted(
            indices, key=lambda idx: max(row[idx] for row in claim_scores), reverse=True
        )
        return list(dict.fromkeys([by_relevance[0], *top_per_claim, *by_relevance]))[:6]

    def _scrape(
        self, article: NewsCoverageArticle, claims: Sequence[str]
    ) -> tuple[NewsCoverageArticle, tuple[str, ...]]:
        domain = _is_readable_article_url(article.url)
        if domain is None:
            return article, ()

        def allowed(url: str) -> bool:
            if _is_readable_article_url(url) != domain:
                return False
            rules = self._robots(url)
            return rules is not None and rules.can_fetch(_USER_AGENT, url)

        page = None
        if allowed(article.url):
            try:
                page = self._articles.fetch(article.url, url_allowed=allowed)
            except (AppError, httpx.HTTPError, ValueError):
                page = None

        body_text = page.article_body if (page and page.article_body) else None
        using_feed_fallback = False
        if not body_text or len(body_text) < 100:
            feed_body = self._get_feed_body(article.url)
            if not feed_body or len(feed_body) < 100:
                return article, ()
            body_text = feed_body
            using_feed_fallback = True

        chunks = chunk_extract_passages(
            body_text, max_chars=520, max_chunks=24, overlap_sentences=1
        )
        if not chunks:
            return article, ()
        selected = self._rank_chunks(claims, chunks)
        passages = tuple(chunks[index][:1000] for index in selected)
        resolved_source = _PUBLISHERS.get(domain) or article.source_name or domain
        if using_feed_fallback or page is None:
            return article.model_copy(
                update={
                    "source_name": resolved_source[:255],
                    "description": passages[0],
                }
            ), passages
        return article.model_copy(
            update={
                "url": page.final_url[:2048],
                "title": page.page_title or article.title,
                "source_name": resolved_source[:255],
                "author": (page.author or article.author or "")[:255] or None,
                "published_at": (page.published_at or article.published_at or "")[:64] or None,
                "description": passages[0],
            }
        ), passages

    def enrich(
        self,
        result: NewsVerificationSourceResult,
        discovered: Sequence[NewsCoverageArticle],
        claims: Sequence[str],
        source_url: str | None,
    ) -> tuple[NewsVerificationSourceResult, dict[str, str], dict[str, tuple[str, ...]]]:
        """Merge direct publisher discovery with search and enrich up to four stories."""
        if not claims:
            return result, {}, {}
        excluded = news_story_key(source_url) if source_url else None
        distinct: dict[str, NewsCoverageArticle] = {}
        discovered_keys = {news_story_key(article.url) for article in discovered}
        for article in (*discovered[:4], *result.articles):
            key = news_story_key(article.url)
            if key != excluded:
                distinct.setdefault(key, article)
        candidates = list(distinct.values())
        direct: list[NewsCoverageArticle] = []
        selected_keys: set[str] = set()
        domain_counts: dict[str, int] = {}
        # Prioritize curated publisher domains first, then general public HTTPS article URLs.
        prioritized = sorted(
            candidates,
            key=lambda art: 0 if _publisher_domain(art.url) else 1,
        )
        for article in prioritized:
            domain = _is_readable_article_url(article.url)
            if domain and domain_counts.get(domain, 0) == 0:
                direct.append(article)
                selected_keys.add(news_story_key(article.url))
                domain_counts[domain] = 1
            if len(direct) == 4:
                break
        if len(direct) < 4:
            for article in prioritized:
                key = news_story_key(article.url)
                domain = _is_readable_article_url(article.url)
                if domain and key not in selected_keys and domain_counts.get(domain, 0) < 2:
                    direct.append(article)
                    selected_keys.add(key)
                    domain_counts[domain] = domain_counts.get(domain, 0) + 1
                if len(direct) == 4:
                    break
        with ThreadPoolExecutor(max_workers=4) as pool:
            scraped = dict(
                zip(
                    (article.url for article in direct),
                    pool.map(lambda article: self._scrape(article, claims), direct),
                    strict=True,
                )
            )
        enriched: dict[str, tuple[NewsCoverageArticle, tuple[str, ...], str | None]] = {}
        direct_headlines = {
            headline
            for article in (*discovered[:4], *result.articles)
            if _is_readable_article_url(article.url)
            if (headline := _headline_key(article))
        }
        for article in candidates:
            updated, passages = scraped.get(article.url, (article, ()))
            if (
                urlsplit(article.url).hostname == "news.google.com"
                and _headline_key(article) in direct_headlines
            ):
                continue
            key = news_story_key(updated.url)
            if key != excluded and (key not in enriched or passages and not enriched[key][1]):
                label = "Publisher article" if passages else None
                if label is None and news_story_key(article.url) in discovered_keys:
                    if updated.source_name == "Al Jazeera":
                        label = "Al Jazeera lead"
                    elif updated.source_name == "Dawn":
                        label = "Dawn lead"
                    else:
                        label = "Publisher RSS"
                enriched[key] = (updated, passages, label)
        selected = sorted(enriched.values(), key=lambda row: not row[1])[:6]
        if not selected:
            return result.model_copy(update={"articles": []}), {}, {}
        bodies = sum(bool(passages) for _, passages, _ in selected)
        updated_result = result.model_copy(
            update={
                "status": "available",
                "status_reason": (
                    f"Retrieved {len(selected)} news result(s), including "
                    f"{bodies} with extracted article text."
                ),
                "provider": result.provider if result.articles else "publisher_rss",
                "total_results": max(result.total_results, len(enriched)),
                "articles": [article for article, _, _ in selected],
            }
        )
        labels = {article.url: label for article, _, label in selected if label}
        page_passages = {article.url: passages for article, passages, _ in selected if passages}
        return updated_result, labels, page_passages
