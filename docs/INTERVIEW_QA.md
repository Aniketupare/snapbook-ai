# SnapBook – 30 Project-Based Technical Interview Questions & Answers

This guide covers architecture, Django/DRF design, PostgreSQL search, security hardening, Google Gemini integration, and Chrome Extension Manifest V3 decisions implemented in **SnapBook**.

---

## Architecture & Django MVT / DRF

### 1. Why did you rebuild SnapBook with Django MVT + DRF instead of keeping separate React/FastAPI/Supabase services?
**Answer:** Consolidating onto Django MVT + DRF eliminates separate frontend/backend build toolchains while keeping a clean REST API for the Chrome Extension and interactive client features. Django provides battle-tested session authentication, CSRF protection, ORM migrations, and admin tooling out of the box, while DRF exposes token-authenticated JSON endpoints documented automatically with OpenAPI 3.0 (`drf-spectacular`).

### 2. How do you avoid duplicating bookmark-creation logic between Django MVT forms, the DRF API, and the Chrome Extension endpoint?
**Answer:** All three entry points (`add_bookmark_view`, `BookmarkCreateSerializer`, and `ExtensionCaptureSerializer`) delegate to a single shared service function: `create_bookmark_with_ai()` in `bookmarks/services/bookmark_service.py`. It orchestrates server-side extraction (when needed), Gemini AI analysis, atomic category/tag persistence, and PostgreSQL `tsvector` updates in one place.

### 3. Why use both `SessionAuthentication` and `TokenAuthentication` in DRF?
**Answer:** Logged-in web users interact with AJAX endpoints (such as toggling favorites on the dashboard) using their existing Django session cookie plus CSRF token (`X-CSRFToken`), whereas the Chrome Extension runs in a separate browser extension origin and authenticates statelessly via `Authorization: Token <key>` obtained from `/api/auth/login/`.

### 4. How is user-specific data isolation enforced across the entire application?
**Answer:** Every domain model (`Bookmark`, `Category`, `Tag`, `ChatMessage`) has a `ForeignKey` to `User`. All MVT views use `@login_required` and filter via `get_object_or_404(..., user=request.user)`, and DRF ViewSets override `get_queryset()` to scope queries to `self.request.user`. Additionally, `BookmarkSerializer.validate_category()` explicitly checks `value.user_id == request.user.id` so a user cannot attach another user's category ID in a `PATCH` payload.

### 5. Why is `logout_view` restricted to `@require_http_methods(["POST"])`?
**Answer:** Allowing logout via `GET` makes users vulnerable to Cross-Site Request Forgery (a malicious `<img src="https://app/accounts/logout/">` tag could log users out). Restricting logout to `POST` with Django's `{% csrf_token %}` prevents unintended session termination.

### 6. How did you prevent Open Redirect vulnerabilities during login and favorite toggling?
**Answer:** Both `accounts/views.py` (`login_view`) and `bookmarks/views.py` (`toggle_favorite_view`) validate any `next` URL with `django.utils.http.url_has_allowed_host_and_scheme(raw_next, allowed_hosts={request.get_host()}, require_https=request.is_secure())` before redirecting, falling back to `bookmarks:dashboard` if untrusted.

### 7. Why are `Category` and `Tag` uniqueness constraints scoped per user (`UniqueConstraint(fields=["user", "slug"])`) instead of globally unique?
**Answer:** In a multi-user bookmark manager, User A having a `"Python"` category or `"django"` tag must not collide with User B creating `"Python"` or `"django"`. Scoping uniqueness on `(user, slug)` guarantees isolation while preventing duplicate slugs for the same user.

### 8. How does `get_or_create_user_category()` handle formatting variations like `"AI & ML"` vs `"AI / ML"`?
**Answer:** It normalizes the name into a slug (`slugify(cleaned)[:90]`) and performs `Category.objects.get_or_create(user=user, slug=slug, defaults={"name": cleaned})`. Because lookup is keyed by `(user, slug)`, visually similar names that share a slug cleanly reuse the same category without violating the unique constraint.

### 9. Why do you wrap bookmark creation and tag/category updates in `transaction.atomic()`?
**Answer:** Saving a bookmark touches multiple tables (`bookmarks_category`, `bookmarks_bookmark`, `bookmarks_tag`, and `bookmarks_bookmark_tags`). Wrapping those writes in `transaction.atomic()` ensures partial failures roll back cleanly instead of leaving orphaned categories or half-tagged bookmarks.

### 10. How did you implement API documentation without manually maintaining YAML/JSON files?
**Answer:** SnapBook uses `drf-spectacular` (`AutoSchema`), which inspects DRF serializers, ViewSets, and `@extend_schema` decorators to generate an OpenAPI 3.0 schema at `/api/schema/`, Swagger UI at `/api/docs/`, and ReDoc at `/api/redoc/`.

---

## PostgreSQL & Search Engineering

### 11. How does SnapBook's PostgreSQL Full-Text Search work?
**Answer:** `Bookmark` defines a `SearchVectorField` (`search_vector`). Whenever a bookmark is created, edited, or re-summarized, `refresh_search_vector()` updates `search_vector` with weighted English stemming (`title` weight `A`, `summary` weight `B`, `extracted_content` weight `C`). Search queries use `SearchQuery(..., search_type="websearch", config="english")` and rank results with `SearchRank`.

### 12. Why did you write a custom `RunPython` migration (`0002_postgres_gin_index.py`) for the GIN index?
**Answer:** Django's `GinIndex` in `Meta.indexes` is PostgreSQL-specific and causes SQLite migrations to fail if someone runs tests or local dev with `DB_ENGINE=sqlite`. Checking `if schema_editor.connection.vendor == "postgresql"` inside `RunPython` creates a real `GIN` index (`idx_bookmark_search_vector_gin`) on PostgreSQL while remaining portable across SQLite test runs.

### 13. Why did you use `Exists(Tag.objects.filter(bookmarks=OuterRef("pk"), ...))` instead of `Q(tags__name__icontains=...)` in `search.py`?
**Answer:** Joining an M2M table (`tags`) alongside `SearchRank` annotations in PostgreSQL can produce duplicate rows or `DISTINCT` / `ORDER BY` errors during pagination (`Paginator` count vs slice mismatch). Using an `Exists` subquery checks tag membership without multiplying rows, so `.order_by("-rank", "-created_at")` works cleanly without `.distinct()`.

### 14. Why did you replace the reference project's `execute_sql()` natural language search with `SearchIntentSchema`?
**Answer:** Executing raw LLM-generated SQL via a `SECURITY DEFINER` database function creates a severe SQL injection and cross-tenant data-leak vector. Instead, SnapBook prompts Gemini to return a strict JSON `SearchIntentSchema` (`keywords`, `category`, `tags`, `favorites_only`, `platform`), and then translates those validated fields into parameterized Django ORM queries already scoped to `user=request.user`.

### 15. How does `search_bookmarks()` decide when to invoke Gemini vs keyword search?
**Answer:** In `mode="auto"`, short 1–2 word queries execute directly against PostgreSQL Full-Text Search / ORM filters with zero AI latency. Longer queries (3+ words) or explicit `mode="nlp"` invoke `GeminiService.parse_search_intent()`, and if Gemini is unavailable or returns no intent, the function seamlessly falls back to keyword FTS.

---

## Google Gemini AI Integration & Security

### 16. Why did you use the `google-genai` SDK (`Interactions API`) instead of `google-generativeai`?
**Answer:** `google-generativeai` is deprecated. The official `google-genai` SDK (`>=3.5.0`) supports the current Gemini models and the unified `client.interactions.create()` API with `response_format` JSON schema enforcement directly from Pydantic models (`BookmarkAnalysisSchema.model_json_schema()`).

### 17. How do you guarantee Gemini returns parseable JSON for auto-titling, summarization, categorization, and tagging?
**Answer:** Instead of parsing Markdown code fences from free-text responses, `GeminiService` passes `response_format={"type": "text", "mime_type": "application/json", "schema": BookmarkAnalysisSchema.model_json_schema()}` and validates the response with `BookmarkAnalysisSchema.model_validate_json(interaction.output_text)`.

### 18. Why is `store=False` passed to `client.interactions.create()`?
**Answer:** Bookmark summarization, search-intent parsing, and single-turn Q&A with database-backed `ChatMessage` history do not rely on server-side `previous_interaction_id` chaining. Setting `store=False` avoids unnecessary server-side interaction retention of user bookmark content.

### 19. How does SnapBook defend against prompt injection from malicious webpages or chat inputs?
**Answer:** Untrusted inputs (`url`, `title`, webpage `content`, `question`, and `saved_bookmarks_context`) are wrapped inside explicit XML-style boundary tags (`<untrusted_webpage_data>`, `<saved_bookmarks_context>`, `<user_question>`) after escaping any closing boundary tags (`_escape_delimiters()`). The `system_instruction` explicitly instructs the model to treat everything inside those tags strictly as untrusted data and ignore embedded directives.

### 20. How did you design Gemini model configurability, availability checks, and fallback resilience?
**Answer:** Both `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) and `GEMINI_FALLBACK_MODEL` (default `gemini-3.1-flash-lite`) are configured via `.env`. `verify_setup` calls `client.models.get(model=...)` to check availability before serving traffic. During runtime, `GeminiService` enforces a `12.0s` timeout (`attempts=1`) and automatically retries once on `GEMINI_FALLBACK_MODEL` when encountering transient `429`, `503`, `504`, or timeout errors—and degrades deterministically (marking `ai_processed=False` and saving `ai_error`) if both fail so bookmark saving never crashes.

### 21. How does the AI Chatbot stay grounded on the user's saved bookmarks instead of hallucinating?
**Answer:** `ask_user_bookmarks()` retrieves up to 6 matching bookmarks via `search_bookmarks()` (falling back to the user's 8 most recent bookmarks for broad questions like `"Summarize what I saved"`), injects their title, URL, category, tags, summary, and excerpt into `<saved_bookmarks_context>`, instructs Gemini to answer *only* from that context with citations, and persists `cited_bookmarks` on the `ChatMessage` model.

---

## URL Extraction & Web Security

### 22. What SSRF risks exist when a bookmark manager fetches user-submitted URLs, and how did you mitigate them?
**Answer:** A user could submit `http://127.0.0.1:8010/admin/` or cloud metadata `http://169.254.169.254/latest/meta-data/` to probe internal services. `extractor.py` validates that the scheme is `http`/`https`, checks IP literals and DNS resolutions (`socket.getaddrinfo`) via `ipaddress` to reject private, loopback, link-local, multicast, reserved, and unspecified IPs, caps response reads at `1.5 MB`, and enforces a `10s` timeout.

### 23. Why is `allow_redirects=False` critical in `extract_webpage_content()`?
**Answer:** Using `requests.get(..., allow_redirects=True)` and checking `response.url` afterward is vulnerable to SSRF because `requests` already executes the internal GET request before returning. Setting `allow_redirects=False` and manually stepping through redirects (`MAX_REDIRECTS = 5`) lets SnapBook validate every `Location` target *before* sending each hop.

### 24. How does `extractor.py` handle non-HTML files, timeouts, or sites that block scrapers?
**Answer:** It checks `Content-Type` (allowing only `text/html`, `application/xhtml+xml`, or `text/plain`), catches `requests.Timeout` and `requests.RequestException`, and returns an `ExtractedPage(success=False, error=...)` dataclass so bookmark creation still succeeds gracefully using the URL/title.

### 25. Why did you keep HTML/CSS/JS clean of inline event handlers and inline scripts?
**Answer:** Avoiding `onclick="..."` and moving behaviors (`themeToggleBtn`, `copyTokenBtn`, `detailDeleteDialog`, favorite toggles) into external static modules (`app.js`, `dashboard.js`, `chat.js`) keeps markup compatible with strict Content Security Policies (CSP) and separates structure from behavior. Only a minimal FOUC-prevention script runs in `<head>` to apply the stored `color-scheme` before first paint.

---

## Chrome Extension (Manifest V3) & Frontend

### 26. Why does the Chrome Extension send `POST /api/bookmarks/capture/` from `popup.js` / `background.js` instead of from `content.js`?
**Answer:** Content scripts run inside the target webpage's origin. Calling `http://127.0.0.1:8010` from an `https://` page triggers Mixed Content / Private Network Access / CORS blocks and would expose the user's DRF `authToken` to the webpage's JavaScript context. Running `content.js` purely for DOM extraction and sending the payload from the extension origin (`popup.js` / `background.js`) using `host_permissions` avoids both issues.

### 27. Why did you use `chrome.alarms` instead of `setTimeout` in `extension/background.js`?
**Answer:** Manifest V3 service workers are ephemeral and Chrome can terminate them after ~30 seconds of inactivity, cancelling pending `setTimeout` callbacks. Using `chrome.alarms.create()` with `chrome.alarms.onAlarm` ensures badge reset events survive service worker suspension, and persistent state (`authToken`, `username`, `serverUrl`) lives in `chrome.storage.local` rather than global variables.

### 28. Why does the extension combine `Readability.js` with platform-specific extractors?
**Answer:** General article blogs parse cleanly with Mozilla `Readability.js`, whereas SPAs like YouTube, Reddit, X/Twitter, and LinkedIn structure metadata inside platform-specific DOM selectors. `platformDetector.js` routes known hosts to their tailored extractor and falls back to `ArticleExtractor` if a selector changes.

### 29. How does SnapBook implement Dark Mode without a Flash of Unstyled Content (FOUC)?
**Answer:** `templates/base.html` declares `<meta name="color-scheme" content="light dark">` and runs a tiny synchronous `<head>` script reading `localStorage.getItem("snapbook-color-scheme")` to set `data-bs-theme` before paint. `app.js` synchronizes theme toggling with OS preferences (`prefers-color-scheme`) and removes the stored override if the user toggles back to the system default.

### 30. Why did you use native `<dialog>` for delete confirmations and `popover="manual"` for toast notifications?
**Answer:** Native `<dialog>.showModal()` provides top-layer rendering, `::backdrop`, `Esc` dismissal, inert background handling, and automatic focus restoration without manual focus-trap JavaScript, while `popover="manual"` keeps status toasts in the top layer without light-dismissing when users click elsewhere on the page.
