"""Protective guards and AI rate-limiting for the shared public demo account."""

from typing import Tuple

from django.contrib.auth.models import AbstractBaseUser
from django.core.cache import cache

DEMO_USERNAME = "demo"
DEMO_AI_LIMIT = 12
DEMO_AI_WINDOW_SECONDS = 900  # 15 minutes


def is_demo_user(user: AbstractBaseUser | None) -> bool:
    """Return True only when the authenticated user is the shared demo account."""
    return bool(user and getattr(user, "is_authenticated", False) and user.username == DEMO_USERNAME)


def _client_identifier(request) -> str:
    """Build a best-effort client identifier for rate limiting demo AI requests."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "unknown")
    return ip or "unknown"


def check_demo_ai_rate_limit(request) -> Tuple[bool, int]:
    """
    Enforce a per-client sliding window cap on Gemini calls for the shared demo user.

    Normal registered users bypass this limiter completely.
    Returns (allowed: bool, remaining: int).
    """
    if not is_demo_user(getattr(request, "user", None)):
        return True, DEMO_AI_LIMIT

    key = f"snapbook:demo_ai:{_client_identifier(request)}"
    count = cache.get(key)
    if count is None:
        cache.set(key, 1, timeout=DEMO_AI_WINDOW_SECONDS)
        return True, DEMO_AI_LIMIT - 1

    if count >= DEMO_AI_LIMIT:
        return False, 0

    try:
        new_count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=DEMO_AI_WINDOW_SECONDS)
        new_count = 1
    return True, max(0, DEMO_AI_LIMIT - new_count)
