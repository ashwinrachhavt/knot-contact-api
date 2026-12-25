from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from brain import views as brain_views
from brain.views import (
    LogEntryViewSet,
    NewsletterRuleViewSet,
    NewsletterViewSet,
    SourceViewSet,
    WikiPageViewSet,
)
from core.views import ContactViewSet, external_update

router = DefaultRouter()
router.register(r"contacts", ContactViewSet, basename="contact")
router.register(r"brain/sources", SourceViewSet, basename="brain-source")
router.register(r"brain/pages", WikiPageViewSet, basename="brain-page")
router.register(r"brain/log", LogEntryViewSet, basename="brain-log")
router.register(r"brain/newsletters", NewsletterViewSet, basename="brain-newsletter")
router.register(
    r"brain/newsletter-rules", NewsletterRuleViewSet, basename="brain-newsletter-rule"
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(router.urls)),
    path("api/external-update/", external_update),
    path("api/brain/ingest/", brain_views.ingest_view),
    path("api/brain/ask/", brain_views.ask_view),
    path("api/brain/lint/", brain_views.lint_view),
    path("api/brain/graph/", brain_views.graph_view),
    path("api/brain/index/", brain_views.index_view),
    path("api/brain/export/", brain_views.export_view),
    path("api/brain/integrations/", brain_views.integrations_view),
]
