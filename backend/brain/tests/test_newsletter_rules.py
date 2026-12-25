"""Tests for newsletter curation rules."""

from rest_framework.test import APIClient

from brain import composio_client
from brain.models import NewsletterItem, Source

client = APIClient()

NEWSLETTER_TEXT = (
    "Vector databases power retrieval augmented generation systems. "
    "RAG pipelines combine retrieval with language model generation."
)

NOISE_TEXT = (
    "Join our free webinar invite to learn about something interesting today. "
    "Seats are limited for this partner session."
)


class FakeComposioResponse:
    status_code = 200
    text = ""

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _fake_composio(monkeypatch, messages):
    monkeypatch.setenv("COMPOSIO_API_KEY", "test-key")

    def fake_post(url, json=None, headers=None, timeout=None):
        return FakeComposioResponse({"successful": True, "data": {"messages": messages}})

    monkeypatch.setattr(composio_client.httpx, "post", fake_post)


def _create_rule(kind, pattern, action, enabled=True):
    return client.post(
        "/api/brain/newsletter-rules/",
        {"kind": kind, "pattern": pattern, "action": action, "enabled": enabled},
        format="json",
    )


def test_rule_crud_and_validation(db):
    created = _create_rule("sender", "Daily Dose", "record")
    assert created.status_code == 201
    rule_id = created.data["id"]
    assert created.data["kind"] == "sender"
    assert created.data["action"] == "record"
    assert created.data["enabled"] is True

    duplicate = _create_rule("sender", "daily dose", "dismiss")
    assert duplicate.status_code == 400
    assert "pattern" in duplicate.data

    other_kind = _create_rule("keyword", "Daily Dose", "dismiss")
    assert other_kind.status_code == 201
    other_id = other_kind.data["id"]

    listing = client.get("/api/brain/newsletter-rules/")
    assert listing.status_code == 200
    assert len(listing.data["results"]) == 2

    patched = client.patch(
        f"/api/brain/newsletter-rules/{rule_id}/",
        {"action": "dismiss", "enabled": False},
        format="json",
    )
    assert patched.status_code == 200
    assert patched.data["action"] == "dismiss"
    assert patched.data["enabled"] is False

    deleted = client.delete(f"/api/brain/newsletter-rules/{other_id}/")
    assert deleted.status_code == 204
    remaining = client.get("/api/brain/newsletter-rules/")
    assert len(remaining.data["results"]) == 1


def test_rules_run_automatically_after_composio_fetch(monkeypatch, db):
    assert _create_rule("sender", "daily dose", "record").status_code == 201
    assert _create_rule("keyword", "webinar invite", "dismiss").status_code == 201

    _fake_composio(
        monkeypatch,
        [
            {
                "messageId": "msg-1",
                "sender": "Daily Dose of DS",
                "subject": "Daily Dose #12",
                "messageText": NEWSLETTER_TEXT,
                "timestamp": "2025-10-01T10:00:00Z",
            },
            {
                "messageId": "msg-2",
                "sender": "Some Brand",
                "subject": "Free Webinar Invite",
                "messageText": NOISE_TEXT,
                "timestamp": "2025-10-01T11:00:00Z",
            },
        ],
    )

    response = client.post("/api/brain/newsletters/fetch/", {}, format="json")
    assert response.status_code == 200
    assert response.data["fetched"] == 2
    assert response.data["created"] == 2
    assert response.data["recorded"] == 1
    assert response.data["rule_recorded"] == 1
    assert response.data["rule_dismissed"] == 1

    recorded = NewsletterItem.objects.get(external_id="msg-1")
    assert recorded.status == "recorded"
    assert recorded.source is not None
    assert recorded.source.kind == "newsletter"
    assert Source.objects.filter(slug="daily-dose-12").exists()

    dismissed = NewsletterItem.objects.get(external_id="msg-2")
    assert dismissed.status == "dismissed"
    assert dismissed.source is None


def test_sender_rule_takes_precedence_over_keyword_rule(monkeypatch, db):
    assert _create_rule("keyword", "AI", "record").status_code == 201
    assert _create_rule("sender", "noise@brand.com", "dismiss").status_code == 201

    _fake_composio(
        monkeypatch,
        [
            {
                "messageId": "msg-9",
                "sender": "Noise <noise@brand.com>",
                "subject": "AI weekly digest",
                "messageText": "AI agents are changing how teams build software every single week.",
                "timestamp": "2025-10-02T09:00:00Z",
            }
        ],
    )

    response = client.post("/api/brain/newsletters/fetch/", {}, format="json")
    assert response.status_code == 200
    assert response.data["recorded"] == 0
    assert response.data["rule_recorded"] == 0
    assert response.data["rule_dismissed"] == 1

    item = NewsletterItem.objects.get(external_id="msg-9")
    assert item.status == "dismissed"
    assert item.source is None


def test_disabled_rule_is_ignored(monkeypatch, db):
    assert _create_rule("sender", "Daily Dose", "record", enabled=False).status_code == 201

    _fake_composio(
        monkeypatch,
        [
            {
                "messageId": "msg-3",
                "sender": "Daily Dose of DS",
                "subject": "Daily Dose #13",
                "messageText": NEWSLETTER_TEXT,
                "timestamp": "2025-10-03T10:00:00Z",
            }
        ],
    )

    response = client.post("/api/brain/newsletters/fetch/", {}, format="json")
    assert response.status_code == 200
    assert response.data["created"] == 1
    assert response.data["rule_recorded"] == 0
    assert response.data["rule_dismissed"] == 0

    item = NewsletterItem.objects.get(external_id="msg-3")
    assert item.status == "candidate"
    assert item.source is None
