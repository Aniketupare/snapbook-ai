"""Django admin registrations for bookmarks, categories, and tags."""

from django.contrib import admin

from .models import Bookmark, Category, Tag


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "color", "created_at")
    list_filter = ("user",)
    search_fields = ("name",)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "user")
    search_fields = ("name",)


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "category", "platform", "is_favorite", "ai_processed", "created_at")
    list_filter = ("is_favorite", "ai_processed", "platform", "source")
    search_fields = ("title", "summary", "url")
