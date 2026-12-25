from django.db import models
from django.utils import timezone


class Source(models.Model):
    """A raw, immutable source file (raw/ in the Obsidian vault)."""

    KIND_CHOICES = [
        ("note", "Note"),
        ("article", "Article"),
        ("transcript", "Transcript"),
        ("link", "Link"),
        ("newsletter", "Newsletter"),
    ]

    slug = models.SlugField(max_length=160, unique=True)
    title = models.CharField(max_length=200)
    url = models.URLField(blank=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="note")
    raw_text = models.TextField()
    key_points = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    captured_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"raw/{self.slug}"


class WikiPage(models.Model):
    FOLDER_CHOICES = [
        ("entities", "Entities"),
        ("concepts", "Concepts"),
        ("comparisons", "Comparisons"),
    ]

    slug = models.SlugField(max_length=160, unique=True)
    title = models.CharField(max_length=200)
    folder = models.CharField(max_length=20, choices=FOLDER_CHOICES, default="entities")
    summary = models.TextField(blank=True)
    body = models.TextField(blank=True)
    aliases = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["folder", "title"]

    def __str__(self) -> str:
        return self.title


class Claim(models.Model):
    STATUS_ACTIVE = "active"
    STATUS_CONTESTED = "contested"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_CONTESTED, "Contested"),
    ]

    page = models.ForeignKey(
        WikiPage, on_delete=models.CASCADE, related_name="claims"
    )
    source = models.ForeignKey(
        Source, on_delete=models.CASCADE, related_name="claims"
    )
    text = models.TextField()
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["page", "source", "text"], name="unique_claim_per_source"
            )
        ]

    def __str__(self) -> str:
        return self.text[:60]


class WikiLink(models.Model):
    ORIGIN_CHOICES = [
        ("ingest", "Ingest"),
        ("body", "Body wikilink"),
    ]

    from_page = models.ForeignKey(
        WikiPage, on_delete=models.CASCADE, related_name="outgoing_links"
    )
    to_page = models.ForeignKey(
        WikiPage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incoming_links",
    )
    to_title = models.CharField(max_length=200)
    origin = models.CharField(max_length=20, choices=ORIGIN_CHOICES, default="ingest")

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["from_page", "to_title"], name="unique_wikilink"
            )
        ]

    def __str__(self) -> str:
        return f"{self.from_page.slug} -> [[{self.to_title}]]"


class WikiRevision(models.Model):
    page = models.ForeignKey(
        WikiPage, on_delete=models.CASCADE, related_name="revisions"
    )
    title = models.CharField(max_length=200)
    folder = models.CharField(
        max_length=20, choices=WikiPage.FOLDER_CHOICES, default="entities"
    )
    summary = models.TextField(blank=True)
    body = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    edited_at = models.DateTimeField(default=timezone.now)
    edited_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-edited_at", "-id"]
        indexes = [
            models.Index(fields=["page", "edited_at"], name="brain_revision_page_edited_idx")
        ]


class LogEntry(models.Model):
    ACTION_CHOICES = [
        ("ingest", "Ingest"),
        ("ask", "Ask"),
        ("lint", "Lint"),
        ("page_updated", "Page updated"),
        ("page_deleted", "Page deleted"),
        ("page_merged", "Page merged"),
        ("export", "Export"),
        ("newsletter_sync", "Newsletter sync"),
        ("newsletter_daily_sync", "Newsletter daily sync"),
        ("newsletter_recorded", "Newsletter recorded"),
        ("newsletter_dismissed", "Newsletter dismissed"),
    ]

    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    subject = models.CharField(max_length=240)
    detail = models.TextField(blank=True)
    files = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.action}: {self.subject}"


class NewsletterRule(models.Model):
    """A curation rule applied to newsletter candidates after a Composio fetch."""

    KIND_SENDER = "sender"
    KIND_KEYWORD = "keyword"
    KIND_CHOICES = [
        (KIND_SENDER, "Sender"),
        (KIND_KEYWORD, "Keyword"),
    ]

    ACTION_RECORD = "record"
    ACTION_DISMISS = "dismiss"
    ACTION_CHOICES = [
        (ACTION_RECORD, "Record"),
        (ACTION_DISMISS, "Dismiss"),
    ]

    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=KIND_SENDER)
    pattern = models.CharField(max_length=200)
    action = models.CharField(
        max_length=20, choices=ACTION_CHOICES, default=ACTION_RECORD
    )
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "pattern"], name="unique_newsletter_rule"
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind}:{self.pattern} -> {self.action}"


class NewsletterSyncRun(models.Model):
    """One run of the daily newsletter sync (command or authenticated endpoint)."""

    TRIGGER_CHOICES = [
        ("command", "Management command"),
        ("endpoint", "Sync endpoint"),
    ]

    ran_at = models.DateTimeField(default=timezone.now)
    trigger = models.CharField(
        max_length=20, choices=TRIGGER_CHOICES, default="command"
    )
    fetched = models.IntegerField(default=0)
    created = models.IntegerField(default=0)
    recorded = models.IntegerField(default=0)
    rule_recorded = models.IntegerField(default=0)
    rule_dismissed = models.IntegerField(default=0)
    digest_page = models.ForeignKey(
        WikiPage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="newsletter_sync_runs",
    )

    class Meta:
        ordering = ["-ran_at", "-id"]

    def __str__(self) -> str:
        return f"{self.ran_at.isoformat()} ({self.trigger})"


class NewsletterItem(models.Model):
    """A newsletter issue captured from an inbox (Composio/Gmail) or pasted in."""

    STATUS_CANDIDATE = "candidate"
    STATUS_RECORDED = "recorded"
    STATUS_DISMISSED = "dismissed"
    STATUS_CHOICES = [
        (STATUS_CANDIDATE, "Candidate"),
        (STATUS_RECORDED, "Recorded"),
        (STATUS_DISMISSED, "Dismissed"),
    ]

    external_id = models.CharField(max_length=255, null=True, blank=True, unique=True)
    sender = models.CharField(max_length=255, blank=True)
    subject = models.CharField(max_length=255)
    received_at = models.DateTimeField(null=True, blank=True)
    snippet = models.TextField(blank=True)
    body = models.TextField(blank=True)
    url = models.CharField(max_length=500, blank=True)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_CANDIDATE
    )
    source = models.OneToOneField(
        Source,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="newsletter_item",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-received_at", "-id"]

    def __str__(self) -> str:
        return self.subject
