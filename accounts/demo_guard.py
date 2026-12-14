"""Protective guards and production Gemini AI rate limiting for all users."""

import os
from typing import Tuple

from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache

DEMO_USERNAME = "demo"
DEMO_AI_LIMIT = int(os.getenv("DEMO_AI_LIMIT", "12"))
USER_AI_LIMIT = int(os.getenv("USER_AI_LIMIT", "30"))
AI_RATE_WINDOW_SECONDS = int(os.getenv("AI_RATE_WINDOW_SECONDS", "900"))  # 15 minutes


def is_demo_user(user: AbstractBaseUser | None) -> bool:
    """Return True only when the authenticated user is the shared demo account."""
    return bool(user and getattr(user, "is_authenticated", False) and user.username == DEMO_USERNAME)


def _client_identifier(request) -> str:
    """Build a best-effort client identifier for rate limiting demo AI requests."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "unknown")
    return ip or "unknown"


def check_ai_rate_limit(request) -> Tuple[bool, int]:
    """
    Enforce sliding-window Gemini AI rate limits for ALL users.

    - Shared demo account: capped per client IP (DEMO_AI_LIMIT per 15 min).
    - Registered users: capped per user ID (USER_AI_LIMIT per 15 min).

    Returns (allowed: bool, remaining: int).
    """
    user = getattr(request, "user", None)
    if not user or not getattr(user, "is_authenticated", False):
        return False, 0

    if is_demo_user(user):
        key = f"snapbook:demo_ai:{_client_identifier(request)}"
        limit = DEMO_AI_LIMIT
    else:
        key = f"snapbook:user_ai:{user.pk}"
        limit = USER_AI_LIMIT

    count = cache.get(key)
    if count is None:
        cache.set(key, 1, timeout=AI_RATE_WINDOW_SECONDS)
        return True, max(0, limit - 1)

    if count >= limit:
        return False, 0

    try:
        new_count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=AI_RATE_WINDOW_SECONDS)
        new_count = 1
    return True, max(0, limit - new_count)


# Backwards-compatible alias
check_demo_ai_rate_limit = check_ai_rate_limit
