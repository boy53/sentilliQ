"""Publisher extraction through the normal claim verification pipeline."""

import httpx
from app.services.news_scraper import PublisherNewsScraper
from app.services.url_fetcher import UrlFetcherService
from app.services.verification_service import EvidenceVerificationService

from shared.contracts.verification import NewsCoverageArticle, NewsVerificationSourceResult


def test_publisher_news_is_ranked_and_cited_when_search_is_unavailable() -> None:
    claim = "Geneva transport authorities denied that commuter bridges collapsed overnight."
    passage = (
        "Geneva transport authorities denied that commuter bridges collapsed overnight. "
        "Inspectors confirmed that all central railway crossings were open on Monday."
    )
    guardian_url = "https://www.theguardian.com/world/geneva-bridges"
    visited: list[str] = []
    include_google_alias = False

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(str(request.url))
        if request.url.host == "news.google.com" and include_google_alias:
            return httpx.Response(
                200,
                text="""<rss><channel><item>
                <title>Geneva denies commuter bridges collapsed - The Guardian</title>
                <link>https://news.google.com/rss/articles/opaque</link>
                <source>The Guardian</source>
                </item></channel></rss>""",
            )
        if request.url.path == "/world/rss":
            return httpx.Response(
                200,
                text=f"""<rss><channel>
                <item><title>Geneva denies commuter bridges collapsed</title>
                <link>{guardian_url}?utm_source=rss</link></item>
                <item><title>A film festival opened in Sydney</title>
                <link>https://www.theguardian.com/film/sydney</link></item>
                <item><title>Update on Geneva commuter bridges</title>
                <link>{guardian_url}</link></item>
                </channel></rss>""",
            )
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if request.url.path == "/world/geneva-bridges" and request.url.query:
            return httpx.Response(302, headers={"Location": guardian_url})
        if str(request.url) == guardian_url:
            return httpx.Response(
                200,
                html=f"""<html><head>
                <title>Site name</title>
                <meta property="og:title" content="Geneva denies commuter bridges collapsed">
                <meta name="author" content="Editor Name">
                <meta property="article:published_time" content="2026-12-06T08:00:00Z">
                </head><body><main>
                <p>Welcome to our regional news portal. Keep reading for more stories.</p>
                <div class="article-body-commercial-selector">
                <p>{passage}</p><p>{passage}</p>
                <div class="related-articles"><p>Subscribe to our weekly newsletter.</p></div>
                </div></main></body></html>""",
            )
        return httpx.Response(503)

    transport = httpx.MockTransport(handler)

    def client() -> httpx.Client:
        return httpx.Client(transport=transport)

    def resolve_public(*_args: object) -> list[tuple[object, ...]]:
        return [(0, 0, 0, "", ("93.184.216.34", 443))]

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=client,
        article_fetcher=UrlFetcherService(
            max_images_to_inspect=0, client_factory=client, resolver=resolve_public
        ),
    )
    verification = EvidenceVerificationService(
        enable_claimbuster=False,
        enable_google_fact_check=False,
        enable_newsapi=False,
        enable_open_news_rag=True,
        client_factory=client,
        publisher_scraper=scraper,
    )
    result = verification.verify(text=claim, include_title_as_claim=False)

    assert result.news_coverage.provider == "publisher_rss"
    assert len(result.news_coverage.articles) == 1
    story = result.news_coverage.articles[0]
    assert story.author == "Editor Name"
    assert story.published_at == "2026-12-06T08:00:00Z"
    assert story.description == passage
    assert story.url == guardian_url
    assert any(
        evidence.url == guardian_url
        and evidence.provider == "Publisher article"
        and evidence.snippet == passage
        for evidence in result.evidence_passages
    )
    assert all("/film/sydney" not in url for url in visited)

    include_google_alias = True
    combined = verification.verify(text=claim, include_title_as_claim=False, skip_cache=True)
    assert [article.url for article in combined.news_coverage.articles] == [guardian_url]

    own_article = verification.verify(
        text=claim, source_url=f"{guardian_url}?fbclid=tracked", include_title_as_claim=False
    )
    assert own_article.news_coverage.articles == []


def test_publisher_reader_keeps_sections_for_distinct_claims() -> None:
    url = "https://www.theguardian.com/world/local-updates"
    bridge = "Zurich inspectors reopened the downtown bridge after engineers completed inspections."
    clinic = "Geneva health officials opened a pediatric clinic in Plainpalais."
    context = (
        "Officials released the report on Monday and said the schedule was based on "
        "independent estimates published as part of the city's quarterly planning review. "
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        return httpx.Response(
            200,
            html=(f"<article><p>{bridge}</p><p>{context * 5}</p><p>{clinic}</p></article>"),
        )

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler))

    def public_address(*_args: object) -> list[tuple[object, ...]]:
        return [(0, 0, 0, "", ("93.184.216.34", 443))]

    article = NewsCoverageArticle(title="Regional updates", url=url)
    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=client,
        article_fetcher=UrlFetcherService(
            max_images_to_inspect=0, client_factory=client, resolver=public_address
        ),
    )
    _, labels, excerpts = scraper.enrich(
        NewsVerificationSourceResult(status="available", articles=[article]),
        (),
        [bridge, clinic],
        None,
    )
    assert labels[url] == "Publisher article"
    assert any(bridge in passage for passage in excerpts[url])
    assert any(clinic in passage for passage in excerpts[url])


def test_general_public_news_domain_reading_and_bert_chunk_ranking() -> None:
    bbc_url = "https://www.bbc.com/news/world-europe-123456"
    opaque_url = "https://news.google.com/rss/articles/opaque-token"
    target_claim = "The World Health Organization ended the COVID-19 emergency phase in May 2023."
    relevant_para = (
        "In May 2023, WHO leadership officially declared that COVID-19 no longer constituted "
        "a public health emergency of international concern after more than three years."
    )
    filler_para = "Background travel advisories were periodically updated across regional airports."

    class _FakeBertEmbedder:
        embedding_centering = False
        semantic_floor = 0.42

        def is_available(self) -> bool:
            return True

        def embed_texts(self, texts: list[str]) -> list[list[float]]:
            vectors = []
            for item in texts:
                low = item.lower()
                if "who" in low or "world health" in low or "may 2023" in low:
                    vectors.append([1.0, 0.0])
                else:
                    vectors.append([0.0, 1.0])
            return vectors

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if str(request.url) == bbc_url:
            return httpx.Response(
                200,
                html=(
                    "<html><head><title>WHO emergency announcement</title></head>"
                    f"<body><article><p>{filler_para}</p><p>{relevant_para}</p>"
                    "</article></body></html>"
                ),
            )
        return httpx.Response(404)

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler))

    def public_address(*_args: object) -> list[tuple[object, ...]]:
        return [(0, 0, 0, "", ("93.184.216.34", 443))]

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=client,
        article_fetcher=UrlFetcherService(
            max_images_to_inspect=0, client_factory=client, resolver=public_address
        ),
        sentence_embedder=_FakeBertEmbedder(),
    )
    res, labels, excerpts = scraper.enrich(
        NewsVerificationSourceResult(
            status="available",
            articles=[
                NewsCoverageArticle(title="Opaque item", url=opaque_url),
                NewsCoverageArticle(title="WHO declaration", url=bbc_url, source_name="BBC"),
            ],
        ),
        (),
        [target_claim],
        None,
    )
    assert labels[bbc_url] == "Publisher article"
    assert any("May 2023" in chunk for chunk in excerpts[bbc_url])
    assert any(art.url == bbc_url and "May 2023" in (art.description or "") for art in res.articles)


def test_aljazeera_fallback_and_targeted_lead_discovery() -> None:
    """Direct 502 on Al Jazeera falls back cleanly to public site-scoped RSS + BBC alias."""
    claim = "United Nations security envoys met in Doha to discuss Red Sea shipping routes."

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "aljazeera.com/xml/rss/all.xml" in url:
            return httpx.Response(502, text="Upstream reset")
        if "feeds.bbci.co.uk" in url:
            return httpx.Response(
                200,
                text=(
                    "<rss><channel><item>"
                    "<title>UN envoys discuss Red Sea shipping corridors in Doha</title>"
                    "<link>https://www.bbc.com/news/world-middle-east-999</link>"
                    "</item></channel></rss>"
                ),
            )
        if "news.google.com/rss/search" in url and "site:aljazeera.com" in url:
            return httpx.Response(
                200,
                text=(
                    "<rss><channel>"
                    "<item>"
                    "<title>UN envoys open Red Sea shipping talks in Doha - Al Jazeera</title>"
                    "<link>https://news.google.com/rss/articles/aj-doha-lead</link>"
                    "<pubDate>Sun, 06 Dec 2026 12:00:00 GMT</pubDate>"
                    '<source url="https://www.aljazeera.com">Al Jazeera</source>'
                    "<description>&lt;p&gt;Al Jazeera lead on Doha shipping talks.&lt;/p&gt;"
                    "</description>"
                    "</item>"
                    "<item>"
                    "<title>Unrelated tabloid story about Doha - Other Outlet</title>"
                    "<link>https://other.example/tabloid</link>"
                    '<source url="https://other.example">Other Outlet</source>'
                    "</item>"
                    "</channel></rss>"
                ),
            )
        return httpx.Response(404)

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler))

    scraper = PublisherNewsScraper(timeout_seconds=2, client_factory=client)
    bbc_items = scraper._feed_articles("bbc.co.uk")
    assert len(bbc_items) == 1
    assert bbc_items[0].url == "https://www.bbc.com/news/world-middle-east-999"

    discovered = scraper.discover([claim])
    aj_leads = [a for a in discovered if a.source_name == "Al Jazeera"]
    assert len(aj_leads) == 1
    assert aj_leads[0].title == "UN envoys open Red Sea shipping talks in Doha"
    assert "Doha shipping talks" in (aj_leads[0].description or "")

    enriched, labels, _ = scraper.enrich(
        NewsVerificationSourceResult(status="available", articles=[]),
        discovered,
        [claim],
        None,
    )
    assert any(a.source_name == "Al Jazeera" for a in enriched.articles)
    assert labels["https://news.google.com/rss/articles/aj-doha-lead"] == "Al Jazeera lead"


def test_dawn_pakistan_rss_deep_body_matching_and_story_content_scraping() -> None:
    dawn_url = (
        "https://www.dawn.com/news/2049896/"
        "govt-cuts-diesel-price-by-rs4-per-litre-keeps-petrol-price-unchanged"
    )
    deep_claim = (
        "OGRA confirmed that monthly high-speed diesel reserves in Karachi depots "
        "remained sufficient for twenty-eight days of national consumption."
    )
    lead_filler = (
        "ISLAMABAD: Federal finance officials reviewed fortnightly petroleum pricing "
        "benchmarks with energy regulators on Tuesday evening. "
    ) * 12

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://www.dawn.com/feeds/pakistan":
            return httpx.Response(
                200,
                text=f"""<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
                <channel><item>
                <title>Govt cuts diesel price by Rs4 per litre, keeps petrol price unchanged</title>
                <link>{dawn_url}</link>
                <pubDate>Tue, 08 Dec 2026 22:26:14 +0500</pubDate>
                <author>none@none.com ()</author>
                <description><![CDATA[<div class="raw-html-embed-wrapper">
                <script type="text/plain" class="raw-html-source">
                <div class="fpw-root">Secret Widget Markup</div></script></div>
                <p>{lead_filler}</p><p>{deep_claim}</p>
                <p>Published in Dawn, December 8th, 2026</p>]]></description>
                <content:encoded><![CDATA[<div class="raw-html-embed-wrapper">
                <script type="text/plain" class="raw-html-source">
                <div class="fpw-root">Secret Widget Markup</div></script></div>
                <p>{lead_filler}</p><p>{deep_claim}</p>
                <p>Published in Dawn, December 8th, 2026</p>]]></content:encoded>
                </item></channel></rss>""",
            )
        if "news.google.com/rss/search" in url and "site:dawn.com" in url:
            return httpx.Response(
                200,
                text="""<rss><channel><item>
                <title>Govt cuts diesel price by Rs4 per litre,
                keeps petrol price unchanged - Dawn</title>
                <link>https://news.google.com/rss/articles/dawn-opaque-dup</link>
                <source url="https://www.dawn.com">Dawn</source>
                </item></channel></rss>""",
            )
        if url == "https://www.dawn.com/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if url == dawn_url:
            return httpx.Response(
                200,
                html=f"""<html><head>
                <title>Dawn News</title>
                <meta property="og:title"
                 content="Govt cuts diesel price by Rs4 per litre, keeps petrol price unchanged">
                <meta name="author" content="Dawn Business Desk">
                <meta property="article:published_time" content="2026-12-08T22:26:14+05:00">
                </head><body>
                <p>Navigation teaser that should not replace story content.</p>
                <div class="raw-html-embed-wrapper">
                <script type="text/plain">Widget boilerplate</script></div>
                <div class="story__content flow-root">
                <p>{lead_filler}</p><p>{deep_claim}</p>
                </div></body></html>""",
            )
        return httpx.Response(404)

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler))

    def resolve_public(*_args: object) -> list[tuple[object, ...]]:
        return [(0, 0, 0, "", ("93.184.216.34", 443))]

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=client,
        article_fetcher=UrlFetcherService(
            max_images_to_inspect=0, client_factory=client, resolver=resolve_public
        ),
    )
    verification = EvidenceVerificationService(
        enable_claimbuster=False,
        enable_google_fact_check=False,
        enable_newsapi=False,
        enable_open_news_rag=True,
        client_factory=client,
        publisher_scraper=scraper,
    )
    result = verification.verify(text=deep_claim, include_title_as_claim=False)

    assert len(result.news_coverage.articles) == 1
    story = result.news_coverage.articles[0]
    assert story.url == dawn_url
    assert story.source_name == "Dawn"
    assert story.author == "Dawn Business Desk"
    assert "Secret Widget Markup" not in (story.description or "")
    assert "Published in Dawn" not in (story.description or "")
    assert any(
        ev.url == dawn_url
        and ev.provider == "Publisher article"
        and "Karachi depots" in ev.snippet
        and "Secret Widget Markup" not in ev.snippet
        for ev in result.evidence_passages
    )


def test_dawn_news_sitemap_parsing_and_rss_priority_deduplication() -> None:
    rss_url = "https://www.dawn.com/news/2049855/parliament-resolution"
    sitemap_only_url = "https://www.dawn.com/news/2049901/ali-wazir-sentenced"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://www.dawn.com/feeds/pakistan":
            return httpx.Response(
                200,
                text=f"""<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
                <channel><item>
                <title>Joint sitting of Parliament approves KP governor rule resolution</title>
                <link>{rss_url}</link>
                <pubDate>Tue, 08 Dec 2026 17:00:00 +0500</pubDate>
                <content:encoded><![CDATA[<p>ISLAMABAD: A joint sitting of Parliament
                approved the KP resolution on Tuesday.</p>]]></content:encoded>
                </item></channel></rss>""",
            )
        if url == "https://www.dawn.com/feeds/sitemap":
            return httpx.Response(
                200,
                text=f"""<?xml version="1.0" encoding="UTF-8"?>
                <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
                        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
                  <url>
                    <loc>https://www.dawn.com/pakistan</loc>
                    <lastmod>2026-12-08</lastmod>
                  </url>
                  <url>
                    <loc>https://dawn.com/news/2049855</loc>
                    <news:news>
                      <news:publication_date>2026-12-08T17:00:00+05:00</news:publication_date>
                      <news:title>Duplicate Sitemap Title</news:title>
                    </news:news>
                  </url>
                  <url>
                    <loc>{sitemap_only_url}</loc>
                    <news:news>
                      <news:publication_date>2026-12-08T22:40:25+05:00</news:publication_date>
                      <news:title>Ali Wazir sentenced to 5 years in jail in Jamshoro case
                      </news:title>
                    </news:news>
                  </url>
                </urlset>""",
            )
        return httpx.Response(404)

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)),
    )
    items = scraper._feed_articles("dawn.com")
    assert [item.url for item in items] == [rss_url, sitemap_only_url]
    assert "ISLAMABAD: A joint sitting" in (items[0].description or "")
    assert items[1].source_name == "Dawn"
    assert items[1].published_at == "2026-12-08T17:40:25+00:00"

    matched = scraper.discover(["Ali Wazir sentenced to 5 years in jail in Jamshoro case."])
    assert any(item.url == sitemap_only_url for item in matched)


def test_dawn_pakistan_section_supplies_article_text_to_claim_verification() -> None:
    claim = "The Federal Constitutional Court will set up permanent provincial registries."
    dawn_url = "https://www.dawn.com/news/123456/provincial-court-registries"
    visited: list[str] = []

    def story(href: str, title: str, details: str = "") -> str:
        return (
            f'<article class="story"><h2 class="story__title">'
            f'<a class="story__link" href="{href}">{title}</a></h2>{details}</article>'
        )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        visited.append(url)
        if url == "https://www.dawn.com/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if url == "https://www.dawn.com/pakistan":
            card = story(
                "/news/123456/provincial-court-registries?utm_source=homepage#top",
                "Federal <strong>Constitutional Court</strong> plans expansion",
                '<div class="story__excerpt">Permanent provincial registries are planned.</div>'
                '<time datetime="2026-12-08T10:30:00+05:00"></time>',
            )
            return httpx.Response(
                200,
                html=(
                    f"<aside>{story('/news/1/sidebar', claim)}</aside><main>{card}"
                    f'<div class="bg-beige-300">{story("/news/2/branded", claim)}</div>'
                    f"{story('https://images.dawn.com/news/3', claim)}"
                    f"{story('/pakistan', claim)}"
                    f"{story('/news/123456', 'Duplicate story')}</main>"
                ),
            )
        if url == dawn_url:
            return httpx.Response(
                200,
                html=(
                    '<div class="story__content">'
                    "<p>The Federal Consti&shy;tutional Court will set up permanent provincial "
                    "registries. Officials said the new offices would hear cases in all four "
                    "provincial capitals.</p><p>Published in Dawn, December 8th, 2026</p></div>"
                ),
            )
        return httpx.Response(503)

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler))

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=client,
        article_fetcher=UrlFetcherService(
            max_images_to_inspect=0,
            client_factory=client,
            resolver=lambda *_: [(0, 0, 0, "", ("93.184.216.34", 443))],
        ),
    )
    verification = EvidenceVerificationService(
        enable_claimbuster=False,
        enable_google_fact_check=False,
        enable_newsapi=False,
        enable_open_news_rag=True,
        client_factory=client,
        publisher_scraper=scraper,
    )
    result = verification.verify(text=claim, include_title_as_claim=False)

    dawn_story_requests = [
        url
        for url in visited
        if url.startswith(("https://www.dawn.com/news/", "https://images.dawn.com/news/"))
    ]
    assert dawn_story_requests == [dawn_url]
    assert [article.url for article in result.news_coverage.articles] == [dawn_url]
    article = result.news_coverage.articles[0]
    assert article.title == "Federal Constitutional Court plans expansion"
    assert article.published_at == "2026-12-08T05:30:00+00:00"
    assert any(
        passage.publisher == "Dawn"
        and passage.url == dawn_url
        and passage.provider == "Publisher article"
        and claim in passage.snippet
        and "provincial capitals" in passage.snippet
        and "Published in Dawn" not in passage.snippet
        for passage in result.evidence_passages
    )

    same_article = verification.verify(
        text=claim,
        source_url="https://dawn.com/news/123456?utm_source=rss",
        include_title_as_claim=False,
    )
    assert not same_article.news_coverage.articles


def test_dawn_rss_full_body_fallback_when_article_page_is_blocked() -> None:
    dawn_url = "https://www.dawn.com/news/2049883/kurram-border-clashes"
    claim = (
        "Four security personnel were martyred during an exchange of fire with "
        "militants along the Pak-Afghan border in Kurram district."
    )
    body = (
        f"<p>{claim}</p>"
        "<p>Military spokespersons confirmed eleven militants were killed during the "
        "subsequent clearance operation in the border sector.</p>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://www.dawn.com/feeds/pakistan":
            return httpx.Response(
                200,
                text=f"""<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
                <channel><item>
                <title>Four soldiers martyred in Kurram border clashes: ISPR</title>
                <link>{dawn_url}</link>
                <content:encoded><![CDATA[{body}]]></content:encoded>
                </item></channel></rss>""",
            )
        if url == "https://www.dawn.com/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if url in {"https://www.dawn.com/pakistan", dawn_url}:
            return httpx.Response(403, text="Cloudflare challenge")
        return httpx.Response(404)

    def client() -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(handler))

    def public_address(*_args: object) -> list[tuple[object, ...]]:
        return [(0, 0, 0, "", ("93.184.216.34", 443))]

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=client,
        article_fetcher=UrlFetcherService(
            max_images_to_inspect=0, client_factory=client, resolver=public_address
        ),
    )
    discovered = scraper.discover([claim])
    assert any(item.url == dawn_url for item in discovered)

    enriched, labels, passages = scraper.enrich(
        NewsVerificationSourceResult(status="available", articles=[]),
        discovered,
        [claim],
        None,
    )
    assert labels[dawn_url] == "Publisher article"
    assert any("Kurram district" in p for p in passages[dawn_url])
    assert any(
        art.url == dawn_url and "Kurram district" in (art.description or "")
        for art in enriched.articles
    )


def test_dawn_site_lead_fallback_when_feeds_miss_older_story() -> None:
    claim = "Pakistan State Bank held the key policy rate steady at twelve percent."

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "news.google.com/rss/search" in url and "site:dawn.com" in url:
            return httpx.Response(
                200,
                text="""<rss><channel>
                <item>
                <title>Pakistan State Bank keeps key policy rate steady at 12pc - Dawn</title>
                <link>https://news.google.com/rss/articles/dawn-sbp-lead</link>
                <pubDate>Tue, 08 Dec 2026 11:00:00 GMT</pubDate>
                <source url="https://www.dawn.com">Dawn</source>
                <description>&lt;p&gt;Dawn lead on State Bank policy rate decision.&lt;/p&gt;
                </description>
                </item>
                <item>
                <title>Unrelated policy rate rumor - Other Outlet</title>
                <link>https://other.example/rate</link>
                <source url="https://other.example">Other Outlet</source>
                </item>
                </channel></rss>""",
            )
        if "dawn.com/feeds/" in url:
            return httpx.Response(503, text="Feed unavailable")
        return httpx.Response(404)

    scraper = PublisherNewsScraper(
        timeout_seconds=2,
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)),
    )
    discovered = scraper.discover([claim])
    dawn_leads = [a for a in discovered if a.source_name == "Dawn"]
    assert len(dawn_leads) == 1
    assert dawn_leads[0].title == "Pakistan State Bank keeps key policy rate steady at 12pc"

    enriched, labels, _ = scraper.enrich(
        NewsVerificationSourceResult(status="available", articles=[]),
        discovered,
        [claim],
        None,
    )
    assert any(a.source_name == "Dawn" for a in enriched.articles)
    assert labels["https://news.google.com/rss/articles/dawn-sbp-lead"] == "Dawn lead"
