"""Django MVT views for the SnapBook AI chatbot page."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.demo_guard import check_demo_ai_rate_limit, is_demo_user
from ai_assistant.models import ChatMessage
from ai_assistant.services.chatbot import ask_user_bookmarks


@login_required
@require_http_methods(["GET", "POST"])
def chat_view(request):
    """Render the bookmark AI chatbot and handle submitted questions."""
    if request.method == "POST":
        question = request.POST.get("question", "").strip()
        if not question:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"error": "Please enter a question."}, status=400)
            messages.error(request, "Please enter a question.")
            return redirect("ai_assistant:chat")

        allowed, _ = check_demo_ai_rate_limit(request)
        if not allowed:
            limit_msg = (
                "Demo AI rate limit reached. Please wait a few minutes or register a free account."
            )
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"error": limit_msg}, status=429)
            messages.warning(request, limit_msg)
            return redirect("ai_assistant:chat")

        assistant_msg = ask_user_bookmarks(request.user, question)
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

    chat_messages = (
        ChatMessage.objects.filter(user=request.user)
        .prefetch_related("cited_bookmarks")
        .order_by("created_at", "id")
    )
    bookmark_count = request.user.bookmarks.count()
    return render(
        request,
        "ai_assistant/chat.html",
        {"chat_messages": chat_messages, "bookmark_count": bookmark_count},
    )


@login_required
@require_http_methods(["POST"])
def clear_chat_view(request):
    """Delete the user's saved chat history."""
    if is_demo_user(request.user):
        messages.warning(request, "Clearing chat history is disabled in Demo Mode.")
        return redirect("ai_assistant:chat")
    ChatMessage.objects.filter(user=request.user).delete()
    messages.info(request, "Chat history cleared.")
    return redirect("ai_assistant:chat")
