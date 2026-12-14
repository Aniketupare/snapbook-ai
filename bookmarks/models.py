"""Database models for bookmarks, categories, and tags."""

from urllib.parse import urlparse

from django.conf import settings
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import connection, models
from django.utils.text import slugify


def detect_platform_from_url(url: str) -> str:
    """Infer a friendly platform label from a bookmark URL."""
    if not url:
        return "note"
    parsed = urlparse(url.lower())
    host = parsed.netloc
    path = parsed.path

    if "youtube.com" in host or "youtu.be" in host:
        return "youtube"
    if "github.com" in host:
        return "github"
    if "x.com" in host or "twitter.com" in host:
        return "twitter"
    if "linkedin.com" in host:
        return "linkedin"
    if "reddit.com" in host:
        return "reddit"
    if "instagram.com" in host:
        return "instagram"
    if path.endswith(".pdf"):
        return "pdf"
    return "article"


class Category(models.Model):
    """User-scoped category/collection for organizing bookmarks."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="categories",
    )
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=95, blank=True)
    color = models.CharField(max_length=20, default="#0ea5e9")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "slug"],
                name="unique_category_slug_per_user",
            )
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:90] or "category"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Tag(models.Model):
    """User-scoped keyword tag attached to bookmarks."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tags",
    )
    name = models.CharField(max_length=50)
    slug = models.SlugField(max_length=60, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "slug"],
                name="unique_tag_slug_per_user",
            )
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip().lower()[:50]
        if not self.slug:
            self.slug = slugify(self.name)[:55] or "tag"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"#{self.name}"


class Bookmark(models.Model):
    """Saved webpage, social post, or note enriched with AI metadata."""

    SOURCE_WEB = "web"
    SOURCE_EXTENSION = "extension"
    SOURCE_CHOICES = [
        (SOURCE_WEB, "Web Dashboard"),
        (SOURCE_EXTENSION, "Chrome Extension"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    url = models.URLField(max_length=2048, blank=True, default="")
    title = models.CharField(max_length=300)
    summary = models.TextField(blank=True, default="")
    extracted_content = models.TextField(blank=True, default="")
    platform = models.CharField(max_length=40, default="article")
    source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default=SOURCE_WEB,
    )
    category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bookmarks",
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="bookmarks")
    is_favorite = models.BooleanField(default=False, db_index=True)
    ai_processed = models.BooleanField(default=False)
    ai_error = models.CharField(max_length=255, blank=True, default="")
    search_vector = SearchVectorField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["user", "is_favorite"]),
        ]

    def save(self, *args, **kwargs):
        if not self.platform or self.platform == "article":
            self.platform = detect_platform_from_url(self.url)
        super().save(*args, **kwargs)

    def refresh_search_vector(self) -> None:
        """Update PostgreSQL tsvector column when running on PostgreSQL."""
        if connection.vendor != "postgresql":
            return
        Bookmark.objects.filter(pk=self.pk).update(
            search_vector=(
                SearchVector("title", weight="A", config="english")
                + SearchVector("summary", weight="B", config="english")
                + SearchVector("extracted_content", weight="C", config="english")
            )
        )

    def __str__(self) -> str:
        return self.title
