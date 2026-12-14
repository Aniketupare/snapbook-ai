"""Retrieval-augmented Q&A service grounded on a user's saved bookmarks."""

from typing import List

from django.contrib.auth.models import AbstractBaseUser

from ai_assistant.models import ChatMessage
from ai_assistant.services.gemini_service import GeminiService
from bookmarks.models import Bookmark
from bookmarks.services.search import search_bookmarks


def _serialize_bookmark_for_prompt(bookmark: Bookmark) -> dict:
    return {
        "id": bookmark.id,
        "title": bookmark.title,
        "url": bookmark.url,
        "summary": bookmark.summary,
        "extracted_content": bookmark.extracted_content,
        "category": bookmark.category.name if bookmark.category else None,
        "tags": [t.name for t in bookmark.tags.all()],
    }


def ask_user_bookmarks(user: AbstractBaseUser, question: str) -> ChatMessage:
    """
    Retrieve relevant user bookmarks, query Gemini, and persist both chat turns.
    """
    clean_question = question.strip()

    # Load recent history prior to saving current prompt
    recent_history = list(
        ChatMessage.objects.filter(user=user)
        .order_by("-created_at", "-id")[:6]
        .values("role", "content")
    )
    recent_history.reverse()

    ChatMessage.objects.create(
        user=user,
        role=ChatMessage.ROLE_USER,
        content=clean_question,
    )

    # Retrieve relevant bookmarks via fast PostgreSQL FTS / keyword match; fall back to recent bookmarks
    matched_qs, _ = search_bookmarks(user=user, query=clean_question, mode="keyword")
    relevant_bookmarks: List[Bookmark] = list(matched_qs[:6])
    if not relevant_bookmarks:
        relevant_bookmarks = list(
            Bookmark.objects.filter(user=user)
            .select_related("category")
            .prefetch_related("tags")
            .order_by("-created_at")[:8]
        )

    context_items = [_serialize_bookmark_for_prompt(b) for b in relevant_bookmarks]
    answer_text = GeminiService().answer_bookmark_question(
        question=clean_question,
        bookmarks_context=context_items,
        recent_messages=recent_history,
    )

    assistant_msg = ChatMessage.objects.create(
        user=user,
        role=ChatMessage.ROLE_ASSISTANT,
        content=answer_text,
    )
    if relevant_bookmarks:
        assistant_msg.cited_bookmarks.set(relevant_bookmarks)

    return assistant_msg
