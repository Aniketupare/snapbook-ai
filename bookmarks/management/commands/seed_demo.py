"""Idempotent management command to seed the demo user and 30 realistic bookmarks."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token

from bookmarks.models import Bookmark, Category
from bookmarks.services.bookmark_service import get_or_create_user_category, sync_bookmark_tags

DEMO_USERNAME = "demo"
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "SnapBookDemo@2026"

CATEGORY_COLORS = {
    "Python Programming": "#3776ab",
    "Django Development": "#0c4b33",
    "Artificial Intelligence": "#8b5cf6",
    "Web Development": "#0ea5e9",
    "Database and SQL": "#f59e0b",
    "Interview Preparation": "#ec4899",
    "Productivity": "#10b981",
    "Career Development": "#6366f1",
}

DEMO_BOOKMARKS = [
    # 1. Python Programming (4)
    {
        "category": "Python Programming",
        "url": "https://docs.python.org/3/library/asyncio.html",
        "title": "Python asyncio — Asynchronous I/O Documentation",
        "summary": "Official reference for writing concurrent Python code using async/await, event loops, Tasks, and synchronization primitives. Ideal for high-concurrency network services and API clients.",
        "tags": ["python", "asyncio", "concurrency", "backend"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 1,
        "extracted_content": (
            "[Sample Extracted Content] asyncio is a library to write concurrent code using the async/await syntax. "
            "It provides high-level APIs for running Python coroutines concurrently, performing network I/O, "
            "managing subprocesses, and coordinating tasks with asyncio.gather, TaskGroup, and queues."
        ),
    },
    {
        "category": "Python Programming",
        "url": "https://docs.python.org/3/library/dataclasses.html",
        "title": "Python Data Classes & Type Hints Guide",
        "summary": "Explains how @dataclass reduces boilerplate for structured data containers by generating __init__, __repr__, and __eq__ automatically, with support for frozen immutability and slots.",
        "tags": ["python", "dataclasses", "typing", "clean-code"],
        "platform": "article",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": False,
        "days_ago": 3,
        "extracted_content": (
            "[Sample Extracted Content] The dataclasses module provides a decorator and functions for automatically "
            "adding generated special methods to user-defined classes. Using frozen=True and slots=True improves "
            "immutability and memory efficiency for service-layer DTOs."
        ),
    },
    {
        "category": "Python Programming",
        "url": "https://realpython.com/python-testing/",
        "title": "Getting Started With Testing in Python",
        "summary": "Practical walkthrough of unit and integration testing using unittest, mocking external APIs with unittest.mock, and structuring test suites for maintainable Python applications.",
        "tags": ["python", "testing", "unittest", "mocking"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 6,
        "extracted_content": (
            "[Sample Extracted Content] Automated tests verify business logic and catch regressions early. "
            "Use unittest.mock.patch to isolate external HTTP calls and AI APIs while testing real database "
            "behavior in isolated test databases."
        ),
    },
    {
        "category": "Python Programming",
        "url": "https://docs.python.org/3/library/venv.html",
        "title": "Python Virtual Environments and Dependency Isolation",
        "summary": "Covers creating lightweight isolated Python environments using python -m venv and pinning reproducible dependencies with pip and requirements.txt.",
        "tags": ["python", "venv", "pip", "packaging"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 14,
        "extracted_content": (
            "[Sample Extracted Content] The venv module supports creating lightweight virtual environments, each with "
            "its own independent set of Python packages installed in its site directories, preventing version "
            "conflicts across projects."
        ),
    },
    # 2. Django Development (4)
    {
        "category": "Django Development",
        "url": "https://docs.djangoproject.com/en/5.2/topics/db/queries/",
        "title": "Django ORM Queries, select_related, and Prefetching",
        "summary": "Deep dive into Django QuerySets, avoiding N+1 queries with select_related and prefetch_related, and composing complex filters cleanly with Q and Exists expressions.",
        "tags": ["django", "orm", "performance", "python"],
        "platform": "article",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": True,
        "days_ago": 2,
        "extracted_content": (
            "[Sample Extracted Content] Django QuerySets are lazy and evaluated only when iterated. Use select_related "
            "for single-valued ForeignKey joins and prefetch_related for ManyToMany relationships, and use Exists "
            "subqueries to avoid duplicate rows during M2M filtering."
        ),
    },
    {
        "category": "Django Development",
        "url": "https://www.django-rest-framework.org/api-guide/authentication/",
        "title": "Django REST Framework Authentication & Permissions",
        "summary": "Explains SessionAuthentication, TokenAuthentication, custom permission classes, and scoping ViewSet querysets so users can only access their own resources.",
        "tags": ["django", "drf", "authentication", "rest-api"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 4,
        "extracted_content": (
            "[Sample Extracted Content] DRF supports combining TokenAuthentication for external clients like browser "
            "extensions with SessionAuthentication for same-origin web apps. Always override get_queryset() to filter "
            "objects by request.user and validate related foreign keys against user ownership."
        ),
    },
    {
        "category": "Django Development",
        "url": "https://docs.djangoproject.com/en/5.2/ref/contrib/postgres/search/",
        "title": "Full-Text Search in Django with PostgreSQL",
        "summary": "Shows how to configure SearchVectorField, SearchQuery, SearchRank, and GIN indexes in Django to deliver fast relevance-ranked document search on PostgreSQL.",
        "tags": ["django", "postgresql", "full-text-search", "gin"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 8,
        "extracted_content": (
            "[Sample Extracted Content] django.contrib.postgres.search exposes SearchVector, SearchQuery, and "
            "SearchRank. Weighting fields (A for title, B for summary, C for body) and indexing a tsvector "
            "column with GIN dramatically improves full-text query latency."
        ),
    },
    {
        "category": "Django Development",
        "url": "https://docs.djangoproject.com/en/5.2/topics/security/",
        "title": "Security in Django: CSRF, XSS, and Redirect Validation",
        "summary": "Covers Django's built-in protections against Cross-Site Scripting, CSRF attacks, SQL injection, and validating redirect targets with url_has_allowed_host_and_scheme.",
        "tags": ["django", "security", "csrf", "owasp"],
        "platform": "article",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": False,
        "days_ago": 17,
        "extracted_content": (
            "[Sample Extracted Content] Django templates escape variables by default to prevent XSS, and "
            "CsrfViewMiddleware protects state-changing POST forms. Always validate user-supplied next URLs with "
            "url_has_allowed_host_and_scheme before redirecting."
        ),
    },
    # 3. Artificial Intelligence (4)
    {
        "category": "Artificial Intelligence",
        "url": "https://ai.google.dev/gemini-api/docs/structured-output",
        "title": "Gemini API Structured Outputs with JSON Schema & Pydantic",
        "summary": "Demonstrates constraining Google Gemini model responses to a strict JSON schema defined via Pydantic so downstream Python services receive reliable typed fields.",
        "tags": ["gemini", "llm", "structured-output", "pydantic"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 1,
        "extracted_content": (
            "[Sample Extracted Content] Structured outputs force Gemini responses to conform to a JSON Schema or "
            "Pydantic BaseModel. This eliminates fragile regex parsing for automated bookmark title, summary, "
            "category, and tag extraction."
        ),
    },
    {
        "category": "Artificial Intelligence",
        "url": "https://ai.google.dev/gemini-api/docs/interactions",
        "title": "Google GenAI Python SDK Interactions API Guide",
        "summary": "Overview of the modern google-genai SDK client.interactions.create interface, system instructions, timeouts, and model fallback strategies for production apps.",
        "tags": ["gemini", "google-genai", "ai", "sdk"],
        "platform": "article",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": False,
        "days_ago": 5,
        "extracted_content": (
            "[Sample Extracted Content] The official google-genai SDK replaces legacy google-generativeai packages. "
            "Using explicit HTTP timeouts and a secondary fallback model protects web endpoints against temporary "
            "503 high-demand spikes or 429 rate limits."
        ),
    },
    {
        "category": "Artificial Intelligence",
        "url": "https://genai.owasp.org/llmrisk/llm01-prompt-injection/",
        "title": "OWASP LLM01: Prompt Injection Prevention Patterns",
        "summary": "Outlines defense-in-depth strategies against indirect prompt injection when feeding untrusted webpage text into LLMs, including delimiter isolation and strict schemas.",
        "tags": ["ai-security", "prompt-injection", "owasp", "llm"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 10,
        "extracted_content": (
            "[Sample Extracted Content] Indirect prompt injection occurs when untrusted web pages embed hidden "
            "directives. Wrap untrusted content inside escaped boundary tags, reinforce instruction hierarchy in "
            "system_instruction, and avoid executing raw LLM-generated SQL."
        ),
    },
    {
        "category": "Artificial Intelligence",
        "url": "https://www.anthropic.com/research/building-effective-agents",
        "title": "Retrieval-Augmented Generation & Grounded Q&A Design",
        "summary": "Practical patterns for grounding LLM chatbots on private user documents with explicit source citations and deterministic fallbacks when context is insufficient.",
        "tags": ["rag", "chatbot", "citations", "ai"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 19,
        "extracted_content": (
            "[Sample Extracted Content] Grounded Q&A retrieves relevant user documents first, passes only scoped "
            "excerpts to the model, instructs it to cite document titles and URLs, and explicitly refuse guessing "
            "when saved records lack the answer."
        ),
    },
    # 4. Web Development (4)
    {
        "category": "Web Development",
        "url": "https://getbootstrap.com/docs/5.3/getting-started/introduction/",
        "title": "Bootstrap 5.3 Responsive Grid & Dark Mode Guide",
        "summary": "Reference for building responsive mobile-first layouts with Bootstrap 5.3 grid classes and native data-bs-theme light/dark color-scheme synchronization.",
        "tags": ["bootstrap", "css", "responsive", "dark-mode"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 4,
        "extracted_content": (
            "[Sample Extracted Content] Bootstrap 5.3 introduces built-in color modes via data-bs-theme='dark' and "
            "responsive row-cols utilities. Syncing data-bs-theme with <meta name='color-scheme'> before first paint "
            "prevents flashes of the wrong theme."
        ),
    },
    {
        "category": "Web Development",
        "url": "https://developer.chrome.com/docs/extensions/develop/migrate/what-is-mv3",
        "title": "Chrome Extensions Manifest V3 Architecture",
        "summary": "Explains Manifest V3 service workers, chrome.storage persistence, chrome.alarms scheduling, and activeTab/scripting permissions for secure browser extensions.",
        "tags": ["chrome-extension", "manifest-v3", "javascript", "browser"],
        "platform": "article",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": True,
        "days_ago": 7,
        "extracted_content": (
            "[Sample Extracted Content] Manifest V3 replaces persistent background pages with ephemeral service "
            "workers. Never store state in global JS variables; persist tokens in chrome.storage.local, use "
            "chrome.alarms instead of setTimeout, and send API requests from the extension origin."
        ),
    },
    {
        "category": "Web Development",
        "url": "https://developer.mozilla.org/en-US/docs/Web/HTML/Element/dialog",
        "title": "MDN: Native HTML <dialog> and Popover API",
        "summary": "Covers accessible modal confirmation dialogs using showModal(), top-layer rendering, Esc dismissal, and overscroll-behavior scroll containment.",
        "tags": ["html5", "accessibility", "dialog", "mdn"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 12,
        "extracted_content": (
            "[Sample Extracted Content] The native <dialog> element opened with showModal() automatically manages "
            "focus containment, makes background content inert, provides ::backdrop styling, and closes on Esc "
            "without custom focus-trap libraries."
        ),
    },
    {
        "category": "Web Development",
        "url": "https://github.com/mozilla/readability",
        "title": "Mozilla Readability.js — Webpage Article Extraction",
        "summary": "Open-source JavaScript library behind Firefox Reader View used in browser extensions to strip clutter and extract clean article text and titles.",
        "tags": ["javascript", "readability", "scraping", "github"],
        "platform": "github",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": False,
        "days_ago": 21,
        "extracted_content": (
            "[Sample Extracted Content] Readability parses a cloned DOM document and scores text blocks to extract "
            "clean article body content, author bylines, and site names for offline reading or AI summarization."
        ),
    },
    # 5. Database and SQL (4)
    {
        "category": "Database and SQL",
        "url": "https://www.postgresql.org/docs/current/textsearch-indexes.html",
        "title": "PostgreSQL GIN and GiST Indexes for Full-Text Search",
        "summary": "Compares GIN and GiST index performance in PostgreSQL for tsvector columns, explaining why GIN indexes provide faster lookups for text-heavy bookmark search.",
        "tags": ["postgresql", "gin-index", "tsvector", "sql"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 2,
        "extracted_content": (
            "[Sample Extracted Content] GIN (Generalized Inverted Index) stores lexeme-to-row postings lists and is "
            "the recommended index type for PostgreSQL full-text search on tsvector columns, delivering fast query "
            "lookups across thousands of documents."
        ),
    },
    {
        "category": "Database and SQL",
        "url": "https://www.postgresql.org/docs/current/sql-explain.html",
        "title": "Using PostgreSQL EXPLAIN ANALYZE to Diagnose Slow Queries",
        "summary": "Guide to reading PostgreSQL query execution plans, spotting sequential scans vs index scans, and tuning composite B-tree indexes for user-scoped queries.",
        "tags": ["postgresql", "query-tuning", "sql", "indexing"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 9,
        "extracted_content": (
            "[Sample Extracted Content] EXPLAIN ANALYZE executes a query and reports actual row counts and timings. "
            "Adding composite B-tree indexes on (user_id, created_at DESC) and (user_id, is_favorite) keeps "
            "multi-tenant dashboard pagination fast."
        ),
    },
    {
        "category": "Database and SQL",
        "url": "https://use-the-index-luke.com/",
        "title": "Use The Index, Luke — SQL Indexing & Normalization",
        "summary": "Developer-focused guide to B-tree index ordering, avoiding leading-wildcard LIKE pitfalls, and designing relational schemas with proper foreign key constraints.",
        "tags": ["sql", "database-design", "indexing", "normalization"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 15,
        "extracted_content": (
            "[Sample Extracted Content] Proper column order in composite indexes matters: equality predicates like "
            "user_id should precede range or sort columns like created_at. Foreign keys with ON DELETE CASCADE or "
            "SET NULL maintain referential integrity."
        ),
    },
    {
        "category": "Database and SQL",
        "url": "https://www.psycopg.org/psycopg3/docs/",
        "title": "Psycopg 3 — Modern PostgreSQL Adapter for Python & Django",
        "summary": "Documentation for psycopg3 covering binary wheels, prepared statements, connection pooling, and Django 5 PostgreSQL backend integration.",
        "tags": ["psycopg3", "postgresql", "python", "django"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 24,
        "extracted_content": (
            "[Sample Extracted Content] Psycopg 3 is the modern PostgreSQL adapter supported by Django 5. It uses "
            "server-side parameter binding by default, protecting against SQL injection and supporting async I/O."
        ),
    },
    # 6. Interview Preparation (4)
    {
        "category": "Interview Preparation",
        "url": "https://github.com/donnemartin/system-design-primer",
        "title": "System Design Primer — Scalability, Caching & Databases",
        "summary": "Comprehensive open-source guide to load balancing, database indexing, rate limiting, caching strategies, and trade-offs tested in backend engineering interviews.",
        "tags": ["system-design", "interviews", "architecture", "github"],
        "platform": "github",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 3,
        "extracted_content": (
            "[Sample Extracted Content] Covers key system design building blocks: relational vs NoSQL storage, "
            "read replicas, CDN static caching, token-bucket rate limiting for expensive AI endpoints, and "
            "graceful degradation when upstream dependencies experience outages."
        ),
    },
    {
        "category": "Interview Preparation",
        "url": "https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html",
        "title": "OWASP SSRF Prevention Cheat Sheet",
        "summary": "Essential security interview reference explaining how Server-Side Request Forgery attacks target internal metadata IPs and why per-hop redirect validation is mandatory.",
        "tags": ["ssrf", "security", "interviews", "owasp"],
        "platform": "article",
        "source": Bookmark.SOURCE_EXTENSION,
        "is_favorite": True,
        "days_ago": 5,
        "extracted_content": (
            "[Sample Extracted Content] When an application fetches user-supplied URLs, attackers can target "
            "127.0.0.1 or 169.254.169.254. Disable automatic redirects, resolve DNS and block private/loopback IP "
            "ranges on every hop, and restrict schemes to HTTP/HTTPS."
        ),
    },
    {
        "category": "Interview Preparation",
        "url": "https://neetcode.io/roadmap",
        "title": "NeetCode Data Structures & Algorithms Roadmap",
        "summary": "Structured progression of coding interview topics from arrays, hash maps, and two pointers to trees, graphs, and dynamic programming.",
        "tags": ["dsa", "algorithms", "coding-interview", "python"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 11,
        "extracted_content": (
            "[Sample Extracted Content] Prioritizes high-frequency interview patterns: hash tables for O(1) lookup, "
            "sliding windows, BFS/DFS graph traversal, heaps, and binary search."
        ),
    },
    {
        "category": "Interview Preparation",
        "url": "https://www.youtube.com/watch?v=0sOvCWFmrtA",
        "title": "Python Backend & REST API Design Best Practices",
        "summary": "Covers HTTP status semantics, pagination, idempotency, OpenAPI documentation, and structuring modular Django/DRF services for technical walkthroughs.",
        "tags": ["rest-api", "backend", "youtube", "interviews"],
        "platform": "youtube",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 22,
        "extracted_content": (
            "[Sample Extracted Content] Well-designed REST APIs return consistent status codes (201 Created, 400 "
            "Validation Error, 401 Unauthorized, 403 Forbidden, 404 Not Found), paginate list endpoints, and expose "
            "OpenAPI schemas for client consumers."
        ),
    },
    # 7. Productivity (3)
    {
        "category": "Productivity",
        "url": "https://fortelabs.com/blog/basboverview/",
        "title": "Building a Second Brain — Capture, Organize, Distill",
        "summary": "Framework for turning scattered web articles and videos into a searchable personal knowledge base organized by actionable categories and concise summaries.",
        "tags": ["pkm", "second-brain", "notes", "productivity"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 6,
        "extracted_content": (
            "[Sample Extracted Content] A personal knowledge system succeeds when capturing takes one click and "
            "retrieval is effortless. Summarizing saved resources immediately makes future review and Q&A fast."
        ),
    },
    {
        "category": "Productivity",
        "url": "https://www.atlassian.com/git/tutorials/comparing-workflows/feature-branch-workflow",
        "title": "Git Feature Branch Workflow & Clean Commit Hygiene",
        "summary": "Practical guide to organizing feature branches, writing clear commit messages, and keeping secrets like .env out of version control with .gitignore.",
        "tags": ["git", "workflow", "developer-tools", "productivity"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 16,
        "extracted_content": (
            "[Sample Extracted Content] Keep commits atomic, review git status and git diff before pushing, and "
            "provide a .env.example template while keeping actual credentials inside .gitignore."
        ),
    },
    {
        "category": "Productivity",
        "url": "https://drf-spectacular.readthedocs.io/en/latest/",
        "title": "drf-spectacular — Automated OpenAPI 3 Schema & Swagger UI",
        "summary": "Eliminates manual API doc drift by generating live Swagger UI and ReDoc documentation directly from Django REST Framework serializers and ViewSets.",
        "tags": ["openapi", "swagger", "drf", "documentation"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 26,
        "extracted_content": (
            "[Sample Extracted Content] drf-spectacular inspects DRF views, serializers, and @extend_schema "
            "decorators to generate an accurate OpenAPI 3.0 specification and interactive Swagger UI."
        ),
    },
    # 8. Career Development (3)
    {
        "category": "Career Development",
        "url": "https://roadmap.sh/backend",
        "title": "Backend Developer Roadmap — Skills, Databases & APIs",
        "summary": "Interactive skill map for backend engineers covering Python, relational databases, REST APIs, authentication, security, testing, and cloud deployment.",
        "tags": ["career", "backend", "roadmap", "learning"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": True,
        "days_ago": 7,
        "extracted_content": (
            "[Sample Extracted Content] Strong backend portfolios demonstrate end-to-end ownership: relational data "
            "modeling in PostgreSQL, secure auth, automated tests, third-party API resilience, and clear documentation."
        ),
    },
    {
        "category": "Career Development",
        "url": "https://www.makeareadme.com/",
        "title": "Make a README — Writing Portfolio-Ready Documentation",
        "summary": "Checklist for crafting GitHub READMEs that stand out to recruiters: clear value proposition, architecture diagrams, reproducible setup steps, and honest limitations.",
        "tags": ["github", "readme", "portfolio", "career"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 18,
        "extracted_content": (
            "[Sample Extracted Content] Recruiters scan GitHub READMEs in seconds. Include architecture diagrams, "
            "exact setup commands, live demo credentials, test results, and a concise tech stack summary."
        ),
    },
    {
        "category": "Career Development",
        "url": "https://engineering.atspotify.com/",
        "title": "Writing Architecture Decision Records for Engineering Reviews",
        "summary": "Explains how to articulate technical trade-offs, security decisions, and database choices clearly during code reviews and system design interviews.",
        "tags": ["engineering", "architecture", "communication", "career"],
        "platform": "article",
        "source": Bookmark.SOURCE_WEB,
        "is_favorite": False,
        "days_ago": 28,
        "extracted_content": (
            "[Sample Extracted Content] Explaining why a design was chosen—such as replacing dynamic SQL with "
            "structured ORM intent or adding per-hop SSRF checks—demonstrates senior engineering judgment."
        ),
    },
]


class Command(BaseCommand):
    help = "Idempotently create the demo user account and 30 realistic sample bookmarks."

    def handle(self, *args, **options):
        with transaction.atomic():
            demo_user, user_created = User.objects.get_or_create(
                username=DEMO_USERNAME,
                defaults={
                    "email": DEMO_EMAIL,
                    "is_staff": False,
                    "is_superuser": False,
                    "is_active": True,
                },
            )
            changed_fields = []
            if demo_user.email != DEMO_EMAIL:
                demo_user.email = DEMO_EMAIL
                changed_fields.append("email")
            if demo_user.is_staff:
                demo_user.is_staff = False
                changed_fields.append("is_staff")
            if demo_user.is_superuser:
                demo_user.is_superuser = False
                changed_fields.append("is_superuser")
            if not demo_user.is_active:
                demo_user.is_active = True
                changed_fields.append("is_active")
            if not demo_user.check_password(DEMO_PASSWORD):
                demo_user.set_password(DEMO_PASSWORD)
                changed_fields.append("password")
            if changed_fields:
                demo_user.save(update_fields=changed_fields)

            Token.objects.get_or_create(user=demo_user)

            # Ensure all 8 categories exist with distinctive colors
            category_map = {}
            for cat_name, color in CATEGORY_COLORS.items():
                cat_obj = get_or_create_user_category(demo_user, cat_name)
                if cat_obj and cat_obj.color != color:
                    cat_obj.color = color
                    cat_obj.save(update_fields=["color"])
                category_map[cat_name] = cat_obj

            created_count = 0
            now = timezone.now()

            for item in DEMO_BOOKMARKS:
                existing = Bookmark.objects.filter(user=demo_user, url=item["url"]).first()
                if existing:
                    if existing.search_vector is None:
                        existing.refresh_search_vector()
                    continue

                bookmark = Bookmark.objects.create(
                    user=demo_user,
                    url=item["url"],
                    title=item["title"],
                    summary=item["summary"],
                    extracted_content=item["extracted_content"],
                    platform=item["platform"],
                    source=item["source"],
                    category=category_map[item["category"]],
                    is_favorite=item["is_favorite"],
                    ai_processed=True,
                    ai_error="",
                )
                sync_bookmark_tags(bookmark, item["tags"])

                target_created_at = now - timedelta(days=item["days_ago"])
                Bookmark.objects.filter(pk=bookmark.pk).update(created_at=target_created_at)
                bookmark.refresh_search_vector()
                created_count += 1

        total_demo = Bookmark.objects.filter(user=demo_user).count()
        total_cats = Category.objects.filter(user=demo_user).count()
        action_word = "Created" if user_created else "Verified"
        self.stdout.write(
            self.style.SUCCESS(
                f"[OK] {action_word} demo user '{DEMO_USERNAME}'. "
                f"Added {created_count} new bookmark(s) ({total_demo} total across {total_cats} categories)."
            )
        )
