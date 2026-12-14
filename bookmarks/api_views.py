"""DRF API views for bookmarks, categories, search, and Chrome extension capture."""

from django.db.models import Count
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.demo_guard import check_ai_rate_limit, is_demo_user
from ai_assistant.services.gemini_service import GeminiService
from .models import Bookmark, Category
from .serializers import (
    BookmarkCreateSerializer,
    BookmarkSerializer,
    CategorySerializer,
    ExtensionCaptureSerializer,
)
from .services.bookmark_service import get_or_create_user_category, sync_bookmark_tags
from .services.search import search_bookmarks


class CategoryViewSet(viewsets.ModelViewSet):
    """CRUD endpoints for the authenticated user's bookmark categories."""

    serializer_class = CategorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Category.objects.none()
        return (
            Category.objects.filter(user=self.request.user)
            .annotate(bookmark_count=Count("bookmarks"))
            .order_by("name")
        )

    def create(self, request, *args, **kwargs):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Creating categories is disabled in Demo Mode."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Editing categories is disabled in Demo Mode."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Deleting categories is disabled in Demo Mode."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        name = serializer.validated_data["name"]
        color = serializer.validated_data.get("color", "#0ea5e9")
        category = get_or_create_user_category(self.request.user, name)
        if category and category.color != color:
            category.color = color
            category.save(update_fields=["color"])
        serializer.instance = category


class BookmarkViewSet(viewsets.ModelViewSet):
    """CRUD, search, favorite toggling, AI summarization, and extension capture endpoints."""

    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        if self.action == "create":
            return BookmarkCreateSerializer
        if self.action == "capture":
            return ExtensionCaptureSerializer
        return BookmarkSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Bookmark.objects.none()
        query = self.request.query_params.get("q", "")
        mode = self.request.query_params.get("mode", "auto")
        category_slug = self.request.query_params.get("category")
        tag_slug = self.request.query_params.get("tag")
        favorites_only = self.request.query_params.get("favorites", "").lower() in ("1", "true")
        platform = self.request.query_params.get("platform")

        qs, _ = search_bookmarks(
            user=self.request.user,
            query=query,
            mode=mode,
            category_slug=category_slug,
            tag_slug=tag_slug,
            favorites_only=favorites_only,
            platform=platform,
        )
        return qs

    def create(self, request, *args, **kwargs):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Creating bookmarks is disabled in the shared demo account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        use_ai, _ = check_ai_rate_limit(request)
        if "use_ai" in serializer.validated_data and not use_ai:
            serializer.validated_data["use_ai"] = False
        elif not use_ai:
            serializer.validated_data["use_ai"] = False
        bookmark = serializer.save()
        output = BookmarkSerializer(bookmark, context={"request": request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Editing bookmarks is disabled in the shared demo account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Deleting bookmarks is disabled in the shared demo account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(
        request=ExtensionCaptureSerializer,
        responses={201: BookmarkSerializer},
        description="Save webpage content captured by the Manifest V3 Chrome Extension.",
    )
    @action(detail=False, methods=["post"], url_path="capture")
    def capture(self, request):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Extension capture is disabled for the shared demo account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ExtensionCaptureSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        use_ai, _ = check_ai_rate_limit(request)
        bookmark = serializer.save(use_ai=use_ai)
        output = BookmarkSerializer(bookmark, context={"request": request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="toggle-favorite")
    def toggle_favorite(self, request, pk=None):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Modifying favorites is disabled in the shared demo account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        bookmark = self.get_object()
        bookmark.is_favorite = not bookmark.is_favorite
        bookmark.save(update_fields=["is_favorite", "updated_at"])
        return Response(
            {"id": bookmark.id, "is_favorite": bookmark.is_favorite},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="summarize")
    def summarize(self, request, pk=None):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Re-summarizing seeded bookmarks is disabled in Demo Mode."},
                status=status.HTTP_403_FORBIDDEN,
            )
        allowed, _ = check_ai_rate_limit(request)
        if not allowed:
            return Response(
                {"detail": "AI rate limit reached. Please wait a few minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        bookmark = self.get_object()
        existing_categories = list(
            Category.objects.filter(user=request.user).values_list("name", flat=True)[:25]
        )
        analysis = GeminiService().analyze_bookmark(
            url=bookmark.url,
            title=bookmark.title,
            content=bookmark.extracted_content or bookmark.summary,
            existing_categories=existing_categories,
        )
        if analysis.ai_processed:
            bookmark.title = analysis.title
            bookmark.summary = analysis.summary
            bookmark.category = get_or_create_user_category(request.user, analysis.category)
            bookmark.ai_processed = True
            bookmark.ai_error = ""
            bookmark.save()
            sync_bookmark_tags(bookmark, analysis.tags)
            bookmark.refresh_search_vector()

        return Response(
            BookmarkSerializer(bookmark, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        parameters=[
            OpenApiParameter(name="q", type=str, description="Keyword or natural language query"),
            OpenApiParameter(name="mode", type=str, description="auto | keyword | nlp"),
        ]
    )
    @action(detail=False, methods=["get"], url_path="search")
    def search(self, request):
        query = request.query_params.get("q", "")
        mode = request.query_params.get("mode", "auto")
        category_slug = request.query_params.get("category")
        tag_slug = request.query_params.get("tag")
        favorites_only = request.query_params.get("favorites", "").lower() in ("1", "true")

        allow_ai = True
        if query and (mode == "nlp" or (mode == "auto" and len(query.split()) >= 3)):
            allow_ai, _ = check_ai_rate_limit(request)

        qs, meta = search_bookmarks(
            user=request.user,
            query=query,
            mode=mode,
            category_slug=category_slug,
            tag_slug=tag_slug,
            favorites_only=favorites_only,
            allow_ai=allow_ai,
        )
        if not allow_ai:
            meta["rate_limited"] = True
        serializer = BookmarkSerializer(qs[:50], many=True, context={"request": request})
        return Response({"meta": meta, "count": qs.count(), "results": serializer.data})
