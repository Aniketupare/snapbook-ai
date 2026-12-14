# SnapBook System Architecture & Database Design

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Clients
        Web["Web Browser<br/>(HTML5 / CSS3 / Bootstrap 5 / Vanilla JS)"]
        Ext["Chrome Extension (Manifest V3)<br/>(Popup + Service Worker + Readability/Platform Extractors)"]
    end

    subgraph Django["Django 5.2 Application (MVT + DRF)"]
        MVT["MVT Views & Templates<br/>(accounts, bookmarks, ai_assistant)"]
        API["Django REST Framework API<br/>(TokenAuth + SessionAuth + drf-spectacular)"]
        Extractor["URL Content Extractor<br/>(requests + BeautifulSoup + Per-Hop SSRF Guard)"]
        Service["Bookmark Service Layer<br/>(create_bookmark_with_ai, tag/category sync)"]
        Search["Hybrid Search Service<br/>(PostgreSQL FTS + Gemini Intent Extraction)"]
        Chatbot["Grounded AI Chatbot<br/>(Bookmark Retrieval + History + Citations)"]
        Gemini["GeminiService<br/>(google-genai Interactions API + Fallback)"]
    end

    subgraph Data["Persistence & External AI"]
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

## 2. Bookmark Capture & AI Enrichment Sequence

```mermaid
sequenceDiagram
    actor User
    participant Client as Web Dashboard / Chrome Extension
    participant Django as Django View / DRF Endpoint
    participant Ext as URL Extractor (SSRF Guard)
    participant AI as GeminiService (Primary + Fallback)
    participant DB as PostgreSQL (snapbook_db)

    User->>Client: Save URL or Webpage Content
    Client->>Django: POST /bookmarks/add/ or /api/bookmarks/capture/
    alt URL without pre-extracted content
        Django->>Ext: extract_webpage_content(url)
        Ext->>Ext: Validate public IP per redirect hop (max 5)
        Ext-->>Django: ExtractedPage(title, content, platform)
    end
    Django->>AI: analyze_bookmark(url, title, content, user_categories)
    AI->>AI: Wrap untrusted content in XML boundary tags
    alt Primary model succeeds
        AI-->>Django: BookmarkAnalysisResult(title, summary, category, tags)
    else Transient 429/503/Timeout
        AI->>AI: Retry with GEMINI_FALLBACK_MODEL
        AI-->>Django: BookmarkAnalysisResult or deterministic fallback
    end
    Django->>DB: Atomic insert Bookmark, Category, Tags + refresh tsvector
    DB-->>Client: 201 Created / Redirect with saved Bookmark
```

---

## 3. Database Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    AUTH_USER ||--o| AUTHTOKEN_TOKEN : "owns API token"
    AUTH_USER ||--o{ BOOKMARKS_CATEGORY : "creates"
    AUTH_USER ||--o{ BOOKMARKS_TAG : "creates"
    AUTH_USER ||--o{ BOOKMARKS_BOOKMARK : "owns"
    AUTH_USER ||--o{ AI_ASSISTANT_CHATMESSAGE : "sends/receives"

    BOOKMARKS_CATEGORY ||--o{ BOOKMARKS_BOOKMARK : "categorizes (SET_NULL)"
    BOOKMARKS_BOOKMARK }o--o{ BOOKMARKS_TAG : "tagged via bookmarks_bookmark_tags"
    AI_ASSISTANT_CHATMESSAGE }o--o{ BOOKMARKS_BOOKMARK : "cites via cited_bookmarks"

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
