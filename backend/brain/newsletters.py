"""Newsletter inbox: capture newsletters and record the good ones into the wiki."""

from . import composio_client
from .models import NewsletterItem, NewsletterRule, Source
from .services import (
    broadcast_brain,
    ingest_source,
    log_entry,
    normalize_tags,
    serialize_source,
    source_path,
)


def serialize_newsletter(item: NewsletterItem) -> dict:
    return {
        "id": item.id,
        "external_id": item.external_id,
        "sender": item.sender,
        "subject": item.subject,
        "received_at": item.received_at.isoformat() if item.received_at else None,
        "snippet": item.snippet,
        "body": item.body,
        "url": item.url,
        "status": item.status,
        "source": (
            {
                "id": item.source.id,
                "slug": item.source.slug,
                "title": item.source.title,
            }
            if item.source_id and item.source
            else None
        ),
        "created_at": item.created_at.isoformat(),
    }


def upsert_newsletter(
    *,
    external_id: str | None = None,
    sender: str = "",
    subject: str = "",
    body: str = "",
    snippet: str = "",
    url: str = "",
    received_at=None,
) -> tuple[NewsletterItem, bool]:
    subject = " ".join((subject or "").split())[:255]
    sender = (sender or "").strip()[:255]
    body = (body or "").strip()
    snippet = (snippet or "").strip() or body[:280]
    if not subject:
        subject = sender or "Untitled newsletter"
    external_id = (external_id or "").strip() or None
    if external_id:
        existing = NewsletterItem.objects.filter(external_id=external_id).first()
        if existing:
            return existing, False
    item = NewsletterItem.objects.create(
        external_id=external_id,
        sender=sender,
        subject=subject,
        body=body,
        snippet=snippet[:1000],
        url=(url or "")[:500],
        received_at=received_at,
    )
    return item, True


def record_newsletter(item: NewsletterItem, *, tags=None, entities=None) -> dict:
    """Record a newsletter into raw/ and the wiki (reuses the ingest engine)."""
    if item.status == NewsletterItem.STATUS_RECORDED and item.source_id and item.source:
        return {
            "source": serialize_source(item.source),
            "key_points": item.source.key_points or [],
            "pages": [],
            "claims_created": 0,
            "links_created": 0,
            "summary": "Already recorded.",
            "newsletter": serialize_newsletter(item),
        }

    text = (item.body or item.snippet or "").strip()
    if len(text) < 20:
        raise ValueError(
            "This newsletter has too little content to record. Add its body first."
        )

    combined_tags = ["newsletter"] + normalize_tags(tags)
    result = ingest_source(
        title=item.subject or item.sender or "Newsletter",
        text=text,
        url=item.url,
        kind="newsletter",
        tags=combined_tags,
        entities=entities,
    )
    source = Source.objects.get(pk=result["source"]["id"])
    item.status = NewsletterItem.STATUS_RECORDED
    item.source = source
    item.save(update_fields=["status", "source"])

    log_entry(
        "newsletter_recorded",
        item.subject,
        detail=f"Good newsletter recorded as {source_path(source)}.",
        files=[source_path(source)],
    )
    broadcast_brain(
        "brain.newsletter_recorded",
        {"newsletter_id": item.id, "source_slug": source.slug},
    )
    result["newsletter"] = serialize_newsletter(item)
    return result


def dismiss_newsletter(item: NewsletterItem) -> dict:
    item.status = NewsletterItem.STATUS_DISMISSED
    item.save(update_fields=["status"])
    log_entry(
        "newsletter_dismissed",
        item.subject,
        detail="Dismissed from the newsletter inbox.",
    )
    broadcast_brain("brain.newsletter_dismissed", {"newsletter_id": item.id})
    return serialize_newsletter(item)


def decide_rule(item: NewsletterItem) -> NewsletterRule | None:
    """Return the first matching enabled rule for a newsletter.

    Sender rules take precedence over keyword rules; within a kind the oldest
    rule wins. Patterns match case-insensitively as substrings.
    """
    rules = list(NewsletterRule.objects.filter(enabled=True).order_by("id"))
    sender_haystack = (item.sender or "").lower()
    for rule in rules:
        if rule.kind != NewsletterRule.KIND_SENDER:
            continue
        pattern = rule.pattern.strip().lower()
        if pattern and pattern in sender_haystack:
            return rule
    text_haystack = " ".join(
        [item.subject or "", item.snippet or "", item.body or ""]
    ).lower()
    for rule in rules:
        if rule.kind != NewsletterRule.KIND_KEYWORD:
            continue
        pattern = rule.pattern.strip().lower()
        if pattern and pattern in text_haystack:
            return rule
    return None


def apply_rules(item: NewsletterItem) -> str | None:
    """Apply the matching curation rule to a candidate newsletter.

    Returns "recorded", "dismissed" or None when no rule matched.
    """
    if item.status != NewsletterItem.STATUS_CANDIDATE:
        return None
    rule = decide_rule(item)
    if rule is None:
        return None
    if rule.action == NewsletterRule.ACTION_RECORD:
        try:
            record_newsletter(item, tags=["newsletter"])
        except ValueError:
            return None
        return "recorded"
    dismiss_newsletter(item)
    return "dismissed"


def sync_newsletters_from_composio(
    *, query: str | None = None, max_results: int = 10, auto_record: bool = False
) -> dict:
    messages = composio_client.fetch_newsletters(
        query=query, max_results=max_results
    )
    created = 0
    skipped = 0
    recorded = 0
    rule_recorded = 0
    rule_dismissed = 0
    items: list[NewsletterItem] = []
    for message in messages:
        item, was_created = upsert_newsletter(
            external_id=message.get("external_id"),
            sender=message.get("sender", ""),
            subject=message.get("subject", ""),
            body=message.get("body", ""),
            snippet=message.get("snippet", ""),
            url=message.get("url", ""),
            received_at=message.get("received_at"),
        )
        if was_created:
            created += 1
        else:
            skipped += 1
        outcome = apply_rules(item)
        if outcome == "recorded":
            rule_recorded += 1
            recorded += 1
        elif outcome == "dismissed":
            rule_dismissed += 1
        elif auto_record and item.status == NewsletterItem.STATUS_CANDIDATE:
            try:
                record_newsletter(item, tags=["newsletter"])
                recorded += 1
            except ValueError:
                pass
        items.append(item)

    log_entry(
        "newsletter_sync",
        f"Fetched {len(messages)} newsletter(s) via Composio",
        detail=(
            f"{created} new, {skipped} already in the inbox, "
            f"{recorded} recorded into the wiki, {rule_dismissed} dismissed by rules."
        ),
    )
    broadcast_brain(
        "brain.newsletters_fetched",
        {"created": created, "skipped": skipped, "recorded": recorded},
    )
    return {
        "fetched": len(messages),
        "created": created,
        "skipped": skipped,
        "recorded": recorded,
        "rule_recorded": rule_recorded,
        "rule_dismissed": rule_dismissed,
        "items": [serialize_newsletter(item) for item in items],
    }
