"""Unit and API integration tests for the accounts module."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .forms import RegisterForm


class AccountsFormTests(TestCase):
    """Tests for MVT registration and login forms."""

    def test_register_form_rejects_duplicate_email(self):
        User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPassword123!",
        )
        form = RegisterForm(
            data={
                "username": "alice2",
                "email": "ALICE@example.com",
                "password1": "StrongPassword123!",
                "password2": "StrongPassword123!",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_register_form_valid_creates_user(self):
        form = RegisterForm(
            data={
                "username": "bob",
                "email": "bob@example.com",
                "password1": "StrongPassword123!",
                "password2": "StrongPassword123!",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertEqual(user.email, "bob@example.com")


class AccountsAPITests(TestCase):
    """Tests for DRF token authentication endpoints."""

    def setUp(self):
        self.client = APIClient()

    def test_register_api_returns_token_and_creates_user(self):
        url = reverse("api-register")
        payload = {
            "username": "newdev",
            "email": "newdev@example.com",
            "password": "StrongPassword123!",
            "password_confirm": "StrongPassword123!",
        }
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["username"], "newdev")
        self.assertTrue(Token.objects.filter(user__username="newdev").exists())

    def test_login_api_supports_username_and_email(self):
        User.objects.create_user(
            username="charlie",
            email="charlie@example.com",
            password="StrongPassword123!",
        )
        url = reverse("api-login")

        # Login with username
        res_user = self.client.post(
            url,
            {"username": "charlie", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(res_user.status_code, status.HTTP_200_OK)
        self.assertIn("token", res_user.data)

        # Login with email
        res_email = self.client.post(
            url,
            {"username": "charlie@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(res_email.status_code, status.HTTP_200_OK)
        self.assertEqual(res_email.data["token"], res_user.data["token"])

    def test_login_api_rejects_invalid_credentials(self):
        User.objects.create_user(
            username="dana",
            email="dana@example.com",
            password="StrongPassword123!",
        )
        res = self.client.post(
            reverse("api-login"),
            {"username": "dana", "password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_and_logout_api_require_and_revoke_token(self):
        user = User.objects.create_user(
            username="eve",
            email="eve@example.com",
            password="StrongPassword123!",
        )
        token = Token.objects.create(user=user)

        # Unauthenticated request denied
        unauth = self.client.get(reverse("api-me"))
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        # Authenticated request succeeds
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        me_res = self.client.get(reverse("api-me"))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data["user"]["username"], "eve")

        # Logout revokes token
        logout_res = self.client.post(reverse("api-logout"))
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        self.assertFalse(Token.objects.filter(user=user).exists())

    def test_login_mvt_prevents_open_redirect(self):
        User.objects.create_user(
            username="safeuser",
            email="safe@example.com",
            password="StrongPassword123!",
        )
        res = self.client.post(
            reverse("accounts:login"),
            {
                "username": "safeuser",
                "password": "StrongPassword123!",
                "next": "https://evil.example.com/phish",
            },
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.url, reverse("bookmarks:dashboard"))

    def test_health_endpoint_reports_db_and_gemini_model(self):
        res = self.client.get(reverse("api-health"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "ok")
        self.assertTrue(res.data["database"]["connected"])
        self.assertIn("model", res.data["gemini"])
