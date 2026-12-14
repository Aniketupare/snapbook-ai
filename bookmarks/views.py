"""Django MVT views for dashboard, bookmark CRUD, favorites, categories, and search."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods

from accounts.demo_guard import check_ai_rate_limit, is_demo_user
from ai_assistant.services.gemini_service import GeminiService
from .forms import BookmarkCreateForm, BookmarkUpdateForm, CategoryForm
from .models import Bookmark, Category, Tag
from .services.bookmark_service import (
    create_bookmark_with_ai,
    get_or_create_user_category,
    sync_bookmark_tags,
)
from .services.search import search_bookmarks


@login_required
def dashboard_view(request):
    """Render the user's bookmark dashboard with category filters, favorites, and AI search."""
    query = request.GET.get("q", "").strip()
    search_mode = request.GET.get("mode", "auto")
    category_slug = request.GET.get("category", "").strip() or None
    tag_slug = request.GET.get("tag", "").strip() or None
    view_filter = request.GET.get("filter", "all")
    favorites_only = view_filter == "favorites"

    allow_ai = True
    if query and (search_mode == "nlp" or (search_mode == "auto" and len(query.split()) >= 3)):
        allowed, _ = check_ai_rate_limit(request)
        if not allowed:
            allow_ai = False
            messages.warning(
                request,
                "AI search rate limit reached; showing keyword search results instead.",
            )

    bookmarks_qs, search_meta = search_bookmarks(
        user=request.user,
        query=query,
        mode=search_mode,
        category_slug=category_slug,
        tag_slug=tag_slug,
        favorites_only=favorites_only,
        allow_ai=allow_ai,
    )

    paginator = Paginator(bookmarks_qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    categories = (
        Category.objects.filter(user=request.user)
        .annotate(bookmark_count=Count("bookmarks"))
        .order_by("name")
    )
    popular_tags = (
        Tag.objects.filter(user=request.user)
        .annotate(bookmark_count=Count("bookmarks"))
        .filter(bookmark_count__gt=0)
        .order_by("-bookmark_count", "name")[:15]
    )

    total_count = Bookmark.objects.filter(user=request.user).count()
    favorites_count = Bookmark.objects.filter(user=request.user, is_favorite=True).count()

    return render(
        request,
        "bookmarks/dashboard.html",
        {
            "page_obj": page_obj,
            "bookmarks": page_obj.object_list,
            "categories": categories,
            "popular_tags": popular_tags,
            "total_count": total_count,
            "favorites_count": favorites_count,
            "query": query,
            "search_mode": search_mode,
            "search_meta": search_meta,
            "active_category": category_slug,
            "active_tag": tag_slug,
            "view_filter": view_filter,
            "create_form": BookmarkCreateForm(),
        },
    )


@login_required
@require_http_methods(["POST"])
def add_bookmark_view(request):
    """Create a bookmark from the dashboard Quick Add form with AI enrichment."""
    if is_demo_user(request.user):
        messages.warning(request, "Adding bookmarks is disabled in the shared demo account.")
        return redirect("bookmarks:dashboard")

    form = BookmarkCreateForm(request.POST)
    if not form.is_valid():
        for error in form.non_field_errors():
            messages.error(request, error)
        for field_errors in form.errors.values():
            for err in field_errors:
                messages.error(request, err)
        return redirect("bookmarks:dashboard")

    raw_tags = form.cleaned_data.get("tags", "")
    tag_list = [t.strip() for t in raw_tags.split(",") if t.strip()]
    use_ai, _ = check_ai_rate_limit(request)

    bookmark = create_bookmark_with_ai(
        user=request.user,
        url=form.cleaned_data.get("url", ""),
        title=form.cleaned_data.get("title", ""),
        extracted_content=form.cleaned_data.get("content", ""),
        category_name=form.cleaned_data.get("category_name", ""),
        tag_names=tag_list,
        source=Bookmark.SOURCE_WEB,
        is_favorite=form.cleaned_data.get("is_favorite", False),
        use_ai=use_ai,
    )

    if bookmark.ai_processed:
        messages.success(request, f'Saved "{bookmark.title}" with Gemini AI summary and tags.')
    elif not use_ai:
        messages.warning(request, f'Saved "{bookmark.title}" (AI rate limit reached; saved without summary).')
    else:
        messages.info(request, f'Saved "{bookmark.title}".')
    return redirect("bookmarks:dashboard")


@login_required
def bookmark_detail_view(request, pk: int):
    """Display full bookmark details, extracted content, and edit controls."""
    bookmark = get_object_or_404(
        Bookmark.objects.select_related("category").prefetch_related("tags"),
        pk=pk,
        user=request.user,
    )
    edit_form = BookmarkUpdateForm(
        instance=bookmark,
        initial={
            "category_name": bookmark.category.name if bookmark.category else "",
            "tags_input": ", ".join(t.name for t in bookmark.tags.all()),
        },
    )
    return render(
        request,
        "bookmarks/bookmark_detail.html",
        {"bookmark": bookmark, "edit_form": edit_form},
    )


@login_required
@require_http_methods(["POST"])
def edit_bookmark_view(request, pk: int):
    """Update an existing user-owned bookmark."""
    bookmark = get_object_or_404(Bookmark, pk=pk, user=request.user)
    if is_demo_user(request.user):
        messages.warning(request, "Editing bookmarks is disabled in the shared demo account.")
        return redirect("bookmarks:detail", pk=bookmark.pk)

    form = BookmarkUpdateForm(request.POST, instance=bookmark)
    if form.is_valid():
        updated = form.save(commit=False)
        category_name = form.cleaned_data.get("category_name", "").strip()
        updated.category = (
            get_or_create_user_category(request.user, category_name)
            if category_name
            else None
        )
        updated.save()

        raw_tags = form.cleaned_data.get("tags_input", "")
        tag_names = [t.strip() for t in raw_tags.split(",") if t.strip()]
        sync_bookmark_tags(updated, tag_names)
        updated.refresh_search_vector()
        messages.success(request, "Bookmark updated.")
    else:
        for field_name, err_list in form.errors.items():
            for err in err_list:
                messages.error(request, f"{field_name.replace('_', ' ').title()}: {err}")
    return redirect("bookmarks:detail", pk=bookmark.pk)


@login_required
@require_http_methods(["POST"])
def delete_bookmark_view(request, pk: int):
    """Delete a user-owned bookmark."""
    bookmark = get_object_or_404(Bookmark, pk=pk, user=request.user)
    if is_demo_user(request.user):
        messages.warning(request, "Deleting bookmarks is disabled in the shared demo account.")
        return redirect("bookmarks:dashboard")
    title = bookmark.title
    bookmark.delete()
    messages.success(request, f'Deleted "{title}".')
    return redirect("bookmarks:dashboard")


@login_required
@require_http_methods(["POST"])
def toggle_favorite_view(request, pk: int):
    """Toggle favorite status for a bookmark."""
    bookmark = get_object_or_404(Bookmark, pk=pk, user=request.user)
    if is_demo_user(request.user):
        messages.warning(request, "Modifying favorites is disabled in the shared demo account.")
        return redirect("bookmarks:detail", pk=bookmark.pk)
    bookmark.is_favorite = not bookmark.is_favorite
    bookmark.save(update_fields=["is_favorite", "updated_at"])
    raw_next = request.POST.get("next") or ""
    if raw_next and url_has_allowed_host_and_scheme(
        raw_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(raw_next)
    return redirect("bookmarks:dashboard")


@login_required
@require_http_methods(["POST"])
def resummarize_bookmark_view(request, pk: int):
    """Re-run Gemini summarization, categorization, and tagging on a bookmark."""
    bookmark = get_object_or_404(Bookmark, pk=pk, user=request.user)
    if is_demo_user(request.user):
        messages.warning(request, "Re-summarizing seeded bookmarks is disabled in Demo Mode.")
        return redirect("bookmarks:detail", pk=bookmark.pk)
    allowed, _ = check_ai_rate_limit(request)
    if not allowed:
        messages.warning(request, "AI rate limit reached. Please wait a few minutes and try again.")
        return redirect("bookmarks:detail", pk=bookmark.pk)
    existing_categories = list(
        Category.objects.filter(user=request.user).values_list("name", flat=True)[:25]
    )
    analysis = GeminiService().analyze_bookmark(
        url=bookmark.url,
        title=bookmark.title,
        content=bookmark.extracted_content or bookmark.summary,
        existing_categories=existing_categories,
    )
    if analysis.ai_processed:
        bookmark.title = analysis.title
        bookmark.summary = analysis.summary
        bookmark.category = get_or_create_user_category(request.user, analysis.category)
        bookmark.ai_processed = True
        bookmark.ai_error = ""
        bookmark.save()
        sync_bookmark_tags(bookmark, analysis.tags)
        bookmark.refresh_search_vector()
        messages.success(request, "AI summary, category, and tags updated.")
    else:
        bookmark.ai_error = analysis.error[:255]
        bookmark.save(update_fields=["ai_error", "updated_at"])
        messages.warning(request, f"AI summarization unavailable: {analysis.error}")
    return redirect("bookmarks:detail", pk=bookmark.pk)


@login_required
@require_http_methods(["GET", "POST"])
def categories_view(request):
    """Manage user-owned bookmark categories."""
    form = CategoryForm(request.POST or None)
    if request.method == "POST":
        if is_demo_user(request.user):
            messages.warning(request, "Modifying categories is disabled in the shared demo account.")
            return redirect("bookmarks:categories")
        action = request.POST.get("action", "create")
        if action == "delete":
            cat_id = request.POST.get("category_id")
            cat = get_object_or_404(Category, pk=cat_id, user=request.user)
            cat.delete()
            messages.success(request, f'Category "{cat.name}" removed.')
            return redirect("bookmarks:categories")
        elif form.is_valid():
            cat = form.save(commit=False)
            cat.user = request.user
            # Avoid duplicate slug clash for same user
            existing = get_or_create_user_category(request.user, cat.name)
            if existing:
                existing.color = cat.color
                existing.save(update_fields=["color"])
            messages.success(request, f'Category "{cat.name}" saved.')
            return redirect("bookmarks:categories")

    categories = (
        Category.objects.filter(user=request.user)
        .annotate(bookmark_count=Count("bookmarks"))
        .order_by("name")
    )
    return render(
        request,
        "bookmarks/categories.html",
        {"categories": categories, "form": form},
    )
