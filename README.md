# SnapBook – AI-Powered Smart Bookmark Manager

**Live Demo:** https://snapbook-ai.onrender.com/ &nbsp;|&nbsp; **API Docs (Swagger):** https://snapbook-ai.onrender.com/api/docs/

SnapBook is a full-stack, multi-user smart bookmark manager built with **Python, Django, Django REST Framework, PostgreSQL, HTML5/CSS3/Bootstrap 5, Vanilla JavaScript, Google Gemini API (`google-genai`), and a Manifest V3 Chrome Extension**.

It captures website URLs and extracted webpage content, automatically generates clean titles, summaries, categories, and keyword tags with Gemini, supports both PostgreSQL Full-Text Search and AI-assisted natural-language search, and includes an AI chatbot grounded strictly on each user's saved bookmarks.

---

## Core Features

- **User Authentication & Strict Data Isolation**: Registration, login, and CSRF-protected `POST` logout via Django sessions for web users, plus DRF `TokenAuthentication` for the Chrome Extension and API clients. Every bookmark, category, tag, and chat turn is strictly scoped to `request.user`.
- **Smart URL & Webpage Content Extraction**:
  - **Web Dashboard**: Fetches public URLs server-side with `requests` + `BeautifulSoup`, stripping navigation/scripts and enforcing per-hop SSRF IP validation on redirects.
  - **Chrome Extension (Manifest V3)**: Extracts article text (`Readability.js`) and platform-specific metadata (YouTube, GitHub, Reddit, LinkedIn, X/Twitter, etc.) directly from active tabs or via right-click context menu.
- **Gemini AI Auto-Enrichment**: Uses the official `google-genai` SDK (`Interactions API` with Pydantic JSON schemas) to generate:
  - Clean Title (respecting user-entered titles when provided)
  - 2–4 Sentence Summary
  - Auto-assigned Category (reusing the user's existing categories when relevant)
  - Normalized lowercase Tags
  - Resilient primary (`gemini-3.5-flash-lite`) + distinct fallback (`gemini-3.1-flash-lite`) model configuration with bounded timeouts (`12s`).
- **Bookmark CRUD & Favorites**: Create, view full extracted content, edit, delete (native `<dialog>` confirmation), re-summarize with Gemini, and toggle favorites via AJAX or standard POST.
- **Hybrid Keyword & Natural-Language Search**:
  - **Keyword Search**: Weighted PostgreSQL Full-Text Search (`SearchVector` / `SearchQuery` / `SearchRank`) backed by a `GIN` index (`idx_bookmark_search_vector_gin`).
  - **Natural Language Search**: Gemini extracts a validated `SearchIntentSchema` (`keywords`, `category`, `tags`, `platform`, `favorites_only`) and maps it safely onto parameterized Django ORM filters—never executing raw LLM-generated SQL.
- **Grounded AI Chatbot (`Ask SnapBook AI`)**: Retrieves relevant saved bookmarks, feeds them inside prompt-injection-hardened context delimiters to Gemini, persists conversation history in PostgreSQL, and renders clickable bookmark citations.
- **Modern Responsive UI & Interactive API Docs**: Bootstrap 5.3 MVT templates with Dark/Light/System theme toggle (`color-scheme`), accessible `<search>` and `<dialog>` elements, plus Swagger UI (`/api/docs/`) and ReDoc (`/api/redoc/`) via `drf-spectacular`.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Clients
        Web["Web Browser<br/>(HTML5 / CSS3 / Bootstrap 5 / Vanilla JS)"]
        Ext["Chrome Extension (Manifest V3)<br/>(Popup + Service Worker + Extractors)"]
    end

    subgraph Django["Django 5.2 Application (MVT + DRF)"]
        MVT["MVT Views & Templates<br/>(accounts, bookmarks, ai_assistant)"]
        API["Django REST Framework API<br/>(TokenAuth + SessionAuth + drf-spectacular)"]
        Extractor["URL Content Extractor<br/>(requests + BeautifulSoup + Per-Hop SSRF Guard)"]
        Service["Bookmark Service Layer<br/>(create_bookmark_with_ai)"]
        Search["Hybrid Search Service<br/>(PostgreSQL FTS + Gemini Intent)"]
        Chatbot["Grounded AI Chatbot<br/>(Retrieval + Citations)"]
        Gemini["GeminiService<br/>(google-genai Interactions API + Fallback)"]
    end

    subgraph Data["Database & External AI"]
        PG[("PostgreSQL 18<br/>(tsvector + GIN Index)")]
        GAPI["Google Gemini API<br/>(Primary: gemini-3.5-flash-lite<br/>Fallback: gemini-3.1-flash-lite)"]
    end

    Web -->|"Session + CSRF"| MVT
    Web -->|"AJAX + CSRF"| API
    Ext -->|"Authorization: Token"| API

    MVT --> Service
    MVT --> Search
    MVT --> Chatbot
    API --> Service
    API --> Search
    API --> Chatbot

    Service --> Extractor
    Service --> Gemini
    Search --> Gemini
    Chatbot --> Search
    Chatbot --> Gemini

    Service --> PG
    Search --> PG
    Chatbot --> PG
    Gemini -->|"HTTPS / JSON Schema"| GAPI
```

---

## Database Schema (ER Diagram)

```mermaid
erDiagram
    AUTH_USER ||--o| AUTHTOKEN_TOKEN : "owns API token"
    AUTH_USER ||--o{ BOOKMARKS_CATEGORY : "creates"
    AUTH_USER ||--o{ BOOKMARKS_TAG : "creates"
    AUTH_USER ||--o{ BOOKMARKS_BOOKMARK : "owns"
    AUTH_USER ||--o{ AI_ASSISTANT_CHATMESSAGE : "owns"

    BOOKMARKS_CATEGORY ||--o{ BOOKMARKS_BOOKMARK : "categorizes"
    BOOKMARKS_BOOKMARK }o--o{ BOOKMARKS_TAG : "tagged via M2M"
    AI_ASSISTANT_CHATMESSAGE }o--o{ BOOKMARKS_BOOKMARK : "cites via M2M"

    AUTH_USER {
        bigint id PK
        varchar username UK
        varchar email
        varchar password
        timestamptz date_joined
    }

    AUTHTOKEN_TOKEN {
        varchar key PK
        bigint user_id FK
        timestamptz created
    }

    BOOKMARKS_CATEGORY {
        bigint id PK
        bigint user_id FK
        varchar name
        varchar slug
        varchar color
        timestamptz created_at
    }

    BOOKMARKS_TAG {
        bigint id PK
        bigint user_id FK
        varchar name
        varchar slug
    }

    BOOKMARKS_BOOKMARK {
        bigint id PK
        bigint user_id FK
        bigint category_id FK "nullable"
        varchar url
        varchar title
        text summary
        text extracted_content
        varchar platform
        varchar source "web | extension"
        boolean is_favorite
        boolean ai_processed
        varchar ai_error
        tsvector search_vector "GIN indexed"
        timestamptz created_at
        timestamptz updated_at
    }

    AI_ASSISTANT_CHATMESSAGE {
        bigint id PK
        bigint user_id FK
        varchar role "user | assistant"
        text content
        timestamptz created_at
    }
```

> Full sequence diagrams and architecture notes are available in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Tech Stack

- **Backend**: Python 3.13, Django 5.2, Django REST Framework 3.18
- **Database**: PostgreSQL 18 (with `tsvector` + GIN Full-Text Search)
- **AI Integration**: Google Gemini API (`google-genai` SDK, `gemini-3.5-flash-lite` primary + `gemini-3.1-flash-lite` fallback)
- **Frontend**: Django MVT Templates, HTML5, CSS3, Bootstrap 5.3, Vanilla JavaScript
- **Browser Extension**: Chrome Manifest V3 (`popup`, `service_worker`, `scripting`, `contextMenus`, `storage`, `alarms`)
- **API Docs**: OpenAPI 3.0 via `drf-spectacular` (Swagger UI & ReDoc)

---

## Folder Structure

```text
SnapBook/
├── manage.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── docs/
│   ├── ARCHITECTURE.md           # System, sequence, and ER diagrams
│   └── INTERVIEW_QA.md           # 30 project-based technical interview Q&As
├── snapbook/                     # Project settings & root URL routing
├── accounts/                     # Auth MVT views, DRF token endpoints, user profile
├── bookmarks/                    # Bookmark, Category, Tag models, CRUD, FTS search
│   ├── management/commands/
│   │   └── verify_setup.py       # DB, migration & Gemini model verification command
│   ├── migrations/
│   │   ├── 0001_initial.py
│   │   └── 0002_postgres_gin_index.py
│   └── services/
│       ├── extractor.py          # Per-hop SSRF-guarded fetcher & BeautifulSoup parser
│       ├── bookmark_service.py   # Shared creation + Gemini enrichment pipeline
│       └── search.py             # PostgreSQL FTS + Gemini natural-language search
├── ai_assistant/                 # ChatMessage model & grounded Q&A chatbot
│   └── services/
│       ├── gemini_service.py     # google-genai Interactions API wrapper & fallback
│       └── chatbot.py            # Retrieval + Gemini grounded response persistence
├── templates/                    # Bootstrap 5 MVT templates (base, accounts, bookmarks, chat)
├── static/                       # CSS3 styles & modular client JavaScript
└── extension/                    # Manifest V3 Chrome extension
```

---

## Setup & Installation

### 1. Prerequisites
- Python 3.11+ (tested on Python 3.13)
- PostgreSQL 14+ (tested on PostgreSQL 18)
- Google Gemini API Key ([Google AI Studio](https://aistudio.google.com/))

### 2. Create Virtual Environment & Install Dependencies
```bash
cd SnapBook
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure PostgreSQL & Environment Variables
Create a PostgreSQL database (without modifying existing databases):
```sql
CREATE DATABASE snapbook_db;
```

Copy `.env.example` to `.env` and fill in your `DJANGO_SECRET_KEY`, `DB_PASSWORD`, and `GEMINI_API_KEY` (never commit `.env`):
```bash
cp .env.example .env
```

### 4. Run Migrations, Seed Demo Data, Verify Setup & Start the Server
```bash
python manage.py migrate
python manage.py seed_demo         # Creates normal 'demo' user + 30 bookmarks across 8 categories (idempotent, 0 AI calls)
python manage.py verify_setup      # Verifies PostgreSQL, migrations, primary & fallback Gemini models
python manage.py createsuperuser   # Optional, for /admin/
python manage.py runserver 127.0.0.1:8010
```

Visit `http://127.0.0.1:8010/` in your browser (or check `GET http://127.0.0.1:8010/api/health/`).

#### Demo Account (Recruiter Quick Preview)
Click the **"Try Demo"** button on the login page (`/accounts/login/`) or sign in with:
- **Username**: `demo`
- **Email**: `demo@example.com`
- **Password**: `SnapBookDemo@2026`

The shared demo account is preloaded with **30 bookmarks across 8 categories** (`Python Programming`, `Django Development`, `Artificial Intelligence`, `Web Development`, `Database and SQL`, `Interview Preparation`, `Productivity`, `Career Development`) and is protected against destructive edits, account/token changes, and excessive AI requests while leaving normal registered users unaffected.

### 5. Load the Chrome Extension (Manifest V3)
1. Open `chrome://extensions/` in Google Chrome.
2. Enable **Developer mode**.
3. Click **Load unpacked** and select `SnapBook/extension/`.
4. Click the SnapBook extension icon, register/sign in with your account (defaults to **`https://snapbook-ai.onrender.com`**; click **"Switch to localhost (127.0.0.1:8010)"** for local development), and click **Save Page & Summarize** (or right-click any page and select **Save page to SnapBook**).

---

## Cloud Deployment (Render + Neon)

SnapBook includes a Render Blueprint (`render.yaml`) configured for free-tier hosting with Gunicorn, WhiteNoise, and Neon PostgreSQL (`DATABASE_URL`):
1. Provision a PostgreSQL database on [Neon](https://neon.tech/) and copy the SSL `DATABASE_URL`.
2. Connect this GitHub repository on [Render](https://render.com/) using `render.yaml` (`plan: free`, `healthCheckPath: /api/health/`).
3. Set `DATABASE_URL` and `GEMINI_API_KEY` in Render environment variables (`DJANGO_SECRET_KEY` is auto-generated; `DJANGO_DEBUG=False` and HTTPS/secure cookies are enabled automatically).

---

## REST API Overview

Interactive documentation when the server is running:
- **Swagger UI**: `http://127.0.0.1:8010/api/docs/`
- **ReDoc**: `http://127.0.0.1:8010/api/redoc/`
- **OpenAPI Schema**: `http://127.0.0.1:8010/api/schema/`

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/health/` | Public | Database & Gemini configuration health check |
| `POST` | `/api/auth/register/` | Public | Register account & issue DRF token |
| `POST` | `/api/auth/login/` | Public | Login via username/email & return token |
| `POST` | `/api/auth/logout/` | Token/Session | Revoke API token & end session |
| `GET` | `/api/auth/me/` | Token/Session | Authenticated user profile & bookmark stats |
| `GET/POST` | `/api/bookmarks/` | Token/Session | List/filter or create bookmark (with extraction + AI) |
| `GET/PATCH/DELETE` | `/api/bookmarks/{id}/` | Token/Session | Retrieve, update, or delete owned bookmark |
| `POST` | `/api/bookmarks/{id}/toggle-favorite/` | Token/Session | Toggle favorite status |
| `POST` | `/api/bookmarks/{id}/summarize/` | Token/Session | Re-run Gemini summary, category & tags |
| `POST` | `/api/bookmarks/capture/` | Token/Session | Save webpage content from Chrome Extension |
| `GET` | `/api/bookmarks/search/?q=...&mode=auto` | Token/Session | Keyword FTS or Gemini NLP search |
| `GET/POST` | `/api/categories/` | Token/Session | List or create user categories |
| `GET` | `/api/chat/history/` | Token/Session | Retrieve persistent chat messages & citations |
| `POST` | `/api/chat/ask/` | Token/Session | Ask Gemini grounded on saved bookmarks |
| `DELETE` | `/api/chat/clear/` | Token/Session | Clear user's chat history |

---

## Running Tests

Run the full Django test suite against PostgreSQL (uses a temporary `test_snapbook_db`, leaving `snapbook_db` untouched):
```bash
python manage.py test accounts bookmarks ai_assistant -v 2
```

Or run in isolated in-memory SQLite mode (e.g., CI without a PostgreSQL server):
```powershell
$env:DB_ENGINE="sqlite"
python manage.py test accounts bookmarks ai_assistant -v 2
```

---

## Security Highlights

- **Per-User Ownership**: Every query filters by `user=request.user`; cross-user `Category` FK assignment in `PATCH /api/bookmarks/{id}/` is blocked in `BookmarkSerializer.validate_category()`.
- **SSRF Protection**: `bookmarks/services/extractor.py` disables implicit redirects (`allow_redirects=False`) and validates every hop against private, loopback, link-local, and reserved IP ranges before fetching.
- **Safe NLP Search**: Natural-language search maps Gemini JSON intent onto parameterized Django ORM queries rather than dynamic SQL.
- **Prompt Injection Defense**: Untrusted webpage text and chat queries are isolated inside escaped XML-like boundary tags (`<untrusted_webpage_data>`, `<saved_bookmarks_context>`, `<user_question>`).
- **Open Redirect Prevention**: `next` redirects validate hosts via `url_has_allowed_host_and_scheme()`.

---

## Known Limitations & Future Improvements

- **Synchronous AI Latency on Save**: Creating a bookmark runs extraction and Gemini enrichment synchronously within the HTTP request (bounded by a `12s` primary timeout + `12s` fallback timeout). Moving enrichment to a background worker (e.g., Celery + Redis) would improve perceived save speed under load.
- **Client-Rendered SPAs on Server-Side Fetch**: Server-side `requests` + `BeautifulSoup` cannot execute JavaScript on heavily client-rendered SPAs; saving such pages via the Chrome Extension captures the live rendered DOM cleanly.
- **Keyword/FTS Retrieval vs Vector Embeddings**: The chatbot and search rely on PostgreSQL Full-Text Search (`tsvector`) + Gemini intent parsing rather than `pgvector` semantic embeddings. Adding `pgvector` embeddings would improve conceptual recall when wording differs completely.
- **Browser & Extension Runtime Testing**: Live HTTP API, PostgreSQL migrations/GIN index, MVT page rendering, and real Gemini calls were verified end-to-end, while interactive Chrome DevTools visual clicks and unpacked extension loading in Chrome remain unverified automatically because Chrome remote debugging was unavailable in the test environment (screenshots can be captured manually once running locally).
- **Gemini Model Availability**: Some newer preview models (e.g., `gemini-4-hydrogen`, `gemini-3.8-flash`) intermittently return `503 UNAVAILABLE` during high demand, which is why SnapBook defaults to `gemini-3.5-flash-lite` with `gemini-3.1-flash-lite` as a distinct fallback.

---

## Interview Preparation
See [docs/INTERVIEW_QA.md](docs/INTERVIEW_QA.md) for **30 project-based technical interview questions and answers** covering Django MVT/DRF, PostgreSQL FTS, Gemini AI integration, security hardening, and Chrome Extension MV3 design.
