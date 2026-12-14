"""DRF API views for the bookmark-grounded AI chatbot."""

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.demo_guard import check_ai_rate_limit, is_demo_user
from ai_assistant.models import ChatMessage
from ai_assistant.serializers import AskQuestionSerializer, ChatMessageSerializer
from ai_assistant.services.chatbot import ask_user_bookmarks

DEMO_CHAT_SESSION_KEY = "demo_chat_history"
MAX_DEMO_CHAT_MESSAGES = 20


class ChatHistoryAPIView(APIView):
    """List the authenticated user's chat history (session-isolated in Demo Mode)."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: ChatMessageSerializer(many=True)})
    def get(self, request):
        if is_demo_user(request.user):
            # Never return shared DB ChatMessage rows across demo visitors
            session_messages = (
                request.session.get(DEMO_CHAT_SESSION_KEY, [])
                if hasattr(request, "session")
                else []
            )
            return Response({"messages": session_messages})

        messages_qs = (
            ChatMessage.objects.filter(user=request.user)
            .prefetch_related("cited_bookmarks")
            .order_by("created_at", "id")
        )
        serializer = ChatMessageSerializer(messages_qs, many=True)
        return Response({"messages": serializer.data})


class ChatAskAPIView(APIView):
    """Ask Gemini a question grounded on the user's saved bookmarks."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=AskQuestionSerializer, responses={200: ChatMessageSerializer})
    def post(self, request):
        allowed, _ = check_ai_rate_limit(request)
        if not allowed:
            return Response(
                {"detail": "AI rate limit reached. Please wait a few minutes before retrying."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        serializer = AskQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        question = serializer.validated_data["question"]

        if is_demo_user(request.user):
            has_session = hasattr(request, "session") and request.session.session_key is not None
            history = list(request.session.get(DEMO_CHAT_SESSION_KEY, [])) if has_session else []
            reply = ask_user_bookmarks(
                request.user,
                question,
                persist=False,
                external_history=history,
            )
            if has_session:
                now_iso = timezone.now().isoformat()
                history.append(
                    {"role": "user", "content": question, "cited_bookmarks": [], "created_at": now_iso}
                )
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

            return Response(
                {
                    "id": 0,
                    "role": reply.role,
                    "content": reply.content,
                    "cited_bookmarks": reply.cited_bookmarks,
                    "created_at": reply.created_at,
                },
                status=status.HTTP_200_OK,
            )

        assistant_msg = ask_user_bookmarks(request.user, question, persist=True)
        return Response(ChatMessageSerializer(assistant_msg).data, status=status.HTTP_200_OK)


class ChatClearAPIView(APIView):
    """Clear the authenticated user's chat history."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def delete(self, request):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Clearing shared demo chat history is disabled via API."},
                status=status.HTTP_403_FORBIDDEN,
            )
        deleted_count, _ = ChatMessage.objects.filter(user=request.user).delete()
        return Response({"deleted": deleted_count}, status=status.HTTP_200_OK)
