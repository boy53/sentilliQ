"""Feed leases, report revisions and workspace event security."""

from datetime import timedelta
from pathlib import Path
from uuid import UUID

import httpx
from app.core.config import Settings
from app.db.intelligence_models import InformationSource, IngestionRun
from app.db.models import AccessAudit, Base
from app.db.session import dispose_engine, get_engine, session_scope
from app.main import create_app
from app.services import ingestion
from app.utils.datetime import utc_now
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import select


def _feed(summary: str, link: str) -> bytes:
    return (
        "<rss><channel><item>"
        "<title>Capital district flood response bulletin</title>"
        f"<description>{summary}</description>"
        f"<link>{link}</link>"
        "<pubDate>Mon, 07 Dec 2026 08:00:00 GMT</pubDate>"
        "</item></channel></rss>"
    ).encode()


def _new_account(client: TestClient, email: str) -> str:
    created = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Large unique password for this fixture",
            "workspace": {"name": "Incident desk"},
        },
    )
    assert created.status_code == 201
    return created.json()["workspaces"][0]["id"]


def test_workspace_feed_polls_and_records_stable_event_revisions(
    tmp_path: Path,
    monkeypatch: MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'feed.db'}",
        verify_model_checksums_on_startup=False,
    )
    app = create_app(settings)
    Base.metadata.create_all(get_engine(settings))
    monkeypatch.setattr("app.api.v1.intelligence.validate_and_normalize_url", lambda value: value)
    first = "https://news.example/story"
    later = first + "?utm_campaign=example"
    responses = iter(
        [
            (_feed("Two road closures", first), httpx.Headers({"ETag": '"one"'})),
            (_feed("Two road closures", later), httpx.Headers()),
            (_feed("Two road closures and a repair site", later), httpx.Headers({"ETag": '"two"'})),
            (_feed("A separate closure", "https://news.example/another-story"), httpx.Headers()),
        ]
    )

    def read_feed(lease: ingestion.FeedLease):
        body, headers = next(responses)
        return ingestion.parse_feed(body, lease.url), headers

    monkeypatch.setattr(ingestion, "_read_feed", read_feed)
    try:
        with TestClient(app) as analyst, TestClient(app) as outsider:
            workspace = _new_account(analyst, "desk@example.org")
            _new_account(outsider, "outsider@example.org")
            base = f"/api/v1/workspaces/{workspace}/intelligence"
            assert outsider.get(f"{base}/events").status_code == 404
            assert outsider.get(f"{base}/sources").status_code == 404
            assert outsider.get(f"{base}/alerts").status_code == 404
            assert outsider.get(f"{base}/watches").status_code == 404
            watch = analyst.post(
                f"{base}/watches",
                json={"name": "Flood response", "keywords": "Flood response", "priority": "high"},
            )
            assert watch.status_code == 201, watch.text
            assert (
                analyst.post(
                    f"{base}/watches", json={"name": "Ineligible", "keywords": "!!"}
                ).status_code
                == 422
            )
            watch_id = watch.json()["id"]
            source = analyst.post(
                f"{base}/sources",
                json={
                    "name": "Bulletins",
                    "url": "https://news.example/feed",
                    "permission_note": "Approved fixture feed for this test.",
                    "interval_seconds": 300,
                },
            )
            assert source.status_code == 201, source.text
            source_id = UUID(source.json()["id"])
            assert ingestion.ingest_next_source(settings)
            assert not ingestion.ingest_next_source(settings)
            events = analyst.get(f"{base}/events").json()
            assert len(events) == 1
            event_url = f"{base}/events/{events[0]['id']}"
            assert outsider.get(event_url).status_code == 404
            created = analyst.get(event_url).json()
            assert created["report_count"] == created["revision_count"] == 1
            assert created["reports"][0]["url"] == first
            assert created["reports"][0]["source_name"] == "Bulletins"
            alerts = analyst.get(f"{base}/alerts").json()
            assert len(alerts) == 1
            assert alerts[0]["rule_id"] == watch_id
            assert alerts[0]["event_id"] == events[0]["id"]
            assert alerts[0]["report_id"] == created["reports"][0]["id"]
            assert alerts[0]["priority"] == "high"
            acknowledge = f"{base}/alerts/{alerts[0]['id']}/acknowledge"
            assert outsider.post(acknowledge).status_code == 404

            for _ in range(2):
                with session_scope(settings) as db:
                    record = db.get(InformationSource, source_id)
                    assert record is not None
                    record.next_poll_at = utc_now() - timedelta(seconds=1)
                assert ingestion.ingest_next_source(settings)
            updated = analyst.get(event_url).json()
            assert updated["report_count"] == 1
            assert updated["revision_count"] == 2
            assert {revision["summary"] for revision in updated["timeline"]} == {
                "Two road closures",
                "Two road closures and a repair site",
            }
            after = analyst.get(f"{base}/alerts").json()
            assert [item["id"] for item in after] == [alerts[0]["id"]]
            acknowledged = analyst.post(acknowledge).json()["acknowledged_at"]
            assert acknowledged
            assert analyst.post(acknowledge).json()["acknowledged_at"] == acknowledged
            paused = analyst.patch(f"{base}/watches/{watch_id}", json={"enabled": False})
            assert paused.status_code == 200
            assert paused.json()["enabled"] is False
            with session_scope(settings) as db:
                record = db.get(InformationSource, source_id)
                assert record is not None
                record.next_poll_at = utc_now() - timedelta(seconds=1)
            assert ingestion.ingest_next_source(settings)
            events = analyst.get(f"{base}/events").json()
            assert len(events) == 2
            assert len(analyst.get(f"{base}/alerts").json()) == 1
            assert (
                analyst.patch(event_url, json={"state": "investigating"}).json()["state"]
                == "investigating"
            )
            assert (
                analyst.patch(f"{base}/sources/{source_id}", json={"enabled": False}).json()[
                    "enabled"
                ]
                is False
            )
            assert not ingestion.ingest_next_source(settings)
            with session_scope(settings) as db:
                totals = {
                    (row.reports_added, row.reports_changed)
                    for row in db.scalars(select(IngestionRun))
                }
                assert totals == {(1, 0), (0, 0), (0, 1)}
                actions = list(db.scalars(select(AccessAudit.action)))
                assert actions.count("alert.acknowledged") == 1
                assert "watch.paused" in actions
    finally:
        dispose_engine()


def test_atom_retains_provenance_and_skips_non_article_links() -> None:
    payload = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
    <link rel="self" href="https://official.example/feed/17"/>
    <link href="/announcements/17"/>
    <title>Emergency closure update</title><summary>Water line repair</summary>
    <updated>2026-12-07T08:00:00Z</updated></entry></feed>"""
    result = ingestion.parse_feed(payload, "https://official.example/feed")
    assert len(result) == 1
    assert result[0].url == "https://official.example/announcements/17"
    assert result[0].published_at is not None
