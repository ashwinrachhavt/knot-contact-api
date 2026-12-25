"""Tests for merging duplicate wiki pages."""

from rest_framework.test import APIClient

from brain import services
from brain.models import (
    Claim,
    LogEntry,
    Source,
    WikiLink,
    WikiPage,
    WikiRevision,
)

client = APIClient()


def _create_page(title, **extra):
    payload = {"title": title, **extra}
    response = client.post("/api/brain/pages/", payload, format="json")
    assert response.status_code == 201
    return response.data


def test_merge_pages_moves_claims_links_aliases_tags_and_logs(db):
    other = _create_page("Other Page", folder="entities")
    third = _create_page("Third Page", folder="entities")
    keep = _create_page(
        "Daily Dose",
        folder="entities",
        tags=["newsletter"],
        body="Links to [[Other Page]].",
    )

    duplicate = WikiPage.objects.create(
        slug="daily-dose-2",
        title="daily dose",
        folder="entities",
        summary="Duplicate page",
        body="Reads [[Other Page]] and [[Third Page]].",
        aliases=["DD"],
        tags=["reference"],
    )
    services.sync_body_links(duplicate)

    WikiLink.objects.create(
        from_page_id=other["id"],
        to_title=duplicate.title,
        to_page=duplicate,
        origin="body",
    )
    WikiLink.objects.create(
        from_page_id=third["id"],
        to_title=duplicate.title,
        to_page=None,
        origin="body",
    )

    source = Source.objects.create(
        slug="source-one", title="Source One", raw_text="source text"
    )
    keep_claim = Claim.objects.create(
        page_id=keep["id"], source=source, text="Shared claim text."
    )
    Claim.objects.create(page=duplicate, source=source, text="Shared claim text.")
    Claim.objects.create(
        page=duplicate,
        source=source,
        text="Duplicate-only claim text.",
        status=Claim.STATUS_CONTESTED,
    )

    response = client.post(
        f"/api/brain/pages/{keep['id']}/merge/",
        {"duplicate_id": duplicate.id},
        format="json",
    )
    assert response.status_code == 200
    data = response.data
    assert data["moved_claims"] == 1
    assert data["deduped_claims"] == 1
    assert data["keep"]["id"] == keep["id"]
    assert data["duplicate"]["id"] == duplicate.id

    assert not WikiPage.objects.filter(pk=duplicate.id).exists()
    kept_page = WikiPage.objects.get(pk=keep["id"])
    assert sorted(kept_page.tags) == ["newsletter", "reference"]
    assert "daily dose" in kept_page.aliases
    assert "DD" in kept_page.aliases
    assert kept_page.title not in kept_page.aliases

    claim_texts = set(kept_page.claims.values_list("text", flat=True))
    assert claim_texts == {"Shared claim text.", "Duplicate-only claim text."}
    keep_claim.refresh_from_db()
    assert keep_claim.status == Claim.STATUS_ACTIVE
    moved_claim = kept_page.claims.get(text="Duplicate-only claim text.")
    assert moved_claim.status == Claim.STATUS_CONTESTED

    outgoing_targets = set(
        kept_page.outgoing_links.values_list("to_title", flat=True)
    )
    assert outgoing_targets == {"Other Page", "Third Page"}
    assert kept_page.outgoing_links.filter(to_title="Other Page").count() == 1

    rewritten = WikiLink.objects.get(from_page_id=other["id"])
    assert rewritten.to_page_id == keep["id"]
    assert rewritten.to_title == "Daily Dose"
    broken = WikiLink.objects.get(from_page_id=third["id"])
    assert broken.to_page_id == keep["id"]
    assert not WikiLink.objects.filter(to_page_id=duplicate.id).exists()

    revision = WikiRevision.objects.filter(page=kept_page).order_by("-id").first()
    assert revision is not None
    assert revision.edited_reason == f"merged:{duplicate.slug}"

    log = LogEntry.objects.filter(action="page_merged").first()
    assert log is not None
    assert "daily dose" in log.subject.lower()
    assert "Daily Dose" in log.subject
    assert "entities/daily-dose.md" in log.files
    assert "entities/daily-dose-2.md" in log.files

    lint = client.post("/api/brain/lint/")
    assert lint.status_code == 200
    assert not any(
        item["kind"] == "duplicate_page" for item in lint.data["items"]
    )


def test_merge_pages_validation_errors(db):
    keep = _create_page("Keep Page")
    duplicate = _create_page("Duplicate Page")

    missing = client.post(
        f"/api/brain/pages/{keep['id']}/merge/", {}, format="json"
    )
    assert missing.status_code == 400

    bad = client.post(
        f"/api/brain/pages/{keep['id']}/merge/",
        {"duplicate_id": "not-a-number"},
        format="json",
    )
    assert bad.status_code == 400

    same = client.post(
        f"/api/brain/pages/{keep['id']}/merge/",
        {"duplicate_id": keep["id"]},
        format="json",
    )
    assert same.status_code == 400
    assert "itself" in same.data["detail"]

    not_found = client.post(
        f"/api/brain/pages/{keep['id']}/merge/",
        {"duplicate_id": duplicate["id"] + 999},
        format="json",
    )
    assert not_found.status_code == 404
