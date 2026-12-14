"""Keyword (PostgreSQL FTS) and AI-assisted natural language bookmark search."""

from typing import Any, Dict, Optional, Tuple

from django.contrib.auth.models import AbstractBaseUser
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db import connection
from django.db.models import Exists, OuterRef, Q, QuerySet

from ai_assistant.services.gemini_service import GeminiService
from bookmarks.models import Bookmark, Category, Tag


def _apply_keyword_filter(qs: QuerySet[Bookmark], terms: list[str]) -> QuerySet[Bookmark]:
    """Filter bookmarks using PostgreSQL Full-Text Search or portable ORM fallback."""
    clean_terms = [t.strip() for t in terms if t and t.strip()]
    if not clean_terms:
        return qs

    if connection.vendor == "postgresql":
        combined_query_str = " ".join(clean_terms)
        search_query = SearchQuery(combined_query_str, search_type="websearch", config="english")
        vector = (
            SearchVector("title", weight="A", config="english")
            + SearchVector("summary", weight="B", config="english")
            + SearchVector("extracted_content", weight="C", config="english")
        )
        tag_subquery = Tag.objects.filter(
            bookmarks=OuterRef("pk"),
            name__icontains=combined_query_str,
        )
        fts_matches = (
            qs.annotate(
                rank=SearchRank(vector, search_query),
                has_matching_tag=Exists(tag_subquery),
            )
            .filter(
                Q(rank__gt=0.01)
                | Q(has_matching_tag=True)
                | Q(category__name__icontains=combined_query_str)
                | Q(url__icontains=combined_query_str)
            )
            .order_by("-rank", "-created_at")
        )
        if fts_matches.exists():
            return fts_matches

    # Portable fallback (also catches partial substring matches & SQLite tests)
    query_filter = Q()
    for term in clean_terms:
        tag_match = Exists(Tag.objects.filter(bookmarks=OuterRef("pk"), name__icontains=term))
        term_q = (
            Q(title__icontains=term)
            | Q(summary__icontains=term)
            | Q(extracted_content__icontains=term)
            | Q(url__icontains=term)
            | Q(category__name__icontains=term)
            | tag_match
        )
        query_filter |= term_q

    return qs.filter(query_filter)


def search_bookmarks(
    *,
    user: AbstractBaseUser,
    query: str = "",
    mode: str = "auto",
    category_slug: Optional[str] = None,
    tag_slug: Optional[str] = None,
    favorites_only: bool = False,
    platform: Optional[str] = None,
    allow_ai: bool = True,
) -> Tuple[QuerySet[Bookmark], Dict[str, Any]]:
    """
    Search a user's bookmarks with keyword matching or Gemini natural-language intent parsing.

    Returns (queryset, search_metadata).
    """
    qs = (
        Bookmark.objects.filter(user=user)
        .select_related("category")
        .prefetch_related("tags")
    )

    if category_slug:
        qs = qs.filter(category__slug=category_slug)
    if tag_slug:
        qs = qs.filter(tags__slug=tag_slug)
    if favorites_only:
        qs = qs.filter(is_favorite=True)
    if platform:
        qs = qs.filter(platform__iexact=platform)

    clean_query = (query or "").strip()
    meta: Dict[str, Any] = {"query": clean_query, "used_ai": False, "intent": None}

    if not clean_query:
        return qs, meta

    should_try_nlp = allow_ai and (mode == "nlp" or (mode == "auto" and len(clean_query.split()) >= 3))

    if should_try_nlp:
        user_categories = list(
            Category.objects.filter(user=user).values_list("name", flat=True)
        )
        intent = GeminiService().parse_search_intent(clean_query, user_categories)
        if intent is not None:
            meta["used_ai"] = True
            meta["intent"] = intent.model_dump()

            if intent.favorites_only:
                qs = qs.filter(is_favorite=True)
            if intent.platform:
                qs = qs.filter(platform__iexact=intent.platform)
            if intent.category:
                qs = qs.filter(category__name__icontains=intent.category)

            search_terms = list(intent.keywords) + list(intent.tags)
            if search_terms:
                qs = _apply_keyword_filter(qs, search_terms)
                return qs, meta

            if intent.favorites_only or intent.platform or intent.category:
                return qs, meta

    terms = clean_query.split()
    return _apply_keyword_filter(qs, terms), meta
