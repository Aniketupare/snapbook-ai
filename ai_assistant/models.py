"""Models for persistent AI chatbot conversations grounded in user bookmarks."""

from django.conf import settings
from django.db import models


class ChatMessage(models.Model):
    """Stores a single turn in a user's bookmark Q&A conversation."""

    ROLE_USER = "user"
    ROLE_ASSISTANT = "assistant"
    ROLE_CHOICES = [
        (ROLE_USER, "User"),
        (ROLE_ASSISTANT, "Assistant"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )
    role = models.CharField(max_length=15, choices=ROLE_CHOICES)
    content = models.TextField()
    cited_bookmarks = models.ManyToManyField(
        "bookmarks.Bookmark",
        blank=True,
        related_name="chat_citations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"{self.user} ({self.role}): {self.content[:40]}"
