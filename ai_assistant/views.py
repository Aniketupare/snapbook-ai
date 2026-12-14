"""Django MVT views for the SnapBook AI chatbot page."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from accounts.demo_guard import check_ai_rate_limit, is_demo_user
from ai_assistant.models import ChatMessage
from ai_assistant.services.chatbot import ask_user_bookmarks

DEMO_CHAT_SESSION_KEY = "demo_chat_history"
MAX_DEMO_CHAT_MESSAGES = 20


@login_required
@require_http_methods(["GET", "POST"])
def chat_view(request):
    """Render the bookmark AI chatbot and handle submitted questions."""
    demo_mode = is_demo_user(request.user)

    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        if not question:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"error": "Please enter a question."}, status=400)
            messages.error(request, "Please enter a question.")
            return redirect("ai_assistant:chat")

        allowed, _ = check_ai_rate_limit(request)
        if not allowed:
            limit_msg = (
                "AI rate limit reached for this window. Please wait a few minutes before asking again."
            )
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"error": limit_msg}, status=429)
            messages.warning(request, limit_msg)
            return redirect("ai_assistant:chat")

        if demo_mode:
            history = list(request.session.get(DEMO_CHAT_SESSION_KEY, []))
            reply = ask_user_bookmarks(
                request.user,
                question,
                persist=False,
                external_history=history,
            )
            now_iso = timezone.now().isoformat()
            history.append({"role": "user", "content": question, "cited_bookmarks": [], "created_at": now_iso})
            history.append(
                {
                    "role": "assistant",
                    "content": reply.content,
                    "cited_bookmarks": reply.cited_bookmarks,
                    "created_at": reply.created_at,
                }
            )
            request.session[DEMO_CHAT_SESSION_KEY] = history[-MAX_DEMO_CHAT_MESSAGES:]
            request.session.modified = True

            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse(
                    {
                        "id": 0,
                        "role": reply.role,
                        "content": reply.content,
                        "created_at": reply.created_at,
                        "cited_bookmarks": reply.cited_bookmarks,
                    }
                )
            return redirect("ai_assistant:chat")

        assistant_msg = ask_user_bookmarks(request.user, question, persist=True)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse(
                {
                    "id": assistant_msg.id,
                    "role": assistant_msg.role,
                    "content": assistant_msg.content,
                    "created_at": assistant_msg.created_at.isoformat(),
                    "cited_bookmarks": [
                        {"id": b.id, "title": b.title, "url": b.url}
                        for b in assistant_msg.cited_bookmarks.all()
                    ],
                }
            )
        return redirect("ai_assistant:chat")

    if demo_mode:
        chat_messages = request.session.get(DEMO_CHAT_SESSION_KEY, [])
    else:
        qs = (
            ChatMessage.objects.filter(user=request.user)
            .prefetch_related("cited_bookmarks")
            .order_by("created_at", "id")
        )
        chat_messages = [
            {
                "role": m.role,
                "content": m.content,
                "cited_bookmarks": [
                    {"id": b.id, "title": b.title, "url": b.url}
                    for b in m.cited_bookmarks.all()
                ],
            }
            for m in qs
        ]

    bookmark_count = request.user.bookmarks.count()
    return render(
        request,
        "ai_assistant/chat.html",
        {"chat_messages": chat_messages, "bookmark_count": bookmark_count},
    )


@login_required
@require_http_methods(["POST"])
def clear_chat_view(request):
    """Clear only the caller's chat history (session-only in Demo Mode)."""
    if is_demo_user(request.user):
        request.session.pop(DEMO_CHAT_SESSION_KEY, None)
        request.session.modified = True
        messages.info(request, "Your demo chat session has been cleared.")
        return redirect("ai_assistant:chat")

    ChatMessage.objects.filter(user=request.user).delete()
    messages.info(request, "Chat history cleared.")
    return redirect("ai_assistant:chat")
