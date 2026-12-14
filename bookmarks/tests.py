"""Comprehensive tests for bookmarks CRUD, isolation, extractor, search, and Gemini enrichment."""

from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from ai_assistant.models import ChatMessage
from ai_assistant.services.gemini_service import BookmarkAnalysisResult, SearchIntentSchema
from bookmarks.models import Bookmark, Category
from bookmarks.services.extractor import ExtractedPage, extract_webpage_content


class BookmarkExtractorTests(TestCase):
    """Tests for SSRF protection and HTML content extraction."""

    def test_extractor_blocks_localhost_ssrf(self):
        result = extract_webpage_content("http://127.0.0.1:8000/secret")
        self.assertFalse(result.success)
        self.assertIn("non-public", result.error)

    def test_extractor_rejects_invalid_scheme_url(self):
        result = extract_webpage_content("ftp://example.com/file.txt")
        self.assertFalse(result.success)
        self.assertIn("Invalid HTTP/HTTPS", result.error)

    @patch("bookmarks.services.extractor.socket.getaddrinfo")
    @patch("bookmarks.services.extractor.requests.get")
    def test_extractor_blocks_ssrf_redirect_before_fetching_metadata(self, mock_get, mock_dns):
        mock_dns.side_effect = lambda host, *_args: [(2, 1, 6, "", ("93.184.216.34", 0))]
        redirect_resp = MagicMock()
        redirect_resp.is_redirect = True
        redirect_resp.status_code = 302
        redirect_resp.headers = {"Location": "http://169.254.169.254/latest/meta-data/"}
        mock_get.return_value = redirect_resp

        result = extract_webpage_content("https://public.example.com/start")
        self.assertFalse(result.success)
        self.assertIn("Blocked redirect target", result.error)
        self.assertEqual(mock_get.call_count, 1)

    @patch("bookmarks.services.extractor._is_public_hostname", return_value=True)
    @patch("bookmarks.services.extractor.requests.get")
    def test_extractor_parses_article_html(self, mock_get, _mock_public):
        mock_response = MagicMock()
        mock_response.is_redirect = False
        mock_response.status_code = 200
        mock_response.url = "https://example.com/django-guide"
        mock_response.encoding = "utf-8"
        mock_response.headers = {"Content-Type": "text/html; charset=utf-8"}
        mock_response.iter_content.return_value = [
            b"<html><head><title>Django Guide</title>"
            b"<meta name='description' content='Learn Django ORM cleanly.'></head>"
            b"<body><nav>Skip menu</nav><article><h1>Django Guide</h1>"
            b"<p>Django models map Python classes directly to PostgreSQL tables cleanly.</p>"
            b"</article></body></html>"
        ]
        mock_get.return_value = mock_response

        page = extract_webpage_content("https://example.com/django-guide")
        self.assertTrue(page.success)
        self.assertEqual(page.title, "Django Guide")
        self.assertIn("PostgreSQL tables", page.content)
        self.assertNotIn("Skip menu", page.content)


class BookmarkAPITests(TestCase):
    """Tests for Bookmark CRUD, user isolation, favorites, search, and extension capture."""

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="alice", email="alice@example.com", password="StrongPassword123!"
        )
        self.user_b = User.objects.create_user(
            username="bob", email="bob@example.com", password="StrongPassword123!"
        )
        self.token_a = Token.objects.create(user=self.user_a)
        self.token_b = Token.objects.create(user=self.user_b)

        self.client_a = APIClient()
        self.client_a.credentials(HTTP_AUTHORIZATION=f"Token {self.token_a.key}")

        self.client_b = APIClient()
        self.client_b.credentials(HTTP_AUTHORIZATION=f"Token {self.token_b.key}")

    @patch("bookmarks.services.bookmark_service.extract_webpage_content")
    @patch("bookmarks.services.bookmark_service.GeminiService.analyze_bookmark")
    def test_create_bookmark_extracts_and_summarizes_with_ai(self, mock_ai, mock_extract):
        mock_extract.return_value = ExtractedPage(
            url="https://docs.djangoproject.com/en/5.2/",
            title="Django Documentation",
            content="Django is a high-level Python web framework.",
            platform="article",
            success=True,
        )
        mock_ai.return_value = BookmarkAnalysisResult(
            title="Official Django 5.2 Docs",
            summary="Comprehensive documentation for building web apps in Django.",
            category="Python",
            tags=["django", "python", "backend"],
            ai_processed=True,
        )

        res = self.client_a.post(
            "/api/bookmarks/",
            {"url": "https://docs.djangoproject.com/en/5.2/"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["title"], "Official Django 5.2 Docs")
        self.assertEqual(res.data["category_detail"]["name"], "Python")
        self.assertEqual({t["name"] for t in res.data["tags"]}, {"django", "python", "backend"})
        self.assertTrue(res.data["ai_processed"])

    def test_user_isolation_and_crud(self):
        cat = Category.objects.create(user=self.user_a, name="AI")
        bookmark = Bookmark.objects.create(
            user=self.user_a,
            url="https://example.com/ai",
            title="Private AI Note",
            summary="Important research notes",
            category=cat,
        )

        # User B cannot see or edit User A's bookmark
        list_b = self.client_b.get("/api/bookmarks/")
        self.assertEqual(list_b.status_code, status.HTTP_200_OK)
        self.assertEqual(list_b.data["count"], 0)

        detail_b = self.client_b.get(f"/api/bookmarks/{bookmark.id}/")
        self.assertEqual(detail_b.status_code, status.HTTP_404_NOT_FOUND)

        # User B cannot assign User A's category ID to User B's bookmark
        bm_b = Bookmark.objects.create(user=self.user_b, title="Bob Note")
        cross_cat = self.client_b.patch(
            f"/api/bookmarks/{bm_b.id}/",
            {"category": cat.id},
            format="json",
        )
        self.assertEqual(cross_cat.status_code, status.HTTP_400_BAD_REQUEST)
        bm_b.refresh_from_db()
        self.assertIsNone(bm_b.category)

        # User A toggles favorite
        fav_res = self.client_a.post(f"/api/bookmarks/{bookmark.id}/toggle-favorite/")
        self.assertEqual(fav_res.status_code, status.HTTP_200_OK)
        self.assertTrue(fav_res.data["is_favorite"])

        # User A updates title and tags
        patch_res = self.client_a.patch(
            f"/api/bookmarks/{bookmark.id}/",
            {"title": "Updated AI Note", "tag_names": ["ml", "gemini"]},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data["title"], "Updated AI Note")
        self.assertEqual({t["name"] for t in patch_res.data["tags"]}, {"ml", "gemini"})

        # User A deletes bookmark
        del_res = self.client_a.delete(f"/api/bookmarks/{bookmark.id}/")
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Bookmark.objects.filter(id=bookmark.id).exists())

    @patch("bookmarks.services.bookmark_service.GeminiService.analyze_bookmark")
    def test_extension_capture_endpoint(self, mock_ai):
        mock_ai.return_value = BookmarkAnalysisResult(
            title="Python Async Guide",
            summary="Explains asyncio event loops and tasks.",
            category="Programming",
            tags=["python", "asyncio"],
            ai_processed=True,
        )

        res = self.client_a.post(
            "/api/bookmarks/capture/",
            {
                "url": "https://realpython.com/async-io-python/",
                "title": "Async IO in Python",
                "content": "Async IO is a concurrent programming design.",
                "platform": "article",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["source"], Bookmark.SOURCE_EXTENSION)
        self.assertEqual(res.data["category_detail"]["name"], "Programming")

    @patch("bookmarks.services.search.GeminiService.parse_search_intent")
    def test_keyword_and_nlp_search(self, mock_intent):
        cat_py = Category.objects.create(user=self.user_a, name="Python")
        Bookmark.objects.create(
            user=self.user_a,
            url="https://youtube.com/watch?v=123",
            title="Django REST Tutorial",
            summary="Build APIs quickly",
            platform="youtube",
            category=cat_py,
            is_favorite=True,
        )
        Bookmark.objects.create(
            user=self.user_a,
            url="https://example.com/cooking",
            title="Pasta Recipe",
            summary="Tomato basil pasta",
            is_favorite=False,
        )

        # Keyword search
        kw_res = self.client_a.get("/api/bookmarks/search/?q=Pasta&mode=keyword")
        self.assertEqual(kw_res.status_code, status.HTTP_200_OK)
        self.assertEqual(kw_res.data["count"], 1)
        self.assertEqual(kw_res.data["results"][0]["title"], "Pasta Recipe")

        # Natural language search via Gemini intent
        mock_intent.return_value = SearchIntentSchema(
            keywords=["Django"],
            category="Python",
            favorites_only=True,
            platform="youtube",
        )
        nlp_res = self.client_a.get(
            "/api/bookmarks/search/?q=show my favorite django videos on youtube&mode=nlp"
        )
        self.assertEqual(nlp_res.status_code, status.HTTP_200_OK)
        self.assertTrue(nlp_res.data["meta"]["used_ai"])
        self.assertEqual(nlp_res.data["count"], 1)
        self.assertEqual(nlp_res.data["results"][0]["title"], "Django REST Tutorial")


class BookmarkMVTTests(TestCase):
    """End-to-end tests for Django MVT pages, templates, and user auth protection."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="mvtuser", email="mvt@example.com", password="StrongPassword123!"
        )

    def test_dashboard_requires_login(self):
        res = self.client.get(reverse("bookmarks:dashboard"))
        self.assertEqual(res.status_code, 302)
        self.assertIn("/accounts/login/", res.url)

    @patch("bookmarks.services.bookmark_service.GeminiService.analyze_bookmark")
    def test_mvt_pages_render_and_crud_flow(self, mock_ai):
        mock_ai.return_value = BookmarkAnalysisResult(
            title="MVT Guide",
            summary="Explains Django MVT templates.",
            category="Django",
            tags=["django", "mvt"],
            ai_processed=True,
        )

        self.client.force_login(self.user)

        # Dashboard renders
        dash = self.client.get(reverse("bookmarks:dashboard"))
        self.assertEqual(dash.status_code, 200)

        # Add bookmark via MVT POST
        add_res = self.client.post(
            reverse("bookmarks:add"),
            {"title": "MVT Guide", "content": "Django uses Models, Views, and Templates."},
            follow=True,
        )
        self.assertEqual(add_res.status_code, 200)
        bm = Bookmark.objects.get(user=self.user)

        # Detail, categories, profile, chat, and Swagger docs render
        self.assertEqual(self.client.get(reverse("bookmarks:detail", args=[bm.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("bookmarks:categories")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)
        self.assertEqual(self.client.get(reverse("ai_assistant:chat")).status_code, 200)
        self.assertEqual(self.client.get(reverse("api-docs")).status_code, 200)
        self.assertEqual(self.client.get(reverse("api-schema")).status_code, 200)
        self.assertEqual(self.client.get(reverse("api-redoc")).status_code, 200)

        # Toggle favorite & edit via MVT
        fav_res = self.client.post(reverse("bookmarks:toggle_favorite", args=[bm.pk]))
        self.assertEqual(fav_res.status_code, 302)
        bm.refresh_from_db()
        self.assertTrue(bm.is_favorite)

        edit_res = self.client.post(
            reverse("bookmarks:edit", args=[bm.pk]),
            {
                "title": "Updated MVT Guide",
                "url": "",
                "summary": "Updated summary",
                "category_name": "Web Dev",
                "tags_input": "python, web",
                "is_favorite": "on",
            },
        )
        self.assertEqual(edit_res.status_code, 302)
        bm.refresh_from_db()
        self.assertEqual(bm.title, "Updated MVT Guide")
        self.assertEqual(bm.category.name, "Web Dev")

        # Delete via MVT
        del_res = self.client.post(reverse("bookmarks:delete", args=[bm.pk]))
        self.assertEqual(del_res.status_code, 302)
        self.assertFalse(Bookmark.objects.filter(pk=bm.pk).exists())


class DemoSeedAndProtectionTests(TestCase):
    """Tests for idempotent seed_demo, Try Demo login, and shared demo protections."""

    def setUp(self):
        cache.clear()

    def test_seed_demo_is_idempotent_and_preserves_other_users(self):
        other_user = User.objects.create_user(
            username="existing_normal_user",
            email="normal@example.com",
            password="StrongPassword123!",
        )
        other_bm = Bookmark.objects.create(user=other_user, title="User Private Bookmark")

        call_command("seed_demo")
        demo_user = User.objects.get(username="demo")
        self.assertFalse(demo_user.is_staff)
        self.assertFalse(demo_user.is_superuser)
        self.assertEqual(demo_user.email, "demo@example.com")
        self.assertEqual(Bookmark.objects.filter(user=demo_user).count(), 30)
        self.assertEqual(Category.objects.filter(user=demo_user).count(), 8)

        # Running seed_demo again must not duplicate records or delete other user data
        call_command("seed_demo")
        self.assertEqual(Bookmark.objects.filter(user=demo_user).count(), 30)
        self.assertEqual(Category.objects.filter(user=demo_user).count(), 8)
        self.assertTrue(Bookmark.objects.filter(pk=other_bm.pk).exists())

    def test_try_demo_login_and_destructive_protections(self):
        call_command("seed_demo")
        demo_user = User.objects.get(username="demo")
        sample_bm = Bookmark.objects.filter(user=demo_user).first()
        sample_cat = Category.objects.filter(user=demo_user).first()

        # Login page displays Try Demo button and logs in via POST
        login_page = self.client.get(reverse("accounts:login"))
        self.assertContains(login_page, "Try Demo")

        demo_res = self.client.post(reverse("accounts:demo_login"), follow=True)
        self.assertEqual(demo_res.status_code, 200)
        self.assertContains(demo_res, "Demo Mode")

        # MVT destructive routes are blocked without modifying seeded data
        self.client.post(reverse("bookmarks:delete", args=[sample_bm.pk]))
        self.assertTrue(Bookmark.objects.filter(pk=sample_bm.pk).exists())

        orig_title = sample_bm.title
        self.client.post(
            reverse("bookmarks:edit", args=[sample_bm.pk]),
            {"title": "Hacked Title", "url": sample_bm.url, "summary": "Hacked"},
        )
        sample_bm.refresh_from_db()
        self.assertEqual(sample_bm.title, orig_title)

        # Profile token regeneration is blocked and token is masked
        token_before = demo_user.auth_token.key
        prof_res = self.client.post(
            reverse("accounts:profile"),
            {"action": "regenerate_token"},
            follow=True,
        )
        self.assertEqual(prof_res.status_code, 200)
        demo_user.auth_token.refresh_from_db()
        self.assertEqual(demo_user.auth_token.key, token_before)
        self.assertNotContains(prof_res, token_before)

        # DRF API destructive endpoints return 403 for demo user
        api_client = APIClient()
        api_client.credentials(HTTP_AUTHORIZATION=f"Token {token_before}")
        self.assertEqual(
            api_client.post("/api/bookmarks/", {"title": "Spam"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            api_client.delete(f"/api/bookmarks/{sample_bm.pk}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            api_client.delete(f"/api/categories/{sample_cat.pk}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            api_client.delete("/api/chat/clear/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            api_client.post(f"/api/bookmarks/{sample_bm.pk}/toggle-favorite/").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    @patch("ai_assistant.services.chatbot.GeminiService.answer_bookmark_question")
    def test_demo_chat_sessions_are_isolated_between_visitors(self, mock_answer):
        call_command("seed_demo")
        mock_answer.return_value = "Here is a grounded demo response."

        visitor_a = self.client
        visitor_a.post(reverse("accounts:demo_login"))
        visitor_a.post(reverse("ai_assistant:chat"), {"question": "Visitor A private prompt"})

        from django.test import Client
        visitor_b = Client()
        visitor_b.post(reverse("accounts:demo_login"))
        b_chat = visitor_b.get(reverse("ai_assistant:chat"))
        self.assertEqual(b_chat.status_code, 200)
        self.assertNotContains(b_chat, "Visitor A private prompt")
        self.assertEqual(ChatMessage.objects.filter(user__username="demo").count(), 0)

    @patch("ai_assistant.services.chatbot.GeminiService.answer_bookmark_question")
    def test_production_ai_rate_limit_applies_to_all_users(self, mock_answer):
        from accounts.demo_guard import USER_AI_LIMIT
        call_command("seed_demo")
        mock_answer.return_value = "Mocked Gemini answer."

        normal_user = User.objects.create_user(
            username="quota_user",
            email="quota@example.com",
            password="StrongPassword123!",
        )
        normal_token = Token.objects.create(user=normal_user)
        normal_client = APIClient()
        normal_client.credentials(HTTP_AUTHORIZATION=f"Token {normal_token.key}")

        for _ in range(USER_AI_LIMIT):
            r = normal_client.post("/api/chat/ask/", {"question": "Summarize"}, format="json")
            self.assertEqual(r.status_code, status.HTTP_200_OK)

        throttled = normal_client.post("/api/chat/ask/", {"question": "One over limit"}, format="json")
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    @patch("ai_assistant.services.chatbot.GeminiService.answer_bookmark_question")
    def test_demo_ai_rate_limit_applies_only_to_demo_user(self, mock_answer):
        call_command("seed_demo")
        demo_user = User.objects.get(username="demo")
        mock_answer.return_value = "PostgreSQL GIN indexes speed up full-text search."

        api_client = APIClient()
        api_client.credentials(HTTP_AUTHORIZATION=f"Token {demo_user.auth_token.key}")

        # 12 allowed requests in window, 13th returns 429
        for _ in range(12):
            res = api_client.post(
                "/api/chat/ask/",
                {"question": "How do GIN indexes work in PostgreSQL?"},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK)

        blocked = api_client.post(
            "/api/chat/ask/",
            {"question": "One more question"},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        # Normal registered user is unaffected by demo rate limit
        normal_user = User.objects.create_user(
            username="normal_unlimited",
            email="unlimited@example.com",
            password="StrongPassword123!",
        )
        normal_token = Token.objects.create(user=normal_user)
        normal_client = APIClient()
        normal_client.credentials(HTTP_AUTHORIZATION=f"Token {normal_token.key}")
        normal_res = normal_client.post(
            "/api/chat/ask/",
            {"question": "What did I save?"},
            format="json",
        )
        self.assertEqual(normal_res.status_code, status.HTTP_200_OK)

