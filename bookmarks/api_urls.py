"""DRF router URLs for bookmarks and categories."""

from rest_framework.routers import DefaultRouter

from .api_views import BookmarkViewSet, CategoryViewSet

router = DefaultRouter()
router.register(r"bookmarks", BookmarkViewSet, basename="api-bookmark")
router.register(r"categories", CategoryViewSet, basename="api-category")

urlpatterns = router.urls
