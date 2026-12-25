from django.db.models import Q
from django.http import HttpResponse
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from . import composio_client, newsletters, services
from .composio_client import ComposioError
from .models import (
    LogEntry,
    NewsletterItem,
    NewsletterRule,
    Source,
    WikiPage,
    WikiRevision,
)
from .serializers import (
    LogEntrySerializer,
    NewsletterRuleSerializer,
    NewsletterSerializer,
    SourceSerializer,
    WikiPageSerializer,
    WikiPageWriteSerializer,
    WikiRevisionSerializer,
)


class SourceViewSet(viewsets.ReadOnlyModelViewSet):
    """Raw sources are immutable: they can be read, never edited."""

    queryset = Source.objects.all()
    serializer_class = SourceSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(raw_text__icontains=search)
            )
        kind = self.request.query_params.get("kind")
        if kind:
            queryset = queryset.filter(kind=kind)
        return queryset


class WikiPageViewSet(viewsets.ModelViewSet):
    queryset = WikiPage.objects.all()

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return WikiPageWriteSerializer
        return WikiPageSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        folder = self.request.query_params.get("folder")
        if folder:
            queryset = queryset.filter(folder=folder)
        tag = self.request.query_params.get("tag")
        if tag:
            lowered = tag.lower()
            matching_ids = [
                page.pk
                for page in queryset
                if lowered in [str(item).lower() for item in (page.tags or [])]
            ]
            queryset = queryset.filter(pk__in=matching_ids)
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(summary__icontains=search)
                | Q(body__icontains=search)
            )
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        page = serializer.instance
        return Response(WikiPageSerializer(page).data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer):
        title = serializer.validated_data.get("title") or "Page"
        page = serializer.save(slug=services.unique_slug(WikiPage, title))
        services.sync_body_links(page)
        services.resolve_broken_links()
        services.record_revision(page, "created")
        services.log_entry(
            "page_updated",
            page.title,
            detail="Page created.",
            files=[services.page_path(page)],
        )
        services.broadcast_brain("brain.page_updated", {"page_slug": page.slug})

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        page = serializer.instance
        return Response(WikiPageSerializer(page).data)

    def perform_update(self, serializer):
        previous_title = serializer.instance.title
        page = serializer.save()
        if previous_title and previous_title != page.title:
            aliases = list(page.aliases or [])
            if previous_title not in aliases:
                aliases.append(previous_title)
            page.aliases = sorted(set(aliases))
            page.save(update_fields=["aliases", "updated_at"])
        services.sync_body_links(page)
        services.resolve_broken_links()
        services.record_revision(page, "updated")
        services.log_entry(
            "page_updated",
            page.title,
            detail="Page edited.",
            files=[services.page_path(page)],
        )
        services.broadcast_brain("brain.page_updated", {"page_slug": page.slug})

    def perform_destroy(self, instance):
        title = instance.title
        path = services.page_path(instance)
        instance.delete()
        services.log_entry(
            "page_deleted", title, detail="Page deleted.", files=[path]
        )
        services.broadcast_brain("brain.page_deleted", {"page_path": path})

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request, pk=None):
        revisions = WikiRevision.objects.filter(page_id=pk).order_by(
            "-edited_at", "-id"
        )
        serializer = WikiRevisionSerializer(revisions, many=True)
        return Response(serializer.data)


class LogEntryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LogEntry.objects.all()
    serializer_class = LogEntrySerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        action_param = self.request.query_params.get("action")
        if action_param:
            queryset = queryset.filter(action=action_param)
        return queryset


class NewsletterViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    queryset = NewsletterItem.objects.select_related("source").all()
    serializer_class = NewsletterSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        status_param = self.request.query_params.get("status")
        if status_param:
            queryset = queryset.filter(status=status_param)
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = serializer.save()
        if request.data.get("record"):
            try:
                result = newsletters.record_newsletter(
                    item,
                    tags=request.data.get("tags"),
                    entities=request.data.get("entities"),
                )
            except ValueError as exc:
                return Response(
                    {"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST
                )
            return Response(
                {"newsletter": NewsletterSerializer(item).data, "ingest": result},
                status=status.HTTP_201_CREATED,
            )
        return Response(
            NewsletterSerializer(item).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"], url_path="record")
    def record(self, request, pk=None):
        item = self.get_object()
        try:
            result = newsletters.record_newsletter(
                item,
                tags=request.data.get("tags"),
                entities=request.data.get("entities"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"newsletter": NewsletterSerializer(item).data, "ingest": result}
        )

    @action(detail=True, methods=["post"], url_path="dismiss")
    def dismiss(self, request, pk=None):
        item = self.get_object()
        newsletters.dismiss_newsletter(item)
        return Response(NewsletterSerializer(item).data)

    @action(detail=False, methods=["post"], url_path="fetch")
    def fetch(self, request):
        query = request.data.get("query") or None
        try:
            max_results = int(request.data.get("max_results") or 10)
        except (TypeError, ValueError):
            max_results = 10
        max_results = max(1, min(max_results, 50))
        auto_record = bool(request.data.get("auto_record"))
        try:
            summary = newsletters.sync_newsletters_from_composio(
                query=query, max_results=max_results, auto_record=auto_record
            )
        except ComposioError as exc:
            return Response(
                {"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        return Response(summary)


class NewsletterRuleViewSet(viewsets.ModelViewSet):
    queryset = NewsletterRule.objects.all()
    serializer_class = NewsletterRuleSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        kind = self.request.query_params.get("kind")
        if kind:
            queryset = queryset.filter(kind=kind)
        return queryset


@api_view(["POST"])
def ingest_view(request):
    tags = request.data.get("tags") or []
    entities = request.data.get("entities") or []
    if isinstance(tags, str):
        tags = [item.strip() for item in tags.split(",") if item.strip()]
    if isinstance(entities, str):
        entities = [item.strip() for item in entities.split(",") if item.strip()]
    try:
        result = services.ingest_source(
            title=request.data.get("title", ""),
            text=request.data.get("text")
            or request.data.get("raw_text")
            or "",
            url=request.data.get("url") or "",
            kind=request.data.get("kind") or "note",
            tags=tags,
            entities=entities,
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def ask_view(request):
    try:
        result = services.ask_question(request.data.get("question", ""))
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(result)


@api_view(["GET", "POST"])
def lint_view(request):
    return Response(services.run_lint())


@api_view(["GET"])
def graph_view(request):
    return Response(services.build_graph())


@api_view(["GET"])
def index_view(request):
    return Response(services.build_index())


@api_view(["GET"])
def export_view(request):
    payload = services.build_vault_zip()
    response = HttpResponse(payload, content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="second-brain-vault.zip"'
    return response


@api_view(["GET"])
def integrations_view(request):
    return Response({"composio": composio_client.status()})
