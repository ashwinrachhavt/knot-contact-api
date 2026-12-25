"""Second-brain engine: ingest sources, answer questions, lint the wiki.

The implementation follows Karpathy's LLM Wiki pattern: raw sources are kept
immutable (with provenance), wiki pages are synthesized from claims, every link
is explicit, and every action appends to the log. It is deterministic and needs
no model provider so it can run in tests and local dev.
"""

import io
import json
import re
import zipfile
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from core.realtime import BRAIN_GROUP, broadcast

from .models import (
    Claim,
    LogEntry,
    NewsletterItem,
    Source,
    WikiLink,
    WikiPage,
    WikiRevision,
)

STOPWORDS = {
    "a", "about", "after", "again", "all", "also", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "between", "both", "but",
    "by", "can", "could", "did", "do", "does", "doing", "don", "down", "during",
    "each", "few", "for", "from", "further", "had", "has", "have", "having", "he",
    "her", "here", "hers", "herself", "him", "himself", "his", "how", "i", "if",
    "in", "into", "is", "it", "its", "itself", "just", "me", "more", "most", "my",
    "myself", "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or",
    "other", "our", "ours", "ourselves", "out", "over", "own", "same", "she",
    "should", "so", "some", "such", "than", "that", "the", "their", "theirs",
    "them", "themselves", "then", "there", "these", "they", "this", "those",
    "through", "to", "too", "under", "until", "up", "very", "was", "we", "were",
    "what", "when", "where", "which", "while", "who", "whom", "why", "will", "with",
    "would", "you", "your", "yours", "yourself", "yourselves",
}

ENTITY_STOPWORDS = {
    "The", "This", "That", "These", "Those", "And", "But", "Or", "For", "With",
    "From", "When", "What", "Why", "How", "Who", "Where", "Then", "Than", "They",
    "Their", "There", "Here", "His", "Her", "Its", "Our", "Your", "My", "All",
    "Any", "Each", "Every", "Some", "Most", "Many", "Few", "One", "Two", "Three",
    "Also", "After", "Before", "Because", "While", "If", "In", "On", "At", "To",
    "Of", "As", "By", "It", "Is", "Are", "Was", "Were", "Be", "Been", "Being",
    "We", "You", "He", "She", "I", "A", "An", "Not", "No", "Never", "Yes", "Source",
    "Raw", "Wiki", "Obsidian", "Ingest", "Ask", "Lint", "Links", "Log", "Schema",
    "Folders", "Edges", "Clash", "Stale", "Lint", "First", "Run", "Start", "Setup",
    "Role", "Interview", "Intake", "Daily", "Weekly", "Rules", "PROMPT",
}

TAG_SCHEMA = [
    "idea",
    "research",
    "person",
    "company",
    "tool",
    "project",
    "meeting",
    "reading",
    "reference",
    "contact",
    "concept",
    "decision",
    "newsletter",
]

WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+)(?:[|#][^\[\]]*)?\]\]")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9'-]*")
ENTITY_RE = re.compile(r"\b([A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9]+){0,3})\b")
NEGATION_RE = re.compile(
    r"\b(not|never|no|isn't|aren't|doesn't|don't|cannot|can't|won't|without)\b", re.I
)
LIST_PREFIX_RE = re.compile(r"^\s*(?:[-*•]+|\d+[.)])\s+")
HEADING_PREFIX_RE = re.compile(r"^#+\s*")


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def tokenize(text: str) -> list[str]:
    return [
        token
        for token in TOKEN_RE.findall((text or "").lower())
        if token not in STOPWORDS and len(token) > 2
    ]


def split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for candidate in SENTENCE_SPLIT_RE.split((text or "").replace("\r", "\n")):
        cleaned = LIST_PREFIX_RE.sub("", candidate)
        cleaned = HEADING_PREFIX_RE.sub("", cleaned)
        cleaned = " ".join(cleaned.split()).strip()
        if len(cleaned) < 20 or len(cleaned) > 500:
            continue
        sentences.append(cleaned)
    return sentences


def pick_key_points(text: str, limit: int = 3) -> list[str]:
    sentences = split_sentences(text)
    if not sentences:
        return []
    scored = []
    for index, sentence in enumerate(sentences):
        tokens = tokenize(sentence)
        if not tokens:
            continue
        score = min(len(tokens), 30) + (5 if 8 <= len(tokens) <= 24 else 0)
        score -= index * 0.1
        scored.append((score, index, sentence))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[:limit], key=lambda item: item[1])
    return [sentence for _, _, sentence in chosen]


def normalize_tags(tags) -> list[str]:
    if isinstance(tags, str):
        raw = tags.split(",")
    elif isinstance(tags, (list, tuple, set)):
        raw = list(tags)
    else:
        raw = []
    normalized: list[str] = []
    for tag in raw:
        cleaned = re.sub(r"[^a-z0-9_-]+", "-", str(tag).strip().lower()).strip("-")
        if cleaned and cleaned not in normalized:
            normalized.append(cleaned)
    return normalized[:8]


def unique_slug(model, value: str) -> str:
    base = slugify(value)[:120] or "item"
    candidate = base
    index = 2
    while model.objects.filter(slug=candidate).exists():
        suffix = f"-{index}"
        candidate = f"{base[: 120 - len(suffix)]}{suffix}"
        index += 1
    return candidate


def extract_entities(text: str, title: str = "", limit: int = 4) -> list[str]:
    counts: dict[str, int] = {}
    canonical: dict[str, str] = {}
    for match in ENTITY_RE.finditer(text or ""):
        phrase = match.group(1).strip().strip("'s").strip()
        if len(phrase) < 3:
            continue
        if phrase.split()[0] in ENTITY_STOPWORDS:
            continue
        key = phrase.lower()
        counts[key] = counts.get(key, 0) + 1
        canonical.setdefault(key, phrase)

    title_lower = (title or "").lower()
    ranked = []
    for key, count in counts.items():
        phrase = canonical[key]
        in_title = key in title_lower
        if count >= 2 or (in_title and len(phrase) >= 3) or len(phrase.split()) >= 2:
            ranked.append((count + (2 if in_title else 0), phrase))
    ranked.sort(key=lambda item: (-item[0], item[1].lower()))

    results: list[str] = []
    seen: set[str] = set()
    for _, phrase in ranked:
        lowered = phrase.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        results.append(phrase)
        if len(results) >= limit:
            break
    return results


def infer_folder(title: str, default: str = "entities") -> str:
    if re.search(r"\bvs\.?\b|\bversus\b", title or "", re.I):
        return "comparisons"
    return default


# ---------------------------------------------------------------------------
# Serialization helpers (plain dicts so services stay usable outside DRF)
# ---------------------------------------------------------------------------


def source_path(source: Source) -> str:
    return f"raw/{source.slug}.md"


def page_path(page: WikiPage) -> str:
    return f"{page.folder}/{page.slug}.md"


def serialize_page_ref(page: WikiPage) -> dict:
    return {
        "id": page.id,
        "slug": page.slug,
        "title": page.title,
        "folder": page.folder,
    }


def serialize_source(source: Source) -> dict:
    return {
        "id": source.id,
        "slug": source.slug,
        "title": source.title,
        "url": source.url,
        "kind": source.kind,
        "raw_text": source.raw_text,
        "key_points": source.key_points or [],
        "tags": source.tags or [],
        "captured_at": source.captured_at.isoformat(),
        "created_at": source.created_at.isoformat(),
        "claim_count": source.claims.count(),
    }


def serialize_log_entry(entry: LogEntry) -> dict:
    return {
        "id": entry.id,
        "action": entry.action,
        "subject": entry.subject,
        "detail": entry.detail,
        "files": entry.files or [],
        "created_at": entry.created_at.isoformat(),
    }


def serialize_page_summary(page: WikiPage) -> dict:
    return {
        "id": page.id,
        "slug": page.slug,
        "title": page.title,
        "folder": page.folder,
        "summary": page.summary,
        "tags": page.tags or [],
        "claim_count": page.claims.count(),
        "updated_at": page.updated_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Wiki graph helpers
# ---------------------------------------------------------------------------


def find_existing_page(title: str) -> WikiPage | None:
    """Search the index before creating a page so one entity gets one page."""
    cleaned = " ".join((title or "").split()).strip()
    if not cleaned:
        return None
    slug = slugify(cleaned)
    if slug:
        page = WikiPage.objects.filter(slug=slug).first()
        if page:
            return page
    page = WikiPage.objects.filter(title__iexact=cleaned).first()
    if page:
        return page
    lowered = cleaned.lower()
    for candidate in WikiPage.objects.exclude(aliases=[]):
        aliases = [str(alias).lower() for alias in (candidate.aliases or [])]
        if lowered in aliases:
            return candidate
    return None


def page_mentioned(page: WikiPage, text: str) -> bool:
    haystack = (text or "").lower()
    if not haystack:
        return False
    names = [page.title] + list(page.aliases or [])
    for name in names:
        cleaned = str(name).strip().lower()
        if len(cleaned) >= 3 and cleaned in haystack:
            return True
    return False


def link_pages(a: WikiPage, b: WikiPage) -> int:
    """Create reciprocal wikilinks between two pages; returns links created."""
    if a.id == b.id:
        return 0
    created = 0
    for source_page, target_page in ((a, b), (b, a)):
        link = WikiLink.objects.filter(
            from_page=source_page, to_title=target_page.title
        ).first()
        if link is None:
            WikiLink.objects.create(
                from_page=source_page,
                to_title=target_page.title,
                to_page=target_page,
                origin="ingest",
            )
            created += 1
        elif link.to_page_id is None:
            link.to_page = target_page
            link.save(update_fields=["to_page"])
    return created


def resolve_broken_links() -> int:
    resolved = 0
    for link in WikiLink.objects.filter(to_page__isnull=True).select_related("from_page"):
        target = find_existing_page(link.to_title)
        if target and target.id != link.from_page_id:
            link.to_page = target
            link.save(update_fields=["to_page"])
            resolved += 1
    return resolved


def sync_body_links(page: WikiPage) -> None:
    """Parse [[wikilinks]] from a page body and keep outgoing link rows in sync."""
    raw_targets = WIKILINK_RE.findall(
        (page.body or "") + "\n" + (page.summary or "")
    )
    targets: list[str] = []
    seen: set[str] = set()
    for raw_target in raw_targets:
        title = " ".join(raw_target.split()).strip()
        if not title:
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        targets.append(title)

    existing = {
        link.to_title.lower(): link
        for link in page.outgoing_links.filter(origin="body")
    }
    keep: set[str] = set()
    for title in targets:
        key = title.lower()
        resolved = find_existing_page(title)
        to_page = resolved if (resolved and resolved.id != page.id) else None
        link = existing.get(key)
        if link is not None:
            link.to_title = title
            link.to_page = to_page
            link.save(update_fields=["to_title", "to_page"])
        else:
            WikiLink.objects.create(
                from_page=page, to_title=title, to_page=to_page, origin="body"
            )
        keep.add(key)

    for key, link in existing.items():
        if key not in keep:
            link.delete()


@transaction.atomic
def merge_pages(keep: WikiPage, duplicate: WikiPage) -> dict:
    """Merge a duplicate page into the kept page.

    Moves claims, links, aliases and tags to the kept page, rewrites incoming
    links, deletes the duplicate, records a revision and logs the merge.
    """
    if keep.pk == duplicate.pk:
        raise ValueError("A page cannot be merged into itself.")

    moved_claims = 0
    deduped_claims = 0
    existing_claims = {
        (claim.source_id, claim.text): claim for claim in keep.claims.all()
    }
    for claim in list(duplicate.claims.all()):
        key = (claim.source_id, claim.text)
        existing = existing_claims.get(key)
        if existing is not None:
            if (
                claim.status == Claim.STATUS_CONTESTED
                and existing.status != Claim.STATUS_CONTESTED
            ):
                existing.status = Claim.STATUS_CONTESTED
                existing.save(update_fields=["status"])
            claim.delete()
            deduped_claims += 1
            continue
        claim.page = keep
        claim.save(update_fields=["page"])
        existing_claims[key] = claim
        moved_claims += 1

    tags = sorted(set(keep.tags or []) | set(duplicate.tags or []))
    aliases = list(keep.aliases or [])
    for alias in [duplicate.title, *(duplicate.aliases or [])]:
        cleaned = " ".join(str(alias).split()).strip()
        if (
            cleaned
            and cleaned.lower() != keep.title.lower()
            and cleaned not in aliases
        ):
            aliases.append(cleaned[:200])
    keep.tags = tags
    keep.aliases = aliases

    rewritten_links = 0

    for link in list(
        WikiLink.objects.filter(to_page=duplicate).select_related("from_page")
    ):
        source_page = link.from_page
        if source_page.pk in {keep.pk, duplicate.pk}:
            continue
        if WikiLink.objects.filter(
            from_page=source_page, to_title=keep.title
        ).exists():
            link.delete()
        else:
            link.to_page = keep
            link.to_title = keep.title
            link.save(update_fields=["to_page", "to_title"])
        rewritten_links += 1

    for link in list(WikiLink.objects.filter(from_page=duplicate)):
        if link.to_page_id in {keep.pk, duplicate.pk}:
            link.delete()
            continue
        existing = WikiLink.objects.filter(
            from_page=keep, to_title=link.to_title
        ).first()
        if existing is not None:
            if existing.to_page_id is None and link.to_page_id is not None:
                existing.to_page = link.to_page
                existing.save(update_fields=["to_page"])
            link.delete()
            rewritten_links += 1
            continue
        link.from_page = keep
        link.save(update_fields=["from_page"])
        rewritten_links += 1

    WikiLink.objects.filter(from_page=keep, to_page=duplicate).delete()
    WikiLink.objects.filter(from_page=keep, to_title=duplicate.title).delete()
    WikiLink.objects.filter(from_page=duplicate).delete()

    duplicate_id = duplicate.pk
    duplicate_slug = duplicate.slug
    duplicate_title = duplicate.title
    duplicate_path = page_path(duplicate)

    keep.save()

    duplicate.delete()

    for link in WikiLink.objects.filter(to_page__isnull=True):
        resolved = find_existing_page(link.to_title)
        if (
            resolved is not None
            and resolved.pk == keep.pk
            and resolved.pk != link.from_page_id
        ):
            link.to_page = resolved
            link.save(update_fields=["to_page"])
            rewritten_links += 1

    revision = record_revision(keep, f"merged:{duplicate_slug}"[:200])
    log_entry(
        "page_merged",
        f"Merged {duplicate_title} into {keep.title}",
        detail=(
            f"Moved {moved_claims} claim(s), deduped {deduped_claims} claim(s), "
            f"rewrote {rewritten_links} link(s), merged tags and aliases."
        ),
        files=[page_path(keep), duplicate_path],
    )
    broadcast_brain(
        "brain.page_merged",
        {"keep_slug": keep.slug, "duplicate_slug": duplicate_slug},
    )
    return {
        "keep": serialize_page_ref(keep),
        "duplicate": {
            "id": duplicate_id,
            "slug": duplicate_slug,
            "title": duplicate_title,
        },
        "moved_claims": moved_claims,
        "deduped_claims": deduped_claims,
        "rewritten_links": rewritten_links,
        "tags": keep.tags,
        "aliases": keep.aliases,
        "revision_id": revision.id,
    }


# ---------------------------------------------------------------------------
# Revision + log helpers
# ---------------------------------------------------------------------------


def record_revision(page: WikiPage, reason: str) -> WikiRevision:
    return WikiRevision.objects.create(
        page=page,
        title=page.title,
        folder=page.folder,
        summary=page.summary,
        body=page.body,
        tags=page.tags or [],
        edited_reason=reason[:200],
    )


def log_entry(action: str, subject: str, detail: str = "", files=None) -> LogEntry:
    return LogEntry.objects.create(
        action=action,
        subject=(subject or "untitled")[:240],
        detail=detail or "",
        files=[str(path) for path in (files or [])],
    )


def broadcast_brain(event_type: str, payload: dict) -> None:
    broadcast(BRAIN_GROUP, event_type, payload)


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------


def find_conflicts(page: WikiPage, text: str, source: Source) -> list[Claim]:
    new_tokens = set(tokenize(text))
    if len(new_tokens) < 3:
        return []
    new_negated = bool(NEGATION_RE.search(text))
    conflicts: list[Claim] = []
    for claim in page.claims.select_related("source").exclude(source=source):
        other_tokens = set(tokenize(claim.text))
        if len(other_tokens) < 3:
            continue
        if bool(NEGATION_RE.search(claim.text)) == new_negated:
            continue
        union = new_tokens | other_tokens
        overlap = len(new_tokens & other_tokens) / max(len(union), 1)
        if overlap >= 0.45:
            conflicts.append(claim)
    return conflicts


@transaction.atomic
def ingest_source(
    *,
    title: str,
    text: str,
    url: str = "",
    kind: str = "note",
    tags=None,
    entities=None,
) -> dict:
    title = " ".join((title or "").split()).strip()
    text = (text or "").strip()
    if not title:
        raise ValueError("A title is required to ingest a source.")
    if len(text) < 20:
        raise ValueError("The source text is too short. Paste at least a paragraph.")

    valid_kinds = {choice[0] for choice in Source.KIND_CHOICES}
    normalized_tags = normalize_tags(tags)
    source = Source.objects.create(
        slug=unique_slug(Source, title),
        title=title[:200],
        url=(url or "").strip()[:200],
        kind=kind if kind in valid_kinds else "note",
        raw_text=text,
        key_points=pick_key_points(text),
        tags=normalized_tags,
    )

    requested = [str(item).strip() for item in (entities or []) if str(item).strip()]
    detected = extract_entities(text, title)
    names = requested or detected
    fallback = not names
    if fallback:
        names = [title]

    resolved: list[tuple[WikiPage, bool]] = []
    seen_page_ids: set[int] = set()
    for name in names[:5]:
        page = find_existing_page(name)
        created = False
        if page is None:
            page = WikiPage.objects.create(
                slug=unique_slug(WikiPage, name),
                title=name[:200],
                folder=infer_folder(
                    name, default="concepts" if fallback else "entities"
                ),
                tags=list(normalized_tags),
            )
            created = True
        if page.id in seen_page_ids:
            continue
        seen_page_ids.add(page.id)
        resolved.append((page, created))

    resolve_broken_links()

    sentences = split_sentences(text)
    claims_created = 0
    for page, _ in resolved:
        page_sentences = [s for s in sentences if page_mentioned(page, s)][:3]
        if not page_sentences and sentences:
            page_sentences = sentences[:1]
        for sentence in page_sentences:
            claim_text = sentence[:400]
            if Claim.objects.filter(
                page=page, source=source, text=claim_text
            ).exists():
                continue
            status = Claim.STATUS_ACTIVE
            conflicts = find_conflicts(page, claim_text, source)
            if conflicts:
                status = Claim.STATUS_CONTESTED
                Claim.objects.filter(
                    id__in=[claim.id for claim in conflicts]
                ).update(status=Claim.STATUS_CONTESTED)
            Claim.objects.create(
                page=page, source=source, text=claim_text, status=status
            )
            claims_created += 1

    for page, _ in resolved:
        changed = False
        if not page.summary:
            first_claim = page.claims.order_by("-created_at", "-id").first()
            if first_claim:
                page.summary = first_claim.text[:400]
                changed = True
        if normalized_tags:
            merged = sorted(set(page.tags or []) | set(normalized_tags))
            if merged != sorted(page.tags or []):
                page.tags = merged
                changed = True
        if changed:
            page.save()

    touched_ids = {page.id for page, _ in resolved}
    others = [
        candidate
        for candidate in WikiPage.objects.exclude(id__in=touched_ids)
        if page_mentioned(candidate, text) or page_mentioned(candidate, title)
    ]

    links_created = 0
    for index, (page, _) in enumerate(resolved):
        for other_index, (other, _) in enumerate(resolved):
            if other_index != index:
                links_created += link_pages(page, other)
        for other in others:
            links_created += link_pages(page, other)

    for page, created in resolved:
        record_revision(page, "created" if created else f"ingest:{source.slug}")

    key_points = source.key_points or []
    detail = f"Recorded {source_path(source)} with {claims_created} claim(s)."
    if key_points:
        detail += " Key points: " + " | ".join(key_points)[:600]
    files = [source_path(source)] + [page_path(page) for page, _ in resolved]
    log_entry("ingest", source.title, detail=detail, files=files)
    broadcast_brain(
        "brain.ingested",
        {
            "source_id": source.id,
            "source_slug": source.slug,
            "pages": [page.slug for page, _ in resolved],
        },
    )

    return {
        "source": serialize_source(source),
        "key_points": key_points,
        "pages": [
            {"page": serialize_page_ref(page), "created": created}
            for page, created in resolved
        ],
        "claims_created": claims_created,
        "links_created": links_created,
        "summary": detail,
    }


# ---------------------------------------------------------------------------
# Ask
# ---------------------------------------------------------------------------


@transaction.atomic
def ask_question(question: str) -> dict:
    question = " ".join((question or "").split()).strip()
    if not question:
        raise ValueError("A question is required.")
    terms = tokenize(question)
    term_set = set(terms)

    scored: list[tuple[int, Claim]] = []
    if term_set:
        for claim in Claim.objects.select_related("page", "source"):
            claim_tokens = set(tokenize(claim.text))
            page_tokens = set(
                tokenize(
                    f"{claim.page.title} {claim.page.summary} {claim.page.body}"
                )
            )
            overlap = len(term_set & claim_tokens)
            page_overlap = len(term_set & page_tokens)
            if overlap == 0 and page_overlap == 0:
                continue
            score = overlap * 3 + page_overlap * 2
            if claim.status == Claim.STATUS_ACTIVE:
                score += 1
            scored.append((score, claim))
    scored.sort(key=lambda item: (-item[0], item[1].id))

    top = [claim for _, claim in scored[:4]]
    if not top:
        missing = (
            f"Nothing in the wiki answers \"{question}\" yet. "
            f"Ingest a source about {', '.join(terms[:3]) or 'this topic'} to fill the gap."
        )
        log_entry("ask", question, detail="No matching claims; reported a gap.")
        broadcast_brain("brain.asked", {"answered": False})
        return {
            "question": question,
            "answer": "",
            "citations": [],
            "missing": missing,
            "confidence": "none",
        }

    lines: list[str] = []
    citations: list[dict] = []
    source_ids: set[int] = set()
    for claim in top:
        marker = (
            " (contested — sources disagree)"
            if claim.status == Claim.STATUS_CONTESTED
            else ""
        )
        lines.append(
            f"• {claim.text}{marker} — [[{claim.page.title}]] ([[raw/{claim.source.slug}]])"
        )
        source_ids.add(claim.source_id)
        citations.append(
            {
                "claim_id": claim.id,
                "claim": claim.text,
                "status": claim.status,
                "page_id": claim.page_id,
                "page_slug": claim.page.slug,
                "page_title": claim.page.title,
                "source_id": claim.source_id,
                "source_slug": claim.source.slug,
                "source_title": claim.source.title,
            }
        )

    answer = (
        f"From {len(source_ids)} source(s) in the wiki:\n" + "\n".join(lines)
    )
    best_score = scored[0][0]
    confidence = "high" if best_score >= 6 else "medium"
    log_entry(
        "ask",
        question,
        detail=f"Answered from {len(citations)} claim(s) across {len(source_ids)} source(s).",
        files=[page_path(claim.page) for claim in top],
    )
    broadcast_brain("brain.asked", {"answered": True, "citations": len(citations)})
    return {
        "question": question,
        "answer": answer,
        "citations": citations,
        "missing": "",
        "confidence": confidence,
    }


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------


def _finding(
    kind: str,
    severity: str,
    message: str,
    suggested_fix: str,
    page: WikiPage | None = None,
) -> dict:
    return {
        "kind": kind,
        "severity": severity,
        "page_id": page.id if page else None,
        "page_title": page.title if page else None,
        "message": message,
        "suggested_fix": suggested_fix,
    }


@transaction.atomic
def run_lint() -> dict:
    findings: list[dict] = []
    pages = list(
        WikiPage.objects.prefetch_related(
            "claims__source", "outgoing_links__to_page", "incoming_links"
        )
    )
    stale_cutoff = timezone.now() - timedelta(days=90)

    for page in pages:
        outgoing = list(page.outgoing_links.all())
        incoming = list(page.incoming_links.all())
        claims = list(page.claims.all())

        if len(incoming) == 0:
            findings.append(
                _finding(
                    "orphan_page",
                    "warn",
                    f"Nobody links to \"{page.title}\".",
                    "Add a [[wikilink]] from a related page so it is not an orphan.",
                    page,
                )
            )

        if len(outgoing) < 2:
            findings.append(
                _finding(
                    "underlinked_page",
                    "warn",
                    f"\"{page.title}\" links to {len(outgoing)} page(s); the schema asks for at least 2.",
                    "Link at least two related pages, and make sure they link back.",
                    page,
                )
            )

        for link in outgoing:
            if link.to_page_id is None:
                continue
            reciprocal = WikiLink.objects.filter(
                from_page_id=link.to_page_id, to_page_id=page.id
            ).exists()
            if not reciprocal:
                findings.append(
                    _finding(
                        "one_way_link",
                        "warn",
                        f"\"{page.title}\" links to \"{link.to_page.title}\" but not the other way back.",
                        f"Add a [[{page.title}]] link on \"{link.to_page.title}\".",
                        page,
                    )
                )

        contested = [claim for claim in claims if claim.status == Claim.STATUS_CONTESTED]
        if contested:
            finding = _finding(
                "contested_page",
                "warn",
                f"\"{page.title}\" has {len(contested)} contested claim(s) from different sources.",
                "Compare the cited raw sources and keep the stronger claim, or mark the disagreement on the page.",
                page,
            )
            finding["claims"] = [
                {
                    "claim_id": claim.id,
                    "text": claim.text,
                    "source_id": claim.source_id,
                    "source_slug": claim.source.slug,
                    "page_id": page.id,
                    "page_title": page.title,
                }
                for claim in contested
            ]
            findings.append(finding)

        if not claims:
            findings.append(
                _finding(
                    "missing_claims",
                    "warn",
                    f"\"{page.title}\" has no claims backed by a raw source.",
                    "Ingest a source that states something concrete about this page.",
                    page,
                )
            )
        else:
            newest_source = max(claim.source.created_at for claim in claims)
            if (
                newest_source - page.updated_at > timedelta(days=90)
                or page.updated_at < stale_cutoff
            ):
                findings.append(
                    _finding(
                        "stale_page",
                        "warn",
                        f"\"{page.title}\" is more than 90 days behind its newest source.",
                        "Re-read the newest raw source and refresh the page claims.",
                        page,
                    )
                )

        unknown_tags = [
            str(tag) for tag in (page.tags or []) if str(tag).lower() not in TAG_SCHEMA
        ]
        if unknown_tags:
            findings.append(
                _finding(
                    "tag_outside_schema",
                    "info",
                    f"\"{page.title}\" uses tag(s) outside the schema: {', '.join(unknown_tags)}.",
                    f"Replace them with tags from: {', '.join(TAG_SCHEMA)}.",
                    page,
                )
            )

    for link in WikiLink.objects.filter(to_page__isnull=True).select_related("from_page"):
        lowered = link.to_title.lower()
        if lowered.startswith("raw/"):
            if Source.objects.filter(slug__iexact=link.to_title[4:]).exists():
                continue
        findings.append(
            _finding(
                "broken_link",
                "error",
                f"[[{link.to_title}]] on \"{link.from_page.title}\" points to a missing page.",
                "Create the page or remove the link.",
                link.from_page,
            )
        )

    seen_titles: dict[str, WikiPage] = {}
    for page in pages:
        key = re.sub(r"[^a-z0-9]+", "", page.title.lower())
        if not key:
            continue
        if key in seen_titles:
            keep_page = seen_titles[key]
            finding = _finding(
                "duplicate_page",
                "warn",
                f"\"{page.title}\" duplicates \"{keep_page.title}\".",
                "Merge them into one page before the graph splits in two.",
                page,
            )
            finding["keep_page_id"] = keep_page.id
            finding["keep_page_title"] = keep_page.title
            finding["duplicate_page_id"] = page.id
            finding["duplicate_page_title"] = page.title
            findings.append(finding)
        else:
            seen_titles[key] = page

    errors = sum(1 for finding in findings if finding["severity"] == "error")
    warnings = sum(1 for finding in findings if finding["severity"] == "warn")
    summary = {
        "errors": errors,
        "warnings": warnings,
        "findings": len(findings),
        "pages_checked": len(pages),
    }
    log_entry(
        "lint",
        "Lint run",
        detail=f"{len(findings)} finding(s): {errors} error(s), {warnings} warning(s).",
    )
    broadcast_brain("brain.linted", {"findings": len(findings), "errors": errors})
    return {"summary": summary, "items": findings}


# ---------------------------------------------------------------------------
# Graph, index, export (Obsidian-style markdown)
# ---------------------------------------------------------------------------


def build_graph() -> dict:
    nodes = []
    slug_by_id = {}
    for page in WikiPage.objects.prefetch_related("claims", "outgoing_links", "incoming_links"):
        slug_by_id[page.id] = page.slug
        nodes.append(
            {
                "id": page.id,
                "slug": page.slug,
                "title": page.title,
                "folder": page.folder,
                "claim_count": page.claims.count(),
                "link_count": page.outgoing_links.count() + page.incoming_links.count(),
            }
        )
    edges: list[dict] = []
    seen_pairs: set[tuple[str, str]] = set()
    for link in WikiLink.objects.filter(to_page__isnull=False):
        source_slug = slug_by_id.get(link.from_page_id)
        target_slug = slug_by_id.get(link.to_page_id)
        if not source_slug or not target_slug or source_slug == target_slug:
            continue
        pair = tuple(sorted((source_slug, target_slug)))
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        edges.append({"source": pair[0], "target": pair[1]})
    return {"nodes": nodes, "edges": edges}


def build_index() -> dict:
    pages = list(
        WikiPage.objects.prefetch_related("claims", "outgoing_links", "incoming_links")
    )
    folders: dict[str, list[dict]] = {folder: [] for folder, _ in WikiPage.FOLDER_CHOICES}
    tags: set[str] = set()
    for page in pages:
        folders.setdefault(page.folder, []).append(serialize_page_summary(page))
        tags.update(str(tag) for tag in (page.tags or []))
    return {
        "folders": folders,
        "tags": sorted(tags),
        "stats": {
            "pages": len(pages),
            "sources": Source.objects.count(),
            "claims": Claim.objects.count(),
            "links": WikiLink.objects.filter(to_page__isnull=False).count(),
            "log_entries": LogEntry.objects.count(),
            "newsletters": NewsletterItem.objects.count(),
            "recorded_newsletters": NewsletterItem.objects.filter(
                status=NewsletterItem.STATUS_RECORDED
            ).count(),
        },
        "recent_log": [serialize_log_entry(entry) for entry in LogEntry.objects.all()[:10]],
    }


def _yaml_frontmatter(properties: dict) -> str:
    lines = ["---"]
    for key, value in properties.items():
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines)


def render_source_markdown(source: Source) -> str:
    frontmatter = _yaml_frontmatter(
        {
            "title": source.title,
            "slug": source.slug,
            "kind": source.kind,
            "url": source.url,
            "tags": source.tags or [],
            "captured_at": source.captured_at.isoformat(),
            "read_only": True,
        }
    )
    return f"{frontmatter}\n\n# {source.title}\n\n{source.raw_text}\n"


def render_page_markdown(page: WikiPage) -> str:
    frontmatter = _yaml_frontmatter(
        {
            "title": page.title,
            "slug": page.slug,
            "folder": page.folder,
            "tags": page.tags or [],
            "aliases": page.aliases or [],
            "updated_at": page.updated_at.isoformat(),
        }
    )
    lines = [frontmatter, "", f"# {page.title}", ""]
    if page.summary:
        lines.extend([f"> {page.summary}", ""])
    if page.body:
        lines.extend([page.body.strip(), ""])

    lines.append("## Claims")
    claims = list(page.claims.select_related("source"))
    if claims:
        for claim in claims:
            marker = " _(contested)_" if claim.status == Claim.STATUS_CONTESTED else ""
            lines.append(
                f"- {claim.text}{marker} (source: [[raw/{claim.source.slug}]])"
            )
    else:
        lines.append("- _No claims recorded yet._")
    lines.append("")

    lines.append("## Links")
    outgoing = list(page.outgoing_links.select_related("to_page"))
    if outgoing:
        for link in outgoing:
            lines.append(f"- [[{link.to_title}]]")
    else:
        lines.append("- _No outgoing links yet._")
    lines.append("")

    lines.append("## Backlinks")
    incoming = list(page.incoming_links.select_related("from_page"))
    if incoming:
        for link in incoming:
            lines.append(f"- [[{link.from_page.title}]]")
    else:
        lines.append("- _No backlinks yet._")
    lines.append("")
    return "\n".join(lines)


def render_log_markdown() -> str:
    lines = ["# Second brain log", ""]
    for entry in LogEntry.objects.all():
        files = ", ".join(entry.files or [])
        lines.append(
            f"- {entry.created_at.isoformat()} | {entry.action} | {entry.subject} | {files}"
        )
    lines.append("")
    return "\n".join(lines)


@transaction.atomic
def build_vault_zip() -> bytes:
    buffer = io.BytesIO()
    sources = list(Source.objects.all())
    pages = list(
        WikiPage.objects.prefetch_related(
            "claims__source", "outgoing_links__to_page", "incoming_links__from_page"
        )
    )
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for source in sources:
            archive.writestr(source_path(source), render_source_markdown(source))
        for page in pages:
            archive.writestr(page_path(page), render_page_markdown(page))
        archive.writestr("brain.log.md", render_log_markdown())
    log_entry(
        "export",
        "Obsidian vault export",
        detail=f"{len(sources)} source(s) and {len(pages)} page(s).",
        files=["brain.log.md"],
    )
    return buffer.getvalue()
