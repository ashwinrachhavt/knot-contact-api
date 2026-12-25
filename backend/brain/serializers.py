from rest_framework import serializers

from . import services
from .models import (
    Claim,
    LogEntry,
    NewsletterItem,
    NewsletterRule,
    Source,
    WikiPage,
    WikiRevision,
)


class SourceSerializer(serializers.ModelSerializer):
    claim_count = serializers.SerializerMethodField()

    class Meta:
        model = Source
        fields = [
            "id",
            "slug",
            "title",
            "url",
            "kind",
            "raw_text",
            "key_points",
            "tags",
            "captured_at",
            "created_at",
            "claim_count",
        ]

    def get_claim_count(self, obj):
        return obj.claims.count()


class PageRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = WikiPage
        fields = ["id", "slug", "title", "folder"]


class ClaimSerializer(serializers.ModelSerializer):
    source = serializers.SerializerMethodField()

    class Meta:
        model = Claim
        fields = ["id", "text", "status", "created_at", "source"]

    def get_source(self, obj):
        return {
            "id": obj.source.id,
            "slug": obj.source.slug,
            "title": obj.source.title,
        }


class WikiPageSerializer(serializers.ModelSerializer):
    claims = serializers.SerializerMethodField()
    outgoing_links = serializers.SerializerMethodField()
    incoming_links = serializers.SerializerMethodField()
    claim_count = serializers.SerializerMethodField()

    class Meta:
        model = WikiPage
        fields = [
            "id",
            "slug",
            "title",
            "folder",
            "summary",
            "body",
            "aliases",
            "tags",
            "created_at",
            "updated_at",
            "claims",
            "outgoing_links",
            "incoming_links",
            "claim_count",
        ]

    def get_claims(self, obj):
        claims = obj.claims.select_related("source").all()
        return ClaimSerializer(claims, many=True).data

    def get_claim_count(self, obj):
        return obj.claims.count()

    def get_outgoing_links(self, obj):
        links = []
        for link in obj.outgoing_links.select_related("to_page").all():
            links.append(
                {
                    "id": link.id,
                    "to_title": link.to_title,
                    "origin": link.origin,
                    "broken": link.to_page_id is None,
                    "to_page": (
                        PageRefSerializer(link.to_page).data
                        if link.to_page_id and link.to_page
                        else None
                    ),
                }
            )
        return links

    def get_incoming_links(self, obj):
        links = []
        for link in obj.incoming_links.select_related("from_page").all():
            links.append(
                {
                    "id": link.id,
                    "origin": link.origin,
                    "from_page": PageRefSerializer(link.from_page).data,
                }
            )
        return links


class WikiPageWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = WikiPage
        fields = ["title", "folder", "summary", "body", "aliases", "tags"]

    def validate_title(self, value):
        title = " ".join((value or "").split()).strip()
        if not title:
            raise serializers.ValidationError("A page title is required.")
        if self.instance is None:
            existing = services.find_existing_page(title)
            if existing is not None:
                raise serializers.ValidationError(
                    "A page with this title already exists."
                )
        return title

    def validate_tags(self, value):
        return services.normalize_tags(value)

    def validate_aliases(self, value):
        if value in (None, ""):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("Aliases must be a list of strings.")
        cleaned = []
        for alias in value:
            text = " ".join(str(alias).split()).strip()
            if text and text not in cleaned:
                cleaned.append(text[:200])
        return cleaned[:10]


class WikiRevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = WikiRevision
        fields = [
            "id",
            "page",
            "title",
            "folder",
            "summary",
            "body",
            "tags",
            "edited_at",
            "edited_reason",
        ]


class LogEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = LogEntry
        fields = ["id", "action", "subject", "detail", "files", "created_at"]


class NewsletterRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsletterRule
        fields = ["id", "kind", "pattern", "action", "enabled", "created_at", "updated_at"]

    def validate_pattern(self, value):
        pattern = " ".join((value or "").split()).strip()
        if not pattern:
            raise serializers.ValidationError("A rule pattern is required.")
        return pattern[:200]

    def validate(self, attrs):
        kind = attrs.get("kind") or getattr(self.instance, "kind", None)
        pattern = attrs.get("pattern") or getattr(self.instance, "pattern", None)
        if kind and pattern:
            queryset = NewsletterRule.objects.filter(
                kind=kind, pattern__iexact=pattern
            )
            if self.instance is not None:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError(
                    {"pattern": "A rule for this pattern already exists."}
                )
        return attrs


class NewsletterSerializer(serializers.ModelSerializer):
    source = serializers.SerializerMethodField()

    class Meta:
        model = NewsletterItem
        fields = [
            "id",
            "external_id",
            "sender",
            "subject",
            "received_at",
            "snippet",
            "body",
            "url",
            "status",
            "source",
            "created_at",
        ]
        read_only_fields = ["status", "source", "created_at"]

    def get_source(self, obj):
        if not obj.source_id or not obj.source:
            return None
        return {
            "id": obj.source.id,
            "slug": obj.source.slug,
            "title": obj.source.title,
        }

    def validate(self, attrs):
        if self.instance is None:
            subject = attrs.get("subject") or ""
            body = attrs.get("body") or attrs.get("snippet") or ""
            if not subject.strip():
                raise serializers.ValidationError(
                    {"subject": "A newsletter subject is required."}
                )
            if len(body.strip()) < 20:
                raise serializers.ValidationError(
                    {"body": "Add the newsletter content (at least a paragraph)."}
                )
            external_id = (attrs.get("external_id") or "").strip()
            if external_id and NewsletterItem.objects.filter(
                external_id=external_id
            ).exists():
                raise serializers.ValidationError(
                    {"external_id": "This newsletter is already in the inbox."}
                )
        return attrs
