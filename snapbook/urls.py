"""Root URL configuration for SnapBook."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from accounts.api_views import HealthCheckAPIView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("chat/", include("ai_assistant.urls")),
    path("", include("bookmarks.urls")),
    # REST API endpoints
    path("api/health/", HealthCheckAPIView.as_view(), name="api-health"),
    path("api/auth/", include("accounts.api_urls")),
    path("api/", include("bookmarks.api_urls")),
    path("api/chat/", include("ai_assistant.api_urls")),
    # OpenAPI schema & interactive documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="api-schema"), name="api-redoc"),
]
