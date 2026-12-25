"""Tests for the Second Brain (LLM Wiki) API and the newsletter pipeline."""

import io
import zipfile

import pytest
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from rest_framework.test import APIClient

from backend.asgi import application
from brain import composio_client
from brain.models import (
    Claim,
    LogEntry,
    NewsletterItem,
    Source,
    WikiLink,
    WikiPage,
)

client = APIClient()

REDIS_TEXT = (
    "Redis is an in-memory data store used for caching. "
    "Redis supports pub/sub messaging for realtime apps. "
    "Teams run Redis behind a load balancer for resilience."
)

NEWSLETTER_TEXT = (
    "Vector databases power retrieval augmented generation systems. "
    "RAG pipelines combine retrieval with language model generation."
)


class FakeComposioResponse:
    status_code = 200
    text = ""

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _ingest(title, text, entities=None, tags=None, kind="article"):
    return client.post(
        "/api/brain/ingest/",
        {
            "title": title,
            "text": text,
            "entities": entities or [],
            "tags": tags or [],
            "kind": kind,
        },
        format="json",
    )


def test_ingest_creates_source_pages_claims_and_log(db):
    response = _ingest("Redis in production", REDIS_TEXT, entities=["Redis"], tags=["tool"])
    assert response.status_code == 201
    data = response.data
    assert data["claims_created"] == 3
    assert 1 <= len(data["key_points"]) <= 3
    assert data["pages"][0]["created"] is True
    assert data["pages"][0]["page"]["title"] == "Redis"

    source = Source.objects.get(slug="redis-in-production")
    assert source.kind == "article"
    assert len(source.key_points) <= 3
    assert Claim.objects.filter(source=source, page__title="Redis").count() == 3
    assert LogEntry.objects.filter(action="ingest", subject="Redis in production").exists()

    detail = client.get(f"/api/brain/sources/{source.id}/")
    assert detail.status_code == 200
    assert detail.data["raw_text"] == REDIS_TEXT
    # Raw sources are immutable.
    put_response = client.put(
        f"/api/brain/sources/{source.id}/",
        {"title": "Edited", "raw_text": "changed", "kind": "note"},
        format="json",
    )
    assert put_response.status_code == 405


def test_reingest_reuses_existing_page(db):
    first = _ingest("Redis production notes", REDIS_TEXT, entities=["Redis"])
    assert first.status_code == 201
    second = _ingest(
        "Redis caching patterns",
        "Redis caches hot keys in front of the primary database. "
        "Cache invalidation keeps Redis values consistent with writes.",
        entities=["Redis"],
    )
    assert second.status_code == 201
    assert second.data["pages"][0]["created"] is False
    assert WikiPage.objects.filter(title__iexact="Redis").count() == 1
    assert Claim.objects.filter(page__title="Redis").count() == 5


def test_ingest_creates_reciprocal_links(db):
    response = _ingest(
        "Queueing with Redis and Celery",
        "Celery workers consume tasks from a Redis broker. "
        "Redis stores the queue while Celery executes background jobs.",
        entities=["Redis", "Celery"],
    )
    assert response.status_code == 201
    assert response.data["links_created"] == 2
    redis_page = WikiPage.objects.get(title="Redis")
    celery_page = WikiPage.objects.get(title="Celery")
    assert WikiLink.objects.filter(
        from_page=redis_page, to_page=celery_page
    ).exists()
    assert WikiLink.objects.filter(
        from_page=celery_page, to_page=redis_page
    ).exists()


def test_ask_answers_with_citations_and_reports_gaps(db):
    _ingest("Redis in production", REDIS_TEXT, entities=["Redis"])

    response = client.post(
        "/api/brain/ask/", {"question": "What is Redis used for?"}, format="json"
    )
    assert response.status_code == 200
    assert response.data["citations"]
    assert "Redis" in response.data["answer"]
    assert response.data["missing"] == ""
    assert response.data["confidence"] in {"medium", "high"}
    citation = response.data["citations"][0]
    assert citation["page_title"] == "Redis"
    assert citation["source_slug"] == "redis-in-production"

    gap = client.post(
        "/api/brain/ask/", {"question": "How do zebras migrate?"}, format="json"
    )
    assert gap.status_code == 200
    assert gap.data["citations"] == []
    assert gap.data["missing"]
    assert gap.data["confidence"] == "none"
    assert LogEntry.objects.filter(action="ask").count() == 2


def test_conflicting_sources_mark_claims_contested(db):
    _ingest(
        "Redis speed report",
        "Redis is a fast in-memory store used for caching.",
        entities=["Redis"],
    )
    _ingest(
        "Redis rebuttal",
        "Redis is not a fast in-memory store used for caching.",
        entities=["Redis"],
    )
    page = WikiPage.objects.get(title="Redis")
    assert Claim.objects.filter(page=page, status=Claim.STATUS_CONTESTED).count() == 2

    lint = client.post("/api/brain/lint/")
    assert lint.status_code == 200
    kinds = {item["kind"] for item in lint.data["items"]}
    assert "contested_page" in kinds
    contested_findings = [
        item for item in lint.data["items"] if item["kind"] == "contested_page"
    ]
    assert contested_findings
    citations = contested_findings[0]["claims"]
    assert len(citations) == 2
    assert {citation["source_slug"] for citation in citations} == {
        "redis-speed-report",
        "redis-rebuttal",
    }
    assert all(citation["page_id"] == page.id for citation in citations)

    ask = client.post(
        "/api/brain/ask/", {"question": "Is Redis a fast in-memory store?"}, format="json"
    )
    assert "contested" in ask.data["answer"]


def test_lint_reports_broken_links_orphans_and_missing_claims(db):
    created = client.post(
        "/api/brain/pages/",
        {
            "title": "Lonely Page",
            "summary": "Nothing links here yet.",
            "body": "Read [[Missing Page]] for more.",
            "folder": "concepts",
        },
        format="json",
    )
    assert created.status_code == 201
    page_id = created.data["id"]
    assert WikiLink.objects.filter(from_page_id=page_id, to_page__isnull=True).exists()

    before = WikiPage.objects.count()
    lint = client.post("/api/brain/lint/")
    assert lint.status_code == 200
    kinds = {item["kind"] for item in lint.data["items"]}
    assert "broken_link" in kinds
    assert "orphan_page" in kinds
    assert "underlinked_page" in kinds
    assert "missing_claims" in kinds
    assert lint.data["summary"]["errors"] >= 1
    assert WikiPage.objects.count() == before
    assert LogEntry.objects.filter(action="lint").exists()


def test_page_patch_creates_revision_and_history(db):
    ingest = _ingest("Redis in production", REDIS_TEXT, entities=["Redis"])
    page_id = ingest.data["pages"][0]["page"]["id"]

    patched = client.patch(
        f"/api/brain/pages/{page_id}/",
        {"summary": "Updated summary", "body": "Links to [[Celery]] now."},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.data["summary"] == "Updated summary"
    links = patched.data["outgoing_links"]
    assert any(link["to_title"] == "Celery" and link["broken"] for link in links)

    history = client.get(f"/api/brain/pages/{page_id}/history/")
    assert history.status_code == 200
    assert history.data[0]["edited_reason"] == "updated"
    assert len(history.data) == 2

    created_celery = client.post(
        "/api/brain/pages/",
        {"title": "Celery", "folder": "entities"},
        format="json",
    )
    assert created_celery.status_code == 201
    refreshed = client.get(f"/api/brain/pages/{page_id}/")
    celery_link = next(
        link for link in refreshed.data["outgoing_links"] if link["to_title"] == "Celery"
    )
    assert celery_link["broken"] is False
    assert celery_link["to_page"]["title"] == "Celery"


def test_page_delete_is_logged(db):
    ingest = _ingest("Redis in production", REDIS_TEXT, entities=["Redis"])
    page_id = ingest.data["pages"][0]["page"]["id"]
    deleted = client.delete(f"/api/brain/pages/{page_id}/")
    assert deleted.status_code == 204
    assert LogEntry.objects.filter(action="page_deleted", subject="Redis").exists()


def test_export_vault_zip_contains_markdown_with_wikilinks(db):
    _ingest("Redis in production", REDIS_TEXT, entities=["Redis"], tags=["tool"])
    response = client.get("/api/brain/export/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"

    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = set(archive.namelist())
    assert "raw/redis-in-production.md" in names
    assert "entities/redis.md" in names
    assert "brain.log.md" in names

    page_markdown = archive.read("entities/redis.md").decode("utf-8")
    assert "---" in page_markdown
    assert "## Claims" in page_markdown
    assert "[[raw/redis-in-production]]" in page_markdown
    source_markdown = archive.read("raw/redis-in-production.md").decode("utf-8")
    assert "read_only: true" in source_markdown


def test_graph_and_index_endpoints(db):
    _ingest(
        "Queueing with Redis and Celery",
        "Celery workers consume tasks from a Redis broker. "
        "Redis stores the queue while Celery executes background jobs.",
        entities=["Redis", "Celery"],
    )
    graph = client.get("/api/brain/graph/")
    assert graph.status_code == 200
    assert len(graph.data["nodes"]) == 2
    assert len(graph.data["edges"]) == 1

    index = client.get("/api/brain/index/")
    assert index.status_code == 200
    assert index.data["stats"]["pages"] == 2
    assert index.data["stats"]["sources"] == 1
    assert len(index.data["folders"]["entities"]) == 2
    assert index.data["recent_log"]


def test_newsletter_manual_capture_and_record(db):
    created = client.post(
        "/api/brain/newsletters/",
        {
            "subject": "Daily Dose #12",
            "sender": "Daily Dose of DS",
            "body": NEWSLETTER_TEXT,
            "record": True,
        },
        format="json",
    )
    assert created.status_code == 201
    newsletter = created.data["newsletter"]
    assert newsletter["status"] == "recorded"
    assert newsletter["source"]["slug"] == "daily-dose-12"
    ingest = created.data["ingest"]
    assert ingest["source"]["kind"] == "newsletter"
    assert "newsletter" in ingest["source"]["tags"]

    source = Source.objects.get(slug="daily-dose-12")
    assert source.kind == "newsletter"
    assert LogEntry.objects.filter(
        action="newsletter_recorded", subject="Daily Dose #12"
    ).exists()

    listing = client.get("/api/brain/newsletters/?status=recorded")
    assert listing.status_code == 200
    assert listing.data["results"][0]["subject"] == "Daily Dose #12"


def test_newsletter_candidate_dismiss_and_validation(db):
    bad = client.post(
        "/api/brain/newsletters/",
        {"subject": "Too short", "body": "tiny"},
        format="json",
    )
    assert bad.status_code == 400
    assert "body" in bad.data

    candidate = client.post(
        "/api/brain/newsletters/",
        {"subject": "AI tool alert", "sender": "There's An AI For That", "body": NEWSLETTER_TEXT},
        format="json",
    )
    assert candidate.status_code == 201
    assert candidate.data["status"] == "candidate"
    newsletter_id = candidate.data["id"]

    dismissed = client.post(f"/api/brain/newsletters/{newsletter_id}/dismiss/")
    assert dismissed.status_code == 200
    assert dismissed.data["status"] == "dismissed"
    assert LogEntry.objects.filter(action="newsletter_dismissed").exists()


def test_newsletter_endpoint_without_composio_key(monkeypatch, db):
    monkeypatch.delenv("COMPOSIO_API_KEY", raising=False)
    response = client.post("/api/brain/newsletters/fetch/", {}, format="json")
    assert response.status_code == 503
    assert "COMPOSIO_API_KEY" in response.data["detail"]

    status_response = client.get("/api/brain/integrations/")
    assert status_response.status_code == 200
    assert status_response.data["composio"]["configured"] is False


def test_composio_fetch_parses_messages_and_auto_records(monkeypatch, db):
    monkeypatch.setenv("COMPOSIO_API_KEY", "test-key")
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers})
        return FakeComposioResponse(
            {
                "successful": True,
                "data": {
                    "messages": [
                        {
                            "messageId": "msg-1",
                            "sender": "Daily Dose of DS",
                            "subject": "Daily Dose #12",
                            "messageText": NEWSLETTER_TEXT,
                            "timestamp": "2025-10-01T10:00:00Z",
                        }
                    ]
                },
            }
        )

    monkeypatch.setattr(composio_client.httpx, "post", fake_post)

    first = client.post(
        "/api/brain/newsletters/fetch/",
        {"query": "label:newsletters", "max_results": 5, "auto_record": True},
        format="json",
    )
    assert first.status_code == 200
    assert first.data["fetched"] == 1
    assert first.data["created"] == 1
    assert first.data["recorded"] == 1
    assert calls[0]["url"].endswith("/tools/execute/GMAIL_FETCH_EMAILS")
    assert calls[0]["headers"]["x-api-key"] == "test-key"
    assert calls[0]["json"]["user_id"] == "default"
    assert calls[0]["json"]["arguments"]["query"] == "label:newsletters"

    item = NewsletterItem.objects.get(external_id="msg-1")
    assert item.status == "recorded"
    assert item.source is not None
    assert item.source.kind == "newsletter"

    second = client.post("/api/brain/newsletters/fetch/", {}, format="json")
    assert second.status_code == 200
    assert second.data["created"] == 0
    assert second.data["skipped"] == 1
    assert NewsletterItem.objects.count() == 1
    assert LogEntry.objects.filter(action="newsletter_sync").count() == 2


@pytest.mark.asyncio
async def test_websocket_receives_brain_events(db):
    communicator = WebsocketCommunicator(application, "/ws/brain/")
    connected, _ = await communicator.connect()
    assert connected

    channel_layer = get_channel_layer()
    await channel_layer.group_send(
        "brain",
        {
            "type": "group.event",
            "event": {
                "type": "brain.ingested",
                "payload": {"source_slug": "redis-in-production", "pages": ["redis"]},
            },
        },
    )
    response = await communicator.receive_json_from(timeout=5)
    assert response["type"] == "brain.ingested"
    assert response["payload"]["pages"] == ["redis"]
    await communicator.disconnect()
