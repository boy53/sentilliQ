"""Incremental RSS and Atom ingestion with leased work and durable evidence revisions."""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit
from uuid import UUID, uuid4

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.intelligence_models import (
    EventTimelineEntry,
    InformationSource,
    IngestedReport,
    IngestionRun,
    IntelligenceAlert,
    IntelligenceEvent,
    WatchRule,
)
from app.db.models import Workspace
from app.db.session import session_scope
from app.services.event_clustering import different_event_date
from app.services.news_scraper import news_url_key
from app.services.outbound_http import PublicHTTPTransport, clean_external_text, parse_external_xml
from app.services.rag_retrieval import tokenize_terms
from app.utils.datetime import utc_now

_MARKUP = re.compile(r"<[^>]+>")
_LEASE = timedelta(seconds=90)
_EVENT_WINDOW = timedelta(days=2)


@dataclass(frozen=True, slots=True)
class FeedItem:
    url: str
    title: str
    summary: str
    published_at: datetime | None


@dataclass(frozen=True, slots=True)
class FeedLease:
    run_id: UUID
    source_id: UUID
    url: str
    etag: str | None
    last_modified: str | None


def _feed_text(value: str, maximum: int) -> str:
    text = _MARKUP.sub(" ", html.unescape(clean_external_text(value)))
    return " ".join(text.split())[:maximum]


def _feed_date(value: str) -> datetime | None:
    for parse in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            timestamp = parse(value)
            return (
                timestamp.replace(tzinfo=UTC)
                if timestamp.tzinfo is None
                else timestamp.astimezone(UTC)
            )
        except (ValueError, TypeError, OverflowError):
            continue
    return None


def _feed_url(url: str, base: str) -> str | None:
    try:
        joined = urljoin(base, url.strip())
        parsed = urlsplit(joined)
        default_port = {"http": 80, "https": 443}.get(parsed.scheme)
        if (
            not default_port
            or parsed.port not in (None, default_port)
            or not parsed.hostname
            or parsed.username is not None
            or len(joined) > 2048
            or any(char.isspace() or ord(char) < 32 or char == chr(92) for char in joined)
        ):
            return None
        return parsed._replace(fragment="").geturl()
    except ValueError:
        return None


def _xml_name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def parse_feed(payload: bytes, url: str) -> list[FeedItem]:
    root = parse_external_xml(payload)
    if _xml_name(root) not in {"rss", "feed", "RDF"}:
        raise ET.ParseError("Expected an RSS or Atom feed.")
    items: dict[str, FeedItem] = {}
    for entry in root.iter():
        if _xml_name(entry) not in {"item", "entry"}:
            continue
        fields = {}
        for child in entry:
            name = _xml_name(child)
            if name == "link" and child.get("rel", "alternate") != "alternate":
                continue
            fields.setdefault(name, child.get("href") or "".join(child.itertext()))
        target = _feed_url(fields.get("link", ""), url) if fields.get("link") else None
        title = _feed_text(fields.get("title", ""), 500)
        if not target or not title:
            continue
        items.setdefault(
            news_url_key(target),
            FeedItem(
                target,
                title,
                _feed_text(fields.get("description") or fields.get("summary") or "", 2048),
                _feed_date(
                    fields.get("pubDate") or fields.get("published") or fields.get("updated") or ""
                ),
            ),
        )
        if len(items) >= 100:
            break
    return list(items.values())


def claim_due_source(db: Session, now: datetime) -> FeedLease | None:
    eligible = (
        InformationSource.enabled.is_(True),
        InformationSource.next_poll_at <= now,
        or_(
            InformationSource.lease_expires_at.is_(None), InformationSource.lease_expires_at <= now
        ),
    )
    selected = db.scalar(
        select(InformationSource)
        .where(*eligible)
        .order_by(InformationSource.next_poll_at, InformationSource.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if selected is None:
        return None
    run_id = uuid4()
    acquired = db.execute(
        update(InformationSource)
        .where(InformationSource.id == selected.id, *eligible)
        .values(lease_token=run_id, lease_expires_at=now + _LEASE)
        .execution_options(synchronize_session=False)
    )
    if acquired.rowcount != 1:
        return None
    db.execute(
        update(IngestionRun)
        .where(IngestionRun.source_id == selected.id, IngestionRun.state == "processing")
        .values(state="failed", completed_at=now, failure_reason="Lease expired before commit")
    )
    db.add(IngestionRun(id=run_id, source_id=selected.id, state="processing", started_at=now))
    return FeedLease(run_id, selected.id, selected.url, selected.etag, selected.last_modified)


def _pick_event(
    db: Session, source: InformationSource, item: FeedItem, url_hash: str, now: datetime
) -> IntelligenceEvent:
    workspace_id = source.workspace_id
    canonical = db.scalar(
        select(IntelligenceEvent)
        .join(IngestedReport, IngestedReport.event_id == IntelligenceEvent.id)
        .where(
            IntelligenceEvent.workspace_id == workspace_id,
            IngestedReport.workspace_id == workspace_id,
            IngestedReport.url_sha256 == url_hash,
        )
        .order_by(IntelligenceEvent.created_at)
        .limit(1)
    )
    if canonical is not None:
        return canonical

    event_time = item.published_at or now
    # Distinct items in one feed can describe separate incidents with nearly identical titles.
    already_reported_here = (
        select(IngestedReport.id)
        .where(
            IngestedReport.source_id == source.id,
            IngestedReport.event_id == IntelligenceEvent.id,
        )
        .exists()
    )
    candidates = db.scalars(
        select(IntelligenceEvent)
        .where(
            IntelligenceEvent.workspace_id == workspace_id,
            IntelligenceEvent.event_time.between(
                event_time - _EVENT_WINDOW, event_time + _EVENT_WINDOW
            ),
            IntelligenceEvent.state.in_(("open", "investigating")),
            ~already_reported_here,
        )
        .order_by(IntelligenceEvent.updated_at.desc())
        .limit(100)
    )
    tokens = set(tokenize_terms(item.title))
    best = None
    best_score = 0.74
    for event in candidates:
        if different_event_date(item.title, event.title):
            continue
        other = set(tokenize_terms(event.title))
        common = tokens & other
        if len(common) < 3:
            continue
        score = len(common) / len(tokens | other)
        if score >= best_score:
            best, best_score = event, score
    if best is not None:
        return best
    event = IntelligenceEvent(
        workspace_id=workspace_id,
        title=item.title,
        event_time=event_time,
        created_at=now,
        updated_at=now,
    )
    db.add(event)
    db.flush()
    return event


def _persist_item(
    db: Session,
    source: InformationSource,
    item: FeedItem,
    now: datetime,
    watches: list[WatchRule],
) -> str | None:
    url_hash = hashlib.sha256(news_url_key(item.url).encode("utf-8")).hexdigest()
    report = db.scalar(
        select(IngestedReport).where(
            IngestedReport.source_id == source.id,
            IngestedReport.url_sha256 == url_hash,
        )
    )
    content = f"{item.title}\n{item.summary}\n{item.published_at or ''}"
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if report is not None:
        report.last_seen_at = now
        if report.content_sha256 == digest:
            return None
        event = db.get(IntelligenceEvent, report.event_id)
        assert event is not None
        action = "updated"
    else:
        event = _pick_event(db, source, item, url_hash, now)
        report = IngestedReport(
            workspace_id=source.workspace_id,
            source_id=source.id,
            event_id=event.id,
            url=item.url,
            url_sha256=url_hash,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(report)
        action = "reported"
    report.title = item.title
    report.summary = item.summary
    report.content_sha256 = digest
    report.published_at = item.published_at
    event.updated_at = now
    db.flush()
    db.add(
        EventTimelineEntry(
            event_id=event.id,
            report_id=report.id,
            action=action,
            title=item.title,
            summary=item.summary,
            published_at=item.published_at,
            recorded_at=now,
        )
    )
    if watches:
        track_watch_matches(db, report, watches, now)
    return action


def track_watch_matches(
    db: Session, report: IngestedReport, watches: list[WatchRule], now: datetime
) -> None:
    observed = set(re.findall(r"\w+", f"{report.title} {report.summary}".casefold()))
    for rule in watches:
        terms = set(re.findall(r"\w+", rule.keywords.casefold()))
        if not terms or not terms <= observed:
            continue
        alert = db.scalar(
            select(IntelligenceAlert).where(
                IntelligenceAlert.rule_id == rule.id,
                IntelligenceAlert.event_id == report.event_id,
                IntelligenceAlert.workspace_id == report.workspace_id,
            )
        )
        if alert is None:
            alert = IntelligenceAlert(
                workspace_id=report.workspace_id,
                rule_id=rule.id,
                event_id=report.event_id,
                first_matched_at=now,
            )
            db.add(alert)
        alert.report_id = report.id
        alert.matched_terms = ", ".join(sorted(terms))[:200]
        alert.priority = rule.priority
        alert.last_matched_at = now


def _read_feed(lease: FeedLease) -> tuple[list[FeedItem] | None, httpx.Headers]:
    headers = {"User-Agent": "SentinelIQ-ApprovedFeeds/1.0"}
    if lease.etag:
        headers["If-None-Match"] = lease.etag
    if lease.last_modified:
        headers["If-Modified-Since"] = lease.last_modified
    with httpx.Client(
        transport=PublicHTTPTransport(timeout_seconds=12, max_body_bytes=1024 * 1024),
        trust_env=False,
        follow_redirects=False,
    ) as client:
        response = client.get(lease.url, headers=headers)
    if response.status_code == 304:
        return None, response.headers
    response.raise_for_status()
    return parse_feed(response.content, lease.url), response.headers


def _safe_validator(value: str | None) -> str | None:
    if not value or len(value) > 255 or any(ord(char) < 32 or not char.isascii() for char in value):
        return None
    return value


def ingest_next_source(settings: Settings) -> bool:
    """Run one bounded feed poll, committing results only for the active lease holder."""
    with session_scope(settings) as db:
        lease = claim_due_source(db, utc_now())
    if lease is None:
        return False
    failure = None
    try:
        items, response_headers = _read_feed(lease)
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        failure = (
            f"HTTP {exc.response.status_code}"
            if isinstance(exc, httpx.HTTPStatusError)
            else type(exc).__name__
        )
        items = []
        response_headers = (
            exc.response.headers if isinstance(exc, httpx.HTTPStatusError) else httpx.Headers()
        )

    now = utc_now()
    with session_scope(settings) as db:
        source = db.scalar(
            select(InformationSource)
            .where(
                InformationSource.id == lease.source_id,
                InformationSource.lease_token == lease.run_id,
                InformationSource.lease_expires_at > now,
            )
            .with_for_update()
        )
        if source is None:
            return True
        run = db.get(IngestionRun, lease.run_id)
        assert run is not None
        if not source.enabled:
            failure = "Source paused before commit"
        if failure:
            source.failure_count += 1
            source.last_error = failure
            delay = min(86400, source.interval_seconds * 2 ** min(source.failure_count, 8))
            retry_after = response_headers.get("retry-after", "")
            if retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 8:
                delay = min(86400, max(delay, int(retry_after)))
            run.state, run.failure_reason = "failed", failure
        else:
            # Serialize event assignment for concurrent feed completions in the same workspace.
            db.scalar(
                select(Workspace.id).where(Workspace.id == source.workspace_id).with_for_update()
            )
            watches = list(
                db.scalars(
                    select(WatchRule).where(
                        WatchRule.workspace_id == source.workspace_id, WatchRule.enabled.is_(True)
                    )
                )
            )
            for item in items or ():
                action = _persist_item(db, source, item, now, watches)
                run.reports_added += int(action == "reported")
                run.reports_changed += int(action == "updated")
            if items is not None:
                source.etag = _safe_validator(response_headers.get("etag"))
                source.last_modified = _safe_validator(response_headers.get("last-modified"))
            source.last_success_at = now
            source.failure_count, source.last_error = 0, None
            delay, run.state = source.interval_seconds, "completed"
        source.next_poll_at = now + timedelta(seconds=delay)
        source.lease_token = source.lease_expires_at = None
        run.completed_at = now
    return True
