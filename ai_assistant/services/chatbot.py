"""Retrieval-augmented Q&A service grounded on a user's saved bookmarks."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from django.contrib.auth.models import AbstractBaseUser
from django.utils import timezone

from ai_assistant.models import ChatMessage
from ai_assistant.services.gemini_service import GeminiService
from bookmarks.models import Bookmark
from bookmarks.services.search import search_bookmarks


@dataclass
class EphemeralChatResponse:
    """In-memory chat response for isolated demo sessions (never persisted to shared DB)."""

    id: int
    role: str
    content: str
    cited_bookmarks: List[Dict] = field(default_factory=list)
    created_at: str = ""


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


def _retrieve_relevant_bookmarks(user: AbstractBaseUser, question: str) -> List[Bookmark]:
    """Retrieve relevant bookmarks via PostgreSQL FTS / keyword match with recent fallback."""
    matched_qs, _ = search_bookmarks(user=user, query=question, mode="keyword")
    relevant = list(matched_qs[:6])
    if not relevant:
        relevant = list(
            Bookmark.objects.filter(user=user)
            .select_related("category")
            .prefetch_related("tags")
            .order_by("-created_at")[:8]
        )
    return relevant


def ask_user_bookmarks(
    user: AbstractBaseUser,
    question: str,
    *,
    persist: bool = True,
    external_history: Optional[List[dict]] = None,
):
    """
    Retrieve relevant user bookmarks, query Gemini, and return the assistant reply.

    When persist=True (normal registered users), saves both turns to PostgreSQL.
    When persist=False (shared demo account visitors), uses caller-provided
    per-session history and returns an EphemeralChatResponse so concurrent demo
    visitors never see each other's conversations.
    """
    clean_question = question.strip()
    relevant_bookmarks = _retrieve_relevant_bookmarks(user, clean_question)
    context_items = [_serialize_bookmark_for_prompt(b) for b in relevant_bookmarks]

    if not persist:
        recent_history = [
            {"role": m.get("role", "user"), "content": m.get("content", "")}
            for m in (external_history or [])[-6:]
        ]
        answer_text = GeminiService().answer_bookmark_question(
            question=clean_question,
            bookmarks_context=context_items,
            recent_messages=recent_history,
        )
        return EphemeralChatResponse(
            id=0,
            role=ChatMessage.ROLE_ASSISTANT,
            content=answer_text,
            cited_bookmarks=[
                {"id": b.id, "title": b.title, "url": b.url}
                for b in relevant_bookmarks
            ],
            created_at=timezone.now().isoformat(),
        )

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
