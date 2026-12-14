"""MVT URL routes for ai_assistant app."""

from django.urls import path

from . import views

app_name = "ai_assistant"

urlpatterns = [
    path("", views.chat_view, name="chat"),
    path("clear/", views.clear_chat_view, name="clear"),
]
