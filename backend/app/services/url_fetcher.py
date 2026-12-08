"""SSRF-guarded URL fetching and clean HTML article text & image extraction."""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.exceptions import (
    AppError,
    PayloadTooLargeError,
    TextLengthValidationError,
    UnsupportedMediaTypeError,
)
from app.services.media_staging import verify_and_inspect_image_bytes
from app.utils.uploads import reject_null_bytes, sanitize_upload_filename
from shared.constants import ALLOWED_IMAGE_MIME_TYPES, MAX_TEXT_CHARS, MIN_TEXT_CHARS
from shared.contracts.enums import ErrorCode

_ALLOWED_URL_SCHEMES = frozenset({"http", "https"})
_ALLOWED_HTML_MIME_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_MAX_URL_LENGTH = 2048
_MAX_REDIRECTS = 5
_SKIP_TEXT_TAGS = frozenset(
    {"script", "style", "noscript", "template", "svg", "iframe", "nav", "footer", "aside"}
)
_BLOCK_TEXT_TAGS = frozenset({"p", "h1", "h2", "h3", "h4", "blockquote", "li", "figcaption"})
_VOID_HTML_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_NON_RASTER_EXTENSIONS = (".svg", ".ico", ".gif", ".bmp", ".tiff")
_IGNORED_IMAGE_HINTS = (
    "favicon",
    "sprite",
    "pixel",
    "spacer",
    "badge",
    "tracking",
    "1x1",
    "avatar",
)
_USER_AGENT = "sentilliQ-URLAnalyzer/1.0 (+https://github.com/boy53/sentilliQ)"


@dataclass(frozen=True, slots=True)
class ExtractedArticleImage:
    """Validated raster image fetched from a target webpage."""

    source_url: str
    filename: str
    mime_type: str
    data: bytes
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class FetchedUrlContent:
    """Extracted article text, metadata, and optional hero image from a fetched HTML page."""

    submitted_url: str
    final_url: str
    page_title: str | None
    content_type: str
    content_length_bytes: int
    extracted_text: str
    extracted_text_chars: int
    images_found: int
    downloaded_images: list[ExtractedArticleImage]
    image_fetch_timed_out: bool = False
    page_kind: Literal["article", "webpage"] = "webpage"


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_and_normalize_url(
    raw_url: str,
    *,
    allow_private_targets: bool = False,
    resolver: Callable[..., list[tuple[object, ...]]] | None = None,
) -> str:
    """Validate HTTP(S) URL syntax and block local/private SSRF targets."""
    reject_null_bytes(raw_url, field_name="url")
    cleaned = raw_url.strip()
    if not cleaned:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="URL must not be empty.",
        )
    if len(cleaned) > _MAX_URL_LENGTH:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message=f"URL exceeds maximum length of {_MAX_URL_LENGTH} characters.",
        )
    if any(ch.isspace() for ch in cleaned):
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="URL must not contain whitespace.",
        )

    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_URL_SCHEMES:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Only http:// and https:// URLs are supported.",
        )
    if parsed.username is not None or parsed.password is not None:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Embedded URL credentials are not permitted.",
        )

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="URL must include a valid hostname.",
        )

    if not allow_private_targets:
        if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
            raise AppError(
                error_code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                message="Private, loopback, or local network URLs are not permitted.",
            )
        try:
            literal_ip = ipaddress.ip_address(hostname)
        except ValueError:
            lookup = resolver or socket.getaddrinfo
            try:
                addr_info = lookup(hostname, parsed.port or (443 if scheme == "https" else 80))
            except OSError as exc:
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message=f"Could not resolve hostname '{hostname}'.",
                ) from exc
            resolved_ips = {
                str(entry[4][0]).split("%", 1)[0]
                for entry in addr_info
                if len(entry) >= 5 and isinstance(entry[4], tuple) and entry[4]
            }
            if not resolved_ips:
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message=f"Could not resolve hostname '{hostname}'.",
                ) from None
            for ip_text in resolved_ips:
                try:
                    ip_obj = ipaddress.ip_address(ip_text)
                except ValueError:
                    continue
                if _is_forbidden_ip(ip_obj):
                    raise AppError(
                        error_code=ErrorCode.VALIDATION_ERROR,
                        status_code=422,
                        message="Private, loopback, or local network URLs are not permitted.",
                    ) from None
        else:
            if _is_forbidden_ip(literal_ip):
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message="Private, loopback, or local network URLs are not permitted.",
                )

    return parsed._replace(fragment="").geturl()


def _parse_positive_int_attr(raw: str | None) -> int | None:
    if not raw:
        return None
    digits = raw.strip().removesuffix("px")
    if not digits.isdigit():
        return None
    return int(digits)


class _ArticleHtmlParser(HTMLParser):
    """Lightweight streaming HTML parser extracting article text, title, and raster image URLs."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self._base_url = base_url
        self._skip_depth = 0
        self._in_title = False
        self._article_depth = 0
        self._capture_depth = 0

        self.title_parts: list[str] = []
        self.og_title: str | None = None
        self.og_type: str | None = None
        self.meta_images: list[str] = []
        self.article_images: list[str] = []
        self.body_images: list[str] = []

        self._current_block: list[str] = []
        self.article_blocks: list[str] = []
        self.body_blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs if k}

        if lower == "title" and self._skip_depth == 0:
            self._in_title = True
        elif lower == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "")
            if content:
                if key in {"og:title", "twitter:title"} and not self.og_title:
                    self.og_title = content
                elif key == "og:type":
                    self.og_type = content.casefold()
                elif key in {"og:image", "og:image:url", "og:image:secure_url", "twitter:image"}:
                    self.meta_images.append(urljoin(self._base_url, content))
        elif lower == "img" and self._skip_depth == 0:
            src = (
                attr_map.get("src")
                or attr_map.get("data-src")
                or attr_map.get("data-lazy-src")
                or ""
            )
            width = _parse_positive_int_attr(attr_map.get("width"))
            height = _parse_positive_int_attr(attr_map.get("height"))
            too_small = (width is not None and width < 64) or (height is not None and height < 64)
            if src and not too_small and not src.lower().startswith("data:"):
                resolved = urljoin(self._base_url, src)
                if self._article_depth > 0:
                    self.article_images.append(resolved)
                else:
                    self.body_images.append(resolved)

        if lower in _VOID_HTML_TAGS:
            return

        if lower in _SKIP_TEXT_TAGS:
            self._skip_depth += 1
            return

        if self._skip_depth > 0:
            return

        if lower in {"article", "main"}:
            self._article_depth += 1
        if lower in _BLOCK_TEXT_TAGS:
            if self._capture_depth == 0:
                self._current_block = []
            self._capture_depth += 1

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower == "title":
            self._in_title = False
        if lower in _SKIP_TEXT_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth > 0:
            return
        if lower in _BLOCK_TEXT_TAGS and self._capture_depth > 0:
            self._capture_depth -= 1
            if self._capture_depth == 0:
                text = _normalize_whitespace("".join(self._current_block))
                if len(text) >= 20:
                    if self._article_depth > 0:
                        self.article_blocks.append(text)
                    self.body_blocks.append(text)
                self._current_block = []
        if lower in {"article", "main"}:
            self._article_depth = max(0, self._article_depth - 1)

    def handle_data(self, data: str) -> None:
        if not data:
            return
        if self._in_title and self._skip_depth == 0:
            self.title_parts.append(data)
        if self._skip_depth == 0 and self._capture_depth > 0:
            self._current_block.append(data)
            self._current_block.append(" ")


def _normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(value)).strip()


def _dedupe_candidate_images(urls: list[str]) -> list[str]:
    seen: set[str] = set()
    kept: list[str] = []
    for item in urls:
        cleaned = item.strip()
        lower = cleaned.lower()
        if not cleaned or not (lower.startswith("http://") or lower.startswith("https://")):
            continue
        path_part = urlsplit(lower).path
        if path_part.endswith(_NON_RASTER_EXTENSIONS):
            continue
        if any(hint in lower for hint in _IGNORED_IMAGE_HINTS):
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            kept.append(cleaned)
    return kept


def _infer_image_mime(header_ct: str | None, url_path: str, payload: bytes) -> str | None:
    ct = (header_ct or "").split(";", 1)[0].strip().lower()
    if ct == "image/jpg":
        ct = "image/jpeg"
    if ct in ALLOWED_IMAGE_MIME_TYPES:
        return ct
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "image/webp"
    lower_path = url_path.lower()
    if lower_path.endswith(".jpg") or lower_path.endswith(".jpeg"):
        return "image/jpeg"
    if lower_path.endswith(".png"):
        return "image/png"
    if lower_path.endswith(".webp"):
        return "image/webp"
    return None


def _stream_get_with_redirects(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int,
    allow_private_targets: bool,
    allowed_mimes: frozenset[str] | None = None,
    resolver: Callable[..., list[tuple[object, ...]]] | None = None,
) -> tuple[str, str, bytes]:
    current_url = url
    for _ in range(_MAX_REDIRECTS + 1):
        with client.stream("GET", current_url, headers={"User-Agent": _USER_AGENT}) as resp:
            if resp.is_redirect and "location" in resp.headers:
                next_raw = urljoin(current_url, resp.headers["location"])
                current_url = validate_and_normalize_url(
                    next_raw,
                    allow_private_targets=allow_private_targets,
                    resolver=resolver,
                )
                continue

            if resp.status_code >= 400:
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message=f"Target URL returned HTTP {resp.status_code}.",
                )

            raw_ct = resp.headers.get("content-type", "")
            media_type = raw_ct.split(";", 1)[0].strip().lower()
            if allowed_mimes is not None and media_type not in allowed_mimes:
                raise UnsupportedMediaTypeError(
                    message=(
                        f"URL returned non-HTML content type '{media_type or 'unknown'}'; "
                        "expected 'text/html'."
                    ),
                    details={"content_type": media_type or "unknown"},
                )

            declared_len = resp.headers.get("content-length")
            if declared_len and declared_len.isdigit() and int(declared_len) > max_bytes:
                raise PayloadTooLargeError(
                    max_bytes=max_bytes,
                    received_bytes=int(declared_len),
                    message=f"Target resource exceeds maximum allowed size of {max_bytes} bytes.",
                )

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise PayloadTooLargeError(
                        max_bytes=max_bytes,
                        received_bytes=total,
                        message=(
                            f"Target resource exceeds maximum allowed size of {max_bytes} bytes."
                        ),
                    )
                chunks.append(chunk)

            encoding = resp.encoding or "utf-8"
            return str(resp.url or current_url), f"{media_type};{encoding}", b"".join(chunks)

    raise AppError(
        error_code=ErrorCode.VALIDATION_ERROR,
        status_code=422,
        message="Target URL exceeded maximum redirect hops.",
    )


class UrlFetcherService:
    """Fetches HTTP(S) HTML articles safely and extracts clean prose and images."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        max_page_bytes: int = 2 * 1024 * 1024,
        max_image_bytes: int = 10 * 1024 * 1024,
        max_images_to_inspect: int = 1,
        allow_private_targets: bool = False,
        client_factory: Callable[[], httpx.Client] | None = None,
        resolver: Callable[..., list[tuple[object, ...]]] | None = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._max_page_bytes = max_page_bytes
        self._max_image_bytes = max_image_bytes
        self._max_images_to_inspect = max_images_to_inspect
        self._allow_private_targets = allow_private_targets
        self._client_factory = client_factory
        self._resolver = resolver

    def _build_client(self) -> httpx.Client:
        if self._client_factory is not None:
            return self._client_factory()
        return httpx.Client(
            timeout=httpx.Timeout(self._timeout),
            follow_redirects=False,
            trust_env=True,
        )

    def fetch(self, raw_url: str) -> FetchedUrlContent:
        """Fetch an HTML article URL, enforce size/MIME guards, and extract text & images."""
        normalized_url = validate_and_normalize_url(
            raw_url,
            allow_private_targets=self._allow_private_targets,
            resolver=self._resolver,
        )

        try:
            with self._build_client() as client:
                final_url, ct_meta, body_bytes = _stream_get_with_redirects(
                    client,
                    normalized_url,
                    max_bytes=self._max_page_bytes,
                    allow_private_targets=self._allow_private_targets,
                    allowed_mimes=_ALLOWED_HTML_MIME_TYPES,
                    resolver=self._resolver,
                )
                content_type, _, encoding = ct_meta.partition(";")
                html_text = body_bytes.decode(encoding or "utf-8", errors="replace")

                parser = _ArticleHtmlParser(base_url=final_url)
                parser.feed(html_text)
                parser.close()

                raw_title = _normalize_whitespace("".join(parser.title_parts)) or (
                    _normalize_whitespace(parser.og_title) if parser.og_title else ""
                )
                page_title = raw_title[:500] or None

                article_text = "\n\n".join(parser.article_blocks).strip()
                if len(article_text) < MIN_TEXT_CHARS:
                    article_text = "\n\n".join(parser.body_blocks).strip()
                if page_title and page_title.lower() not in article_text.lower():
                    combined_text = f"{page_title}\n\n{article_text}".strip()
                else:
                    combined_text = article_text

                extracted_chars = len(combined_text)
                if extracted_chars < MIN_TEXT_CHARS:
                    raise TextLengthValidationError(
                        error_code=ErrorCode.TEXT_TOO_SHORT,
                        message=(
                            f"Extracted only {extracted_chars} characters of article text from "
                            f"URL; minimum required is {MIN_TEXT_CHARS}."
                        ),
                    )

                # Website metadata often points to a brand graphic for social sharing.
                meta_images = [] if parser.og_type == "website" else parser.meta_images
                candidate_urls = _dedupe_candidate_images(
                    meta_images + parser.article_images + parser.body_images
                )
                downloaded: list[ExtractedArticleImage] = []
                image_fetch_timed_out = False
                if self._max_images_to_inspect > 0 and candidate_urls:
                    image_pool = ThreadPoolExecutor(max_workers=1)
                    image_future = image_pool.submit(self._download_images, candidate_urls)
                    try:
                        downloaded = image_future.result(timeout=min(7.0, self._timeout))
                    except (FuturesTimeoutError, httpx.TimeoutException):
                        image_fetch_timed_out = True
                    finally:
                        image_pool.shutdown(wait=False, cancel_futures=True)

                return FetchedUrlContent(
                    submitted_url=normalized_url,
                    final_url=final_url,
                    page_title=page_title,
                    content_type=content_type or "text/html",
                    content_length_bytes=len(body_bytes),
                    extracted_text=combined_text[:MAX_TEXT_CHARS],
                    extracted_text_chars=extracted_chars,
                    images_found=len(candidate_urls),
                    downloaded_images=downloaded,
                    image_fetch_timed_out=image_fetch_timed_out,
                    page_kind="article" if parser.og_type == "article" else "webpage",
                )
        except AppError:
            raise
        except httpx.TimeoutException as exc:
            raise AppError(
                error_code=ErrorCode.INFERENCE_TIMEOUT,
                status_code=504,
                message="Fetching the target URL timed out before completion.",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                error_code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                message=f"Could not fetch the target URL ({type(exc).__name__}).",
                retryable=True,
            ) from exc

    def _download_images(self, candidates: list[str]) -> list[ExtractedArticleImage]:
        downloaded: list[ExtractedArticleImage] = []
        with self._build_client() as client:
            for url in candidates[:6]:
                filename = urlsplit(url).path.rsplit("/", 1)[-1].casefold()
                if re.search(r"(?:^|[-_])(?:placeholder|logo)(?:[-_.]|$)", filename):
                    continue
                image = self._try_download_image(client, url)
                if image is not None:
                    downloaded.append(image)
                if len(downloaded) >= self._max_images_to_inspect:
                    break
        return downloaded

    def _try_download_image(
        self, client: httpx.Client, img_url: str
    ) -> ExtractedArticleImage | None:
        try:
            validated_img_url = validate_and_normalize_url(
                img_url,
                allow_private_targets=self._allow_private_targets,
                resolver=self._resolver,
            )
            final_img_url, ct_meta, payload = _stream_get_with_redirects(
                client,
                validated_img_url,
                max_bytes=self._max_image_bytes,
                allow_private_targets=self._allow_private_targets,
                allowed_mimes=None,
                resolver=self._resolver,
            )
            declared_ct = ct_meta.split(";", 1)[0].strip()
            inferred_mime = _infer_image_mime(declared_ct, urlsplit(final_img_url).path, payload)
            if inferred_mime is None:
                return None
            width, height = verify_and_inspect_image_bytes(
                payload,
                declared_mime=inferred_mime,
                max_bytes=self._max_image_bytes,
            )
            if width < 64 or height < 64:
                return None
            raw_name = urlsplit(final_img_url).path.rsplit("/", 1)[-1] or "article-image"
            safe_name = sanitize_upload_filename(
                raw_name,
                default_stem="article-image",
                mime_type=inferred_mime,
            )
            return ExtractedArticleImage(
                source_url=final_img_url,
                filename=safe_name,
                mime_type=inferred_mime,
                data=payload,
                width=width,
                height=height,
            )
        except httpx.TimeoutException:
            raise
        except (AppError, httpx.HTTPError, ValueError):
            return None
