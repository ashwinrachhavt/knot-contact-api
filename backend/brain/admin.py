from django.contrib import admin

from .models import (
    Claim,
    LogEntry,
    NewsletterItem,
    NewsletterRule,
    NewsletterSyncRun,
    Source,
    WikiLink,
    WikiPage,
    WikiRevision,
)


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "kind", "captured_at")
    search_fields = ("title", "slug", "raw_text")


@admin.register(WikiPage)
class WikiPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "folder", "updated_at")
    list_filter = ("folder",)
    search_fields = ("title", "slug", "summary")


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ("page", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("text",)


@admin.register(WikiLink)
class WikiLinkAdmin(admin.ModelAdmin):
    list_display = ("from_page", "to_title", "to_page", "origin")
    list_filter = ("origin",)


@admin.register(WikiRevision)
class WikiRevisionAdmin(admin.ModelAdmin):
    list_display = ("page", "edited_at", "edited_reason")


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    list_display = ("action", "subject", "created_at")
    list_filter = ("action",)


@admin.register(NewsletterItem)
class NewsletterItemAdmin(admin.ModelAdmin):
    list_display = ("subject", "sender", "status", "received_at")
    list_filter = ("status",)
    search_fields = ("subject", "sender", "body")


@admin.register(NewsletterRule)
class NewsletterRuleAdmin(admin.ModelAdmin):
    list_display = ("kind", "pattern", "action", "enabled")
    list_filter = ("kind", "action", "enabled")
    search_fields = ("pattern",)


@admin.register(NewsletterSyncRun)
class NewsletterSyncRunAdmin(admin.ModelAdmin):
    list_display = ("ran_at", "trigger", "fetched", "recorded", "digest_page")
    list_filter = ("trigger",)
