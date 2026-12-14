"""DRF serializers for AI bookmark chatbot endpoints."""

from rest_framework import serializers

from ai_assistant.models import ChatMessage
from bookmarks.models import Bookmark


class CitedBookmarkSerializer(serializers.ModelSerializer):
    """Minimal bookmark citation returned alongside assistant responses."""

    class Meta:
        model = Bookmark
        fields = ("id", "title", "url")


class ChatMessageSerializer(serializers.ModelSerializer):
    """Serializer for persistent chat messages and their cited bookmarks."""

    cited_bookmarks = CitedBookmarkSerializer(many=True, read_only=True)

    class Meta:
        model = ChatMessage
        fields = ("id", "role", "content", "cited_bookmarks", "created_at")
        read_only_fields = fields


class AskQuestionSerializer(serializers.Serializer):
    """Validates chatbot question payloads."""

    question = serializers.CharField(max_length=2000)

    def validate_question(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Question cannot be empty.")
        return cleaned
