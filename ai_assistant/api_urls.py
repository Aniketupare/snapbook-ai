"""REST API URL routes for AI chatbot."""

from django.urls import path

from .api_views import ChatAskAPIView, ChatClearAPIView, ChatHistoryAPIView

urlpatterns = [
    path("history/", ChatHistoryAPIView.as_view(), name="api-chat-history"),
    path("ask/", ChatAskAPIView.as_view(), name="api-chat-ask"),
    path("clear/", ChatClearAPIView.as_view(), name="api-chat-clear"),
]
