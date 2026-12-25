"""Tests for the scheduled daily newsletter sync and its digest page."""

from io import StringIO

from django.core.management import call_command
from rest_framework.test import APIClient

from brain import composio_client
from brain.models import (
    LogEntry,
    NewsletterItem,
    NewsletterRule,
    NewsletterSyncRun,
    Source,
    WikiPage,
)

client = APIClient()

FIRST_TEXT = (
    "Vector databases power retrieval augmented generation systems. "
    "RAG pipelines combine retrieval with language model generation."
)

SECOND_TEXT = (
    "Feature stores batch online features for realtime machine learning models. "
    "Feature stores keep training and serving data consistent."
)


class FakeComposioResponse:
    status_code = 200
    text = ""

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _fake_composio_sequence(monkeypatch, batches):
    monkeypatch.setenv("COMPOSIO_API_KEY", "test-key")
    state = {"calls": 0}

    def fake_post(url, json=None, headers=None, timeout=None):
        index = min(state["calls"], len(batches) - 1)
        state["calls"] += 1
        return FakeComposioResponse(
            {"successful": True, "data": {"messages": batches[index]}}
        )

    monkeypatch.setattr(composio_client.httpx, "post", fake_post)


def test_daily_sync_command_creates_and_updates_digest_page(monkeypatch, db):
    NewsletterRule.objects.create(kind="sender", pattern="daily dose", action="record")
    _fake_composio_sequence(
        monkeypatch,
        [
            [
                {
                    "messageId": "msg-1",
                    "sender": "Daily Dose of DS",
                    "subject": "Daily Dose #12",
                    "messageText": FIRST_TEXT,
                    "timestamp": "2025-10-01T10:00:00Z",
                }
            ],
            [
                {
                    "messageId": "msg-2",
                    "sender": "Daily Dose of DS",
                    "subject": "Daily Dose #13",
                    "messageText": SECOND_TEXT,
                    "timestamp": "2025-10-02T10:00:00Z",
                }
            ],
        ],
    )

    stdout = StringIO()
    call_command("sync_newsletters", stdout=stdout)
    assert "Digest page:" in stdout.getvalue()

    first_source = Source.objects.get(slug="daily-dose-12")
    run = NewsletterSyncRun.objects.get()
    assert run.trigger == "command"
    assert run.fetched == 1
    assert run.recorded == 1
    assert run.rule_recorded == 1
    assert run.digest_page is not None
    digest_page = run.digest_page
    assert digest_page.folder == "concepts"
    assert digest_page.title.startswith("Newsletter digest ")
    assert f"[[raw/{first_source.slug}]]" in digest_page.body
    assert first_source.key_points
    assert first_source.key_points[0] in digest_page.body
    assert LogEntry.objects.filter(action="newsletter_daily_sync").exists()

    call_command("sync_newsletters", stdout=StringIO())
    second_source = Source.objects.get(slug="daily-dose-13")
    digest_page.refresh_from_db()
    assert WikiPage.objects.filter(title__startswith="Newsletter digest ").count() == 1
    assert f"[[raw/{first_source.slug}]]" in digest_page.body
    assert f"[[raw/{second_source.slug}]]" in digest_page.body
    assert second_source.key_points[0] in digest_page.body
    assert NewsletterSyncRun.objects.count() == 2
    assert digest_page.revisions.count() == 2
    assert NewsletterItem.objects.filter(status="recorded").count() == 2


def test_daily_sync_records_no_digest_when_nothing_matches(monkeypatch, db):
    _fake_composio_sequence(
        monkeypatch,
        [
            [
                {
                    "messageId": "msg-9",
                    "sender": "Unknown Sender",
                    "subject": "Weekly roundup",
                    "messageText": FIRST_TEXT,
                    "timestamp": "2025-10-01T10:00:00Z",
                }
            ]
        ],
    )

    call_command("sync_newsletters", stdout=StringIO())
    run = NewsletterSyncRun.objects.get()
    assert run.recorded == 0
    assert run.digest_page is None
    assert WikiPage.objects.count() == 0


def test_sync_endpoint_requires_token_and_writes_digest(monkeypatch, db):
    monkeypatch.delenv("NEWSLETTER_SYNC_TOKEN", raising=False)

    status_response = client.get("/api/brain/newsletters/sync/")
    assert status_response.status_code == 200
    assert status_response.data["token_configured"] is False
    assert status_response.data["last_sync"] is None

    disabled = client.post("/api/brain/newsletters/sync/", {}, format="json")
    assert disabled.status_code == 503

    monkeypatch.setenv("NEWSLETTER_SYNC_TOKEN", "secret-token")

    missing = client.post("/api/brain/newsletters/sync/", {}, format="json")
    assert missing.status_code == 401
    wrong = client.post(
        "/api/brain/newsletters/sync/",
        {},
        format="json",
        HTTP_X_SYNC_TOKEN="wrong-token",
    )
    assert wrong.status_code == 401

    NewsletterRule.objects.create(kind="sender", pattern="daily dose", action="record")
    _fake_composio_sequence(
        monkeypatch,
        [
            [
                {
                    "messageId": "msg-1",
                    "sender": "Daily Dose of DS",
                    "subject": "Daily Dose #12",
                    "messageText": FIRST_TEXT,
                    "timestamp": "2025-10-01T10:00:00Z",
                }
            ],
            [
                {
                    "messageId": "msg-2",
                    "sender": "Daily Dose of DS",
                    "subject": "Daily Dose #13",
                    "messageText": SECOND_TEXT,
                    "timestamp": "2025-10-02T10:00:00Z",
                }
            ],
        ],
    )

    authorized = client.post(
        "/api/brain/newsletters/sync/",
        {},
        format="json",
        HTTP_X_SYNC_TOKEN="secret-token",
    )
    assert authorized.status_code == 200
    assert authorized.data["recorded"] == 1
    assert authorized.data["run"]["trigger"] == "endpoint"
    digest = authorized.data["digest"]
    assert digest is not None
    assert digest["title"].startswith("Newsletter digest ")

    refreshed = client.get("/api/brain/newsletters/sync/")
    assert refreshed.status_code == 200
    assert refreshed.data["token_configured"] is True
    assert refreshed.data["last_sync"]["recorded"] == 1
    assert refreshed.data["last_sync"]["digest"]["slug"] == digest["slug"]

    bearer = client.post(
        "/api/brain/newsletters/sync/",
        {},
        format="json",
        HTTP_AUTHORIZATION="Bearer secret-token",
    )
    assert bearer.status_code == 200
    assert bearer.data["recorded"] == 1
    assert NewsletterSyncRun.objects.count() == 2
