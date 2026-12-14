"""DRF API views for the bookmark-grounded AI chatbot."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.demo_guard import check_demo_ai_rate_limit, is_demo_user
from ai_assistant.models import ChatMessage
from ai_assistant.serializers import AskQuestionSerializer, ChatMessageSerializer
from ai_assistant.services.chatbot import ask_user_bookmarks


class ChatHistoryAPIView(APIView):
    """List the authenticated user's chat history."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: ChatMessageSerializer(many=True)})
    def get(self, request):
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
        allowed, _ = check_demo_ai_rate_limit(request)
        if not allowed:
            return Response(
                {"detail": "Demo AI rate limit reached. Please wait a few minutes or sign up."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        serializer = AskQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assistant_msg = ask_user_bookmarks(
            request.user,
            serializer.validated_data["question"],
        )
        return Response(ChatMessageSerializer(assistant_msg).data, status=status.HTTP_200_OK)


class ChatClearAPIView(APIView):
    """Clear the authenticated user's chat history."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def delete(self, request):
        if is_demo_user(request.user):
            return Response(
                {"detail": "Clearing chat history is disabled in Demo Mode."},
                status=status.HTTP_403_FORBIDDEN,
            )
        deleted_count, _ = ChatMessage.objects.filter(user=request.user).delete()
        return Response({"deleted": deleted_count}, status=status.HTTP_200_OK)
