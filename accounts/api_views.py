"""DRF API views for token authentication (used by Chrome Extension and API clients)."""

from django.contrib.auth import logout
from django.db import connection
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_assistant.services.gemini_service import GeminiService
from .demo_guard import is_demo_user
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


class RegisterAPIView(APIView):
    """Create a user account and return an auth token."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {"user": UserSerializer(user).data, "token": token.key},
            status=status.HTTP_201_CREATED,
        )


class LoginAPIView(APIView):
    """Authenticate with username or email and return an auth token."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(request=LoginSerializer, responses={200: UserSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_401_UNAUTHORIZED)

        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {"user": UserSerializer(user).data, "token": token.key},
            status=status.HTTP_200_OK,
        )


class LogoutAPIView(APIView):
    """Revoke the active API token and end any active session."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        if hasattr(request.user, "auth_token") and not is_demo_user(request.user):
            request.user.auth_token.delete()
        logout(request)
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class MeAPIView(APIView):
    """Return the authenticated user's profile and bookmark counts."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: UserSerializer})
    def get(self, request):
        user = request.user
        total_bookmarks = user.bookmarks.count() if hasattr(user, "bookmarks") else 0
        favorite_bookmarks = (
            user.bookmarks.filter(is_favorite=True).count()
            if hasattr(user, "bookmarks")
            else 0
        )
        return Response(
            {
                "user": UserSerializer(user).data,
                "stats": {
                    "total_bookmarks": total_bookmarks,
                    "favorite_bookmarks": favorite_bookmarks,
                },
            }
        )


class HealthCheckAPIView(APIView):
    """Report database connectivity and Gemini configuration status."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        db_ok = True
        db_error = ""
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")
        except Exception as exc:
            db_ok = False
            db_error = str(exc)[:180]

        gemini = GeminiService()
        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                "status": "ok" if db_ok else "degraded",
                "database": {
                    "vendor": connection.vendor,
                    "connected": db_ok,
                    "error": db_error,
                },
                "gemini": {
                    "configured": gemini.is_configured(),
                    "model": gemini.model,
                },
            },
            status=http_status,
        )
