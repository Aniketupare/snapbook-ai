"""Shared business logic for creating, enriching, and updating user bookmarks."""

from typing import Iterable, List, Optional

from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.utils.text import slugify

from ai_assistant.services.gemini_service import GeminiService
from bookmarks.models import Bookmark, Category, Tag, detect_platform_from_url
from bookmarks.services.extractor import extract_webpage_content


def get_or_create_user_category(user: AbstractBaseUser, name: str) -> Optional[Category]:
    """Return a user-owned Category matching name/slug, creating it if needed."""
    cleaned = (name or "").strip()[:80]
    if not cleaned:
        return None
    slug = slugify(cleaned)[:90] or "category"
    category, _ = Category.objects.get_or_create(
        user=user,
        slug=slug,
        defaults={"name": cleaned},
    )
    return category


def sync_bookmark_tags(bookmark: Bookmark, tag_names: Iterable[str]) -> None:
    """Replace a bookmark's tags with normalized user-owned Tag instances."""
    tag_objs: List[Tag] = []
    seen_slugs = set()

    for raw in tag_names:
        cleaned = str(raw).strip().lstrip("#").lower()[:50]
        if not cleaned:
            continue
        slug = slugify(cleaned)[:55]
        if not slug or slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        tag_obj, _ = Tag.objects.get_or_create(
            user=bookmark.user,
            slug=slug,
            defaults={"name": cleaned},
        )
        tag_objs.append(tag_obj)

    bookmark.tags.set(tag_objs)


def create_bookmark_with_ai(
    *,
    user: AbstractBaseUser,
    url: str = "",
    title: str = "",
    summary: str = "",
    extracted_content: str = "",
    category_name: str = "",
    tag_names: Optional[List[str]] = None,
    platform: str = "",
    source: str = Bookmark.SOURCE_WEB,
    is_favorite: bool = False,
    use_ai: bool = True,
) -> Bookmark:
    """
    Extract webpage text if needed, run Gemini AI enrichment, and save the Bookmark.

    Used uniformly by MVT dashboard forms, REST API creation, and Chrome Extension capture.
    """
    clean_url = (url or "").strip()
    clean_title = (title or "").strip()
    user_provided_title = bool(clean_title)
    clean_summary = (summary or "").strip()
    clean_content = (extracted_content or "").strip()
    resolved_platform = (platform or "").strip() or detect_platform_from_url(clean_url)

    # Fetch webpage content server-side when saving a URL without pre-extracted text
    extracted_title = ""
    if clean_url and not clean_content:
        extracted = extract_webpage_content(clean_url)
        if extracted.success:
            clean_content = extracted.content or extracted.description
            extracted_title = extracted.title
            if extracted.platform:
                resolved_platform = extracted.platform

    ai_processed = False
    ai_error = ""
    final_category_name = (category_name or "").strip()
    final_tags: List[str] = list(tag_names or [])

    if use_ai:
        existing_categories = list(
            Category.objects.filter(user=user).values_list("name", flat=True)[:25]
        )
        analysis = GeminiService().analyze_bookmark(
            url=clean_url,
            title=clean_title or extracted_title,
            content=clean_content or clean_summary,
            existing_categories=existing_categories,
        )
        ai_processed = analysis.ai_processed
        ai_error = analysis.error

        if not user_provided_title:
            clean_title = analysis.title or extracted_title
        if not clean_summary:
            clean_summary = analysis.summary
        if not final_category_name and analysis.category:
            final_category_name = analysis.category
        if not final_tags and analysis.tags:
            final_tags = analysis.tags
    elif not clean_title:
        clean_title = extracted_title

    if not clean_title:
        clean_title = clean_url[:300] if clean_url else "Untitled Bookmark"

    with transaction.atomic():
        category_obj = (
            get_or_create_user_category(user, final_category_name)
            if final_category_name
            else None
        )
        bookmark = Bookmark.objects.create(
            user=user,
            url=clean_url,
            title=clean_title[:300],
            summary=clean_summary,
            extracted_content=clean_content,
            platform=resolved_platform[:40] or "article",
            source=source,
            category=category_obj,
            is_favorite=is_favorite,
            ai_processed=ai_processed,
            ai_error=ai_error[:255],
        )
        if final_tags:
            sync_bookmark_tags(bookmark, final_tags)
        bookmark.refresh_search_vector()

    return bookmark
