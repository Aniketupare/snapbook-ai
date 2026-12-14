"""Django MVT views for user registration, login, logout, and profile/API token management."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods
from rest_framework.authtoken.models import Token

from .demo_guard import DEMO_USERNAME, is_demo_user
from .forms import LoginForm, RegisterForm


@require_http_methods(["GET", "POST"])
def register_view(request):
    """Register a new user account and issue a DRF API token for extension usage."""
    if request.user.is_authenticated:
        return redirect("bookmarks:dashboard")

    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        Token.objects.get_or_create(user=user)
        login(request, user)
        messages.success(request, "Welcome to SnapBook! Your account is ready.")
        return redirect("bookmarks:dashboard")

    return render(request, "accounts/register.html", {"form": form})


@require_http_methods(["GET", "POST"])
def login_view(request):
    """Authenticate an existing user via Django sessions."""
    if request.user.is_authenticated:
        return redirect("bookmarks:dashboard")

    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        Token.objects.get_or_create(user=user)
        login(request, user)
        raw_next = request.POST.get("next") or request.GET.get("next") or ""
        if raw_next and url_has_allowed_host_and_scheme(
            raw_next,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(raw_next)
        return redirect("bookmarks:dashboard")

    return render(
        request,
        "accounts/login.html",
        {"form": form, "next": request.GET.get("next", "")},
    )


@require_http_methods(["POST"])
def demo_login_view(request):
    """Sign into the shared read-protected demo account for instant exploration."""
    demo_user = User.objects.filter(username=DEMO_USERNAME, is_active=True).first()
    if demo_user is None:
        messages.error(request, "Demo account is not initialized. Run: python manage.py seed_demo")
        return redirect("accounts:login")

    Token.objects.get_or_create(user=demo_user)
    login(request, demo_user)
    messages.info(
        request,
        "Signed in as Demo User. Browse, search, and chat with 30 preloaded bookmarks!",
    )
    return redirect("bookmarks:dashboard")


@require_http_methods(["POST"])
@login_required
def logout_view(request):
    """Sign out the current user (POST-only for CSRF protection)."""
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("accounts:login")


@login_required
@require_http_methods(["GET", "POST"])
def profile_view(request):
    """Display user account details and manage the Chrome extension API token."""
    token, _ = Token.objects.get_or_create(user=request.user)

    if request.method == "POST" and request.POST.get("action") == "regenerate_token":
        if is_demo_user(request.user):
            messages.warning(request, "Token regeneration is disabled in the shared demo account.")
            return redirect("accounts:profile")
        token.delete()
        token = Token.objects.create(user=request.user)
        messages.success(request, "API token regenerated. Update your Chrome extension if connected.")
        return redirect("accounts:profile")

    bookmark_count = request.user.bookmarks.count() if hasattr(request.user, "bookmarks") else 0
    favorite_count = (
        request.user.bookmarks.filter(is_favorite=True).count()
        if hasattr(request.user, "bookmarks")
        else 0
    )

    return render(
        request,
        "accounts/profile.html",
        {
            "api_token": "Hidden in Demo Mode" if is_demo_user(request.user) else token.key,
            "is_demo_account": is_demo_user(request.user),
            "bookmark_count": bookmark_count,
            "favorite_count": favorite_count,
        },
    )
