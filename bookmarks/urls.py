"""MVT URL routes for bookmarks app."""

from django.urls import path

from . import views

app_name = "bookmarks"

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("bookmarks/add/", views.add_bookmark_view, name="add"),
    path("bookmarks/<int:pk>/", views.bookmark_detail_view, name="detail"),
    path("bookmarks/<int:pk>/edit/", views.edit_bookmark_view, name="edit"),
    path("bookmarks/<int:pk>/delete/", views.delete_bookmark_view, name="delete"),
    path("bookmarks/<int:pk>/favorite/", views.toggle_favorite_view, name="toggle_favorite"),
    path("bookmarks/<int:pk>/summarize/", views.resummarize_bookmark_view, name="summarize"),
    path("categories/", views.categories_view, name="categories"),
]
