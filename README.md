<div align="center">

# AURELOT

**A sealed-bid auction marketplace where every offer stays secret until closing and every result can be checked, with AI assistance for the people who run it.**

[![Next.js](https://img.shields.io/badge/Next.js-16.4.6-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-19.3.0-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165.0-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Supabase](https://img.shields.io/badge/Supabase-Auth%20%C2%B7%20DB%20%C2%B7%20Storage-3FCF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![Gemini](https://img.shields.io/badge/Google%20Gemini-primary%20AI-8E75B2?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Groq](https://img.shields.io/badge/GroqCloud-secondary%20AI-F55036)](https://console.groq.com/)
[![Vercel](https://img.shields.io/badge/Vercel-frontend-000000?logo=vercel&logoColor=white)](https://vercel.com/)
[![Render](https://img.shields.io/badge/Render-backend-46E3B7?logo=render&logoColor=black)](https://render.com/)

**[Live site](https://aurelot.vercel.app)** · **[API health check](https://aurelot-api.onrender.com/api/v1/health)** · **[Source](https://github.com/Pratik-Pattewar1/aurelot)**

</div>

AURELOT lets admins list items for auction and lets bidders place **sealed bids**. Each bid is committed with SHA-256 in the browser and stored AES-256-GCM-encrypted on the server, and no one can see it before the auction closes. At closing the backend opens every bid, checks it against its commitment, picks the winner by a fixed published rule and publishes results that anyone can verify.

## Contents

1. [Overview](#-overview)
2. [Features](#-features)
3. [System Architecture](#-system-architecture)
4. [Backend & AI Pipelines](#-backend--ai-pipelines)
5. [Database](#-database)
6. [Technology Stack](#-technology-stack)
7. [Folder Structure](#-folder-structure)
8. [Installation & Setup](#-installation--setup)
9. [API Reference](#-api-reference)
10. [Running Tests](#-running-tests)
11. [Deployment](#-deployment)
12. [Roadmap](#-roadmap)

---

## 📖 Overview

AURELOT is a full-stack **silent (sealed-bid) auction marketplace**. Admins publish listings with photos, a starting price, an optional reserve and a fixed time window. Each bidder submits one private offer per auction, which they can revise or withdraw while it is live. Nobody else can see it: not other bidders, admins or the platform owner. Prices are in Indian rupees (stored as paise).

**Why sealed bidding?** Open auctions invite last-second sniping and bidding wars; sealed bidding asks each bidder only what the item is worth to them. The catch is trust: bidders must believe the operator never peeked at bids or picked the winner arbitrarily. AURELOT is designed to reduce that trust:

- **Committed before hidden.** The browser computes `SHA-256("sbn-bid-v1|auction|bidder|amount|nonce")` with a fresh 256-bit random nonce, and the bidder keeps a receipt (also downloadable as a PDF).
- **Encrypted at rest.** The server encrypts the amount and nonce with AES-256-GCM. Associated data binds the ciphertext to its auction, bidder, revision and key version, so a copied ciphertext fails to decrypt.
- **Opened once, by one piece of code.** Only the reveal engine may decrypt bids (enforced by a test), and only at closing. Every opened bid is re-checked against its commitment.
- **Verifiable results.** Public results list each revealed amount, nonce and commitment without bidder identities, so any bidder can recompute their own commitment in the browser.
- **Tamper-evident history.** Important actions go into an append-only, SHA-256 hash-chained audit log that admins and the owner can verify.

**How it works**

1. An **admin** creates a draft listing, optionally drafted from a photo by **AI Listing Studio**, and publishes it on a schedule.
2. A **scheduler** opens the auction at its start time and stops bidding at its end time.
3. **Bidders** browse, use **Smart Search** in plain language, and submit or revise sealed bids.
4. At closing, the **reveal engine** settles the auction deterministically: highest amount wins; ties go to the earliest final revision, then the lowest bid id. If the reserve is not met, there is no winner.
5. Participants receive in-app notifications. Admins review **analytics** and the **Bid Integrity Monitor**, and the single **owner** oversees accounts, traffic, AI usage, the audit log and email delivery.

AI never sees sealed bids and never takes part in choosing a winner.

---

## ✨ Features

### Core capabilities

- **Confidential sealed bidding.** Submit, revise (up to 50 revisions) and withdraw while live. Amounts are never logged, audited, returned by the API or sent to AI before closing. The keyring is versioned, and a `commitments_root` hash over all final commitments is fixed before any bid is decrypted.
- **Database-level protection.** Row Level Security on every table. Triggers enforce valid status transitions, lock prices and times once live, let only active bidders bid, forbid deleting bids, allow reveal data only during closing, and make audit, bid-event and result rows append-only. These rules hold even if application code is wrong.
- **Role separation.** Bidders (called "Users" in the interface), Admins and a single Owner each get their own pages. Roles change only server-side, and suspension takes effect on the next API request.
- **Lifecycle automation.** Draft → scheduled → live → closing → closed, with publish, unpublish, cancel (with a reason) and close-now actions, plus optimistic locking on edits.
- **Notifications and email.** In-app notifications refreshed live over Supabase Realtime, plus an email outbox with preferences, one-click unsubscribe and retries (log-only until a sending domain is approved).

### By role

| Role | What they can do |
|---|---|
| **Public visitors** | Landing page; marketplace with status and category filters (16 per page); Smart Search; auction details with gallery and countdown; sign up as a User or Admin, sign in with email or Google, reset password |
| **Users (bidders)** | Place, revise and withdraw sealed bids; download receipts; My Bids with bid history; verify their own commitment after closing; notifications; email preferences; delete their account |
| **Admins** | Create and manage auctions and photos (JPEG/PNG/WebP up to 5 MB, re-encoded to WebP without metadata); results with bidder identities after closing; audit-chain check; analytics; Listing Studio; Integrity Monitor |
| **Owner** | Everything an admin can do, plus the Owner Dashboard: traffic, accounts (sign-up IP and approximate location), suspension, admin activity, audit log, AI quotas and usage, email delivery |

### AI and machine-learning features

| Feature | What it does | Runs on |
|---|---|---|
| **AI Listing Studio** | Turns a product photo into an editable draft: title, description, category, condition and attributes. Never saved or published automatically | Gemini → GroqCloud → local template |
| **AI Analytics Report** | Writes a headline, highlights, concerns and recommendations from aggregate platform metrics only | Gemini → GroqCloud → deterministic template |
| **Smart Search** | Parses plain-language queries such as *"vintage cameras under 10000 ending this week"* into filters and matches the rest by meaning | **Local**: fastembed + pgvector, with full-text fallback |
| **Bid Integrity Monitor** | Flags unusual bidding patterns for human review using activity metadata only, never amounts | **Local**: scikit-learn IsolationForest, rules, NetworkX |

Only the two generative features call external APIs, and they share one routing layer:

1. **Cache.** A validated answer is reused for 7 days (`ai_cache`, keyed by a SHA-256 hash of task, schema, prompt and image).
2. **Gemini (primary).** A model chain: `GEMINI_MODEL` (default `gemini-3.8-flash`), then `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite`, with a circuit breaker per model.
3. **GroqCloud (secondary).** One attempt with strict JSON-schema output: `qwen/qwen3.8-27b` for images, `openai/gpt-oss-20b` for text.
4. **Template.** If no provider is configured, available or within its daily limit, the feature returns a deterministic result and says why.

---

## 🧭 System Architecture

AURELOT uses a strict three-tier architecture. The browser talks to Supabase only for sign-in and Realtime signals. **All business data goes through FastAPI**, the only component holding the database credentials, the Storage secret key and the bid encryption keys.

```mermaid
flowchart TB
    subgraph T1["Tier 1: Presentation (Next.js 16 · React 19 · TypeScript · Tailwind on Vercel)"]
        direction LR
        UI_PUBLIC["Public pages<br/>Marketplace · Search · Details"]
        UI_USER["Bidder pages<br/>Bid panel · My Bids · Account"]
        UI_ADMIN["Admin pages<br/>Editor · Listing Studio · Integrity"]
        UI_OWNER["Owner Dashboard<br/>Accounts · AI quotas · Audit"]
        UI_AUTH["Auth UI<br/>Email · Google"]
        CRYPTO["Browser crypto<br/>SHA-256 commitment<br/>+ random nonce"]
        RQ["TanStack Query API clients<br/>Bearer access token"]
        PROXY["Next.js proxy<br/>+ auth route handlers"]
    end

    subgraph T2["Tier 2: Application (FastAPI on Render)"]
        direction TB
        MW["Middleware<br/>RequestGuard · CORS · logging"]
        AUTHZ["JWT verification<br/>roles · suspension check"]
        ROUTERS["11 API routers under /api/v1"]
        subgraph SERVICES["Domain services"]
            direction LR
            SVC_AUCTION["Auction services<br/>admin CRUD · images<br/>lifecycle rules"]
            SVC_BID["Sealed-bid engine<br/>bid · withdraw<br/>reveal · results"]
            SVC_AI["AI orchestration<br/>AIRouter · cache<br/>breakers · quotas"]
            SVC_SEARCH["Smart Search<br/>query parser<br/>fastembed"]
            SVC_INT["Integrity monitor<br/>IsolationForest<br/>rules · NetworkX"]
            SVC_OPS["Analytics · Owner<br/>audit log · notifications"]
        end
        JOBS["APScheduler jobs<br/>lifecycle every 10 s · email worker every 15 s"]
        MW --> AUTHZ --> ROUTERS --> SERVICES
    end

    subgraph T3["Tier 3: Data & external services"]
        direction LR
        PG[("Supabase PostgreSQL<br/>25 tables · RLS · triggers<br/>pgvector HNSW")]
        SAUTH["Supabase Auth<br/>JWT issuer · JWKS<br/>Google provider"]
        STORE["Supabase Storage<br/>auction-images bucket"]
        RT["Supabase Realtime<br/>notifications<br/>auction_events"]
        GEM["Google Gemini API<br/>(primary)"]
        GROQ["GroqCloud API<br/>(secondary)"]
        MAIL["Resend email API<br/>(log mode by default)"]
    end

    UI_PUBLIC & UI_ADMIN & UI_OWNER --> RQ
    UI_USER --> CRYPTO --> RQ
    RQ -->|"HTTPS JSON + Bearer JWT"| MW
    PROXY -->|"server-side API calls"| MW
    UI_AUTH -->|"sign-in / sign-up"| SAUTH
    PROXY -.->|"verify session"| SAUTH
    AUTHZ -.->|"JWKS public keys"| SAUTH
    SERVICES -->|"SQLAlchemy async / asyncpg"| PG
    SVC_AUCTION -->|"secret key uploads"| STORE
    SVC_AI -->|"1st"| GEM
    SVC_AI -->|"2nd"| GROQ
    JOBS -->|"open · close · reveal · embeddings"| PG
    JOBS -->|"email outbox"| MAIL
    PG -->|"row changes"| RT
    RT -.->|"refresh signals"| RQ
    STORE -.->|"public photos via next/image"| UI_PUBLIC
```

- **Requests.** Signed-in calls carry the Supabase access token as a `Bearer` header; FastAPI verifies it locally (JWKS or legacy HS256), rejects suspended accounts and checks roles. Public pages call the API without a token and get public fields only. The Next.js proxy's redirects are a convenience; authorization always happens in FastAPI and the database.
- **Realtime** sends row changes on `notifications` and `auction_events` as signals only; the frontend re-fetches through FastAPI. `bids` and `bid_events` are never published.

---

## 🧠 Backend & AI Pipelines

### Key modules

| Module | Responsibility |
|---|---|
| `app/main.py` | App factory: database engine, token verifier, bid cipher, AI router, rate limiters, embedder, scheduler jobs, 11 routers under `/api/v1` |
| `app/core/` | JWT verification with a fixed algorithm allow-list (`security.py`), commitments and AES-256-GCM `BidCipher` (`bid_crypto.py`), body caps and pre-upload token checks (`request_guard.py`) |
| `app/api/deps.py` | Current user (suspended accounts rejected), `require_admin` (admin or owner), `require_owner` |
| `app/services/bidding.py` | Sealed-bid submit, revise, withdraw and re-submit, one locked transaction each |
| `app/services/bid_reveal.py` | **The only code allowed to decrypt bids**: verify, choose the winner, write results atomically |
| `app/services/lifecycle.py` | Idempotent scheduler steps, closing reminders, search-embedding refresh |
| `app/ai/` | Provider routing and fallback (`router.py`, `gemini.py`, `groq.py`), Listing Studio, search parser and embedder, integrity model, usage records |
| `app/services/` (other) | Analytics, search, integrity runs, AI quotas, image sanitising, Owner accounts, notifications |
| `app/mail/` | Email modes (`log` / `sandbox` / `live`, fail-closed), Resend provider, templates, outbox worker |

### Sealed bid: submission and reveal

```mermaid
sequenceDiagram
    autonumber
    actor B as Bidder (browser)
    participant API as FastAPI
    participant DB as PostgreSQL
    participant REV as Reveal engine

    B->>B: nonce = 32 random bytes · C = SHA-256(domain|auction|bidder|amount|nonce)
    B->>API: POST /auctions/{id}/bid {amount, nonce, commitment}
    API->>DB: lock auction, check live and deadline (database clock)
    API->>API: recompute C · AES-256-GCM encrypt {amount, nonce} with row-bound AAD
    API->>DB: store ciphertext + commitment, append bid_events, audit entry
    API-->>B: receipt (commitment, revision, time), never the amount
    Note over DB,REV: at end_time the scheduler moves the auction to closing
    REV->>DB: lock bids, compute commitments_root before decrypting
    REV->>REV: decrypt each bid and re-verify its commitment (failures excluded and recorded)
    REV->>DB: winner = highest amount → earliest final revision → lowest id, then reserve check
    REV->>DB: write-once auction_results, status closed, notifications, audit
```

If anything fails during settlement, the transaction rolls back and the auction stays in `closing` to be retried on the next scheduler tick.

### AI Listing Studio

```mermaid
sequenceDiagram
    autonumber
    actor A as Admin
    participant API as FastAPI
    participant R as AIRouter
    participant G as Gemini
    participant Q as GroqCloud

    A->>API: POST /admin/ai/listing-suggestions (photo)
    API->>API: verify token before body · admin role · 12 requests/min
    API->>API: sanitise image (real format, EXIF removed, WebP) + local image facts
    API->>R: generate_json(listing schema, prompt, image)
    R->>R: cache lookup and daily-limit check
    R->>G: structured request (model chain)
    alt Gemini fails, times out or returns invalid JSON
        R->>Q: one attempt with strict JSON schema
    end
    alt neither provider succeeds
        R-->>API: AIUnavailable(reason) → template suggestion
    end
    API-->>A: editable suggestion (AI draft or template + reason)
    A->>API: reviews, edits and saves it as a draft auction
```

### Other pipelines

- **AI Analytics Report.** All figures are computed in SQL and Python. Money comes only from closed-auction results and public starting prices, and nothing is decrypted. Only these aggregates reach the model, under a prompt that forbids inventing numbers; an invalid answer falls back to a template report.
- **Smart Search.** Rules extract price ("under ₹10k", "over 2 lakh"), ending window ("today", "this week"), status and category. The remaining words are embedded on the server with `all-MiniLM-L6-v2` (fastembed, 384 dimensions) and matched by cosine similarity in pgvector (HNSW). Postgres full-text search is the fallback. Embeddings refresh when a listing's public text changes.
- **Bid Integrity Monitor.** Each (bidder, auction) pair is described by `bid_events` metadata: timing, revisions, account age and keyed device/network fingerprints. An `IsolationForest` (200 trees) gives an anomaly percentile, named rules (`shared_device`, `shared_network`, `revision_burst`, `late_activity`, `new_account`, `frequent_copartner`) explain it, and a NetworkX graph shows the links. Admins record a review decision; nothing is automatic.

**Generative AI safeguards:** Pydantic-validated responses, a circuit breaker per Gemini model (3 failures, 120 s cooldown), per-call usage logging in `ai_usage`, and daily request limits (Owner, environment or GroqCloud-reported) that skip a provider once reached. Rate limits: AI 12/min per admin, search 40/min and telemetry 120/min per IP.

---

## 💾 Database

The schema comes from **22 SQL migrations** in [`database/migrations`](database/migrations), which create **25 tables** in the `public` schema, all with Row Level Security enabled, plus the pgvector extension. In the diagrams below, `auth_users` stands for Supabase's `auth.users` table.

### Accounts, auctions and sealed bids

```mermaid
erDiagram
    auth_users ||--|| profiles : "id"
    profiles ||--o{ auctions : "created_by"
    auctions ||--o{ auction_images : "auction_id"
    auctions ||--o| auction_embeddings : "auction_id"
    auctions ||--o{ auction_events : "auction_id"
    auctions ||--o{ bids : "auction_id"
    profiles ||--o{ bids : "bidder_id"
    bids ||--o{ bid_events : "bid_id"
    auctions ||--o| auction_results : "auction_id"
    bids |o--o| auction_results : "winner_bid_id"

    profiles {
        uuid id PK
        app_role role
    }
    auctions {
        uuid id PK
        uuid created_by FK
        auction_status status
    }
    auction_images {
        uuid id PK
        uuid auction_id FK
    }
    auction_embeddings {
        uuid auction_id PK
        vector384 embedding
    }
    auction_events {
        bigint id PK
        uuid auction_id FK
    }
    bids {
        uuid id PK
        uuid auction_id FK
        uuid bidder_id FK
        bytea ciphertext
        char64 commitment
    }
    bid_events {
        bigint id PK
        uuid bid_id FK
    }
    auction_results {
        uuid auction_id PK
        uuid winner_bid_id FK
        char64 commitments_root
    }
```

### Notifications, email and accounts

```mermaid
erDiagram
    profiles ||--o{ notifications : "user_id"
    notifications ||--o| email_outbox : "notification_id"
    email_templates_map ||--o{ email_outbox : "template"
    profiles ||--o| email_preferences : "user_id"
    profiles ||--o{ account_status_events : "user_id"
    profiles ||--o| registration_context : "user_id"
    profiles ||--o| oauth_role_confirmations : "user_id"

    notifications {
        uuid id PK
        uuid user_id FK
    }
    email_outbox {
        uuid id PK
        uuid notification_id FK
        text template FK
    }
    email_suppressions {
        char64 email_sha256 PK
    }
    oauth_intent_uses {
        text nonce PK
    }
```

### Audit, AI and monitoring

```mermaid
erDiagram
    integrity_runs ||--o{ integrity_flags : "run_id"
    auctions |o--o{ integrity_flags : "auction_id"
    profiles |o--o{ integrity_flags : "bidder_id"

    audit_logs {
        bigint chain_seq UK
        char64 prev_hash
        char64 hash
    }
    ai_cache {
        char64 key PK
    }
    ai_usage {
        bigint id PK
    }
    ai_quota_settings {
        text provider PK
    }
    ai_quota_alerts {
        text provider PK
    }
    page_views {
        bigint id PK
    }
```

### Table summary

| Table | Key columns and relationships | Purpose |
|---|---|---|
| `profiles` | PK `id` → `auth.users` (cascade); `role`, `is_suspended`, `deleted_at`; at most one owner | Application identity and role |
| `account_status_events` | `user_id` → `profiles`; `action`, `reason`, `actor_id` | Suspension and reactivation history |
| `registration_context` | PK `user_id` → `profiles`; `ip_address`, city/region/country, `geo_status` | Owner-only sign-up IP and approximate location |
| `oauth_intent_uses` | PK `nonce` | Makes each Google sign-in intent single-use |
| `oauth_role_confirmations` | PK `user_id` → `profiles`; `account_type` | Records a settled Google account type |
| `auctions` | `created_by` → `profiles`; prices, `start_time` < `end_time`, `status`, `version` | Listings and their lifecycle state |
| `auction_images` | `auction_id` → `auctions`; unique `storage_path`; one primary per auction | Photos in Supabase Storage |
| `auction_embeddings` | PK `auction_id` → `auctions`; `vector(384)` with HNSW index | Smart Search vectors from public text |
| `auction_events` | `auction_id` → `auctions`; `status`, `title` | Public status changes for Realtime |
| `bids` | `auction_id`, `bidder_id` (unique pair); ciphertext, IV, key version, commitment, revision; reveal columns null until closing | One sealed bid per bidder per auction; no client access |
| `bid_events` | `bid_id`, `auction_id`, `bidder_id`; event, commitment, HMAC `ip_hash`/`ua_hash` | Append-only bid activity; Integrity Monitor input |
| `auction_results` | PK `auction_id`; `winner_bid_id`, `winner_id` (nullable); `outcome`, `clearing_price`, `commitments_root` | Write-once settlement record |
| `notifications` | `user_id` → `profiles`; `type`, `payload`, `read_at`, unique `dedupe_key` per user | In-app notifications (Realtime) |
| `email_templates_map` | PK `template`; category, allowed `param_keys` | Which notifications become emails (no confidential keys allowed) |
| `email_preferences` | PK `user_id` → `profiles`; four category switches | Optional email categories |
| `email_suppressions` | PK `email_sha256`; `reason` | Hashed addresses never to email |
| `email_outbox` | Unique `notification_id`; `user_id`, `template` FK; status, attempts | Email queue and delivery log; never stores an address |
| `audit_logs` | Unique `chain_seq`; `prev_hash`, `hash`; `actor_id` deliberately not a foreign key | Append-only, hash-chained audit trail |
| `integrity_runs` | `samples`, `flagged`, `metrics`, `graph` | One Integrity Monitor run |
| `integrity_flags` | `run_id` → `integrity_runs`; nullable `auction_id`, `bidder_id`; score, risk, review status | Flags awaiting human review |
| `ai_cache` | PK SHA-256 `key`; `response`, `expires_at` | Validated AI answers reused across providers |
| `ai_usage` | provider, model, task, status, tokens, latency, rate-limit headers | Per-call AI telemetry |
| `ai_quota_settings` | PK `provider`; `daily_request_limit` | Owner-configured daily ceilings |
| `ai_quota_alerts` | PK (`provider`, `day`, `threshold`) | Each quota alert fires once per day |
| `page_views` | `route`, anonymous `visitor_id`, `signed_in` | Anonymous traffic statistics |

**Security in the database.** Clients can read only their own profile, notifications and email preferences, plus published auctions, images and events. `bids`, `bid_events`, `audit_logs` and all other tables have no client grants. Key triggers: `guard_auction_update` and `guard_bid_write` (status transitions, deadlines on the database clock, reveal rules), `prevent_mutation` (append-only audit, bid events and results), `audit_chain_link` and `audit_chain_verify()` (SHA-256 hash chain), `guard_profile_update` (protects the single owner) and `notifications_enqueue_email` (respects preferences and suppressions). Photos live in a public `auction-images` bucket (5 MB, WebP/JPEG/PNG) that only the backend writes to.

---

## 🧱 Technology Stack

Versions come from `frontend/package.json`, `backend/requirements*.txt` and `backend/pyproject.toml`.

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 16.4.6, React 19.3.0, TypeScript 5, Tailwind CSS 4.3.3, shadcn on Base UI, TanStack Query 5, `@supabase/ssr` 0.12 and `supabase-js` 2, jsPDF (receipts) |
| **Backend** | Python ≥ 3.12, FastAPI 0.165.0, Uvicorn 0.55.0, Pydantic 2.14, SQLAlchemy 2.1 (async) with asyncpg 0.32, APScheduler 3.11, PyJWT 2.15, httpx, Jinja2, Pillow 13 |
| **Database & storage** | Supabase PostgreSQL with RLS, triggers and pgvector; Supabase Auth, Storage and Realtime (versions managed by Supabase) |
| **AI & ML** | google-genai 3.6.1 (Gemini), GroqCloud over httpx, fastembed 0.9.1 (`all-MiniLM-L6-v2`), scikit-learn 1.9.1, NetworkX 3.7 |
| **Security** | SHA-256 commitments (Web Crypto), AES-256-GCM (`cryptography`), HMAC-SHA-256 fingerprints and tokens, JWKS/HS256 JWT verification |
| **Testing** | pytest 9.2 with pytest-asyncio, Vitest 5, ESLint 9, the TypeScript compiler |
| **Deployment** | Vercel (frontend), Render Blueprint `render.yaml` (backend), Supabase; Resend adapter for email |

---

## 📁 Folder Structure

```text
aurelot/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI factory, middleware, scheduler, routers
│   │   ├── api/routers/     # health, auth, me, auctions, bids, admin, ai, search, owner, telemetry, email
│   │   ├── ai/              # AI router, Gemini, GroqCloud, listing, search, integrity, usage
│   │   ├── core/            # config, JWT security, bid cryptography, request guard
│   │   ├── services/        # bidding, reveal, lifecycle, analytics, accounts, ...
│   │   ├── repositories/    # SQL access
│   │   ├── schemas/         # Pydantic models
│   │   └── mail/            # email modes, templates, worker
│   ├── scripts/             # migrate, seed, promote roles, key generators, e2e checks
│   ├── tests/               # unit tests; integration/ for live-database tests
│   └── requirements.txt     # (+ requirements-dev.txt, pyproject.toml)
├── database/
│   ├── migrations/          # 001_core_schema.sql … 022_email_outbox.sql
│   └── seed.sql
├── frontend/
│   └── src/
│       ├── app/             # landing, (app)/ marketplace · auctions · my-bids · admin · owner, (auth)/, auth/ route handlers
│       ├── features/        # admin, auctions, auth, bidding, email, landing, notifications, owner, realtime
│       ├── components/      # layout, image carousel, pagination, ui/
│       ├── lib/             # API and Supabase clients, env, route access
│       └── proxy.ts         # session refresh and route redirects
├── render.yaml              # Render Blueprint for the backend
└── README.md
```

---

## 🔧 Installation & Setup

### Prerequisites

- **Python 3.12+** and **Node.js 22.x** with npm.
- A **Supabase project** (the free tier works).
- Optional: a Gemini and/or GroqCloud API key, and a Google OAuth client for Google sign-in.

In Supabase, set the Site URL to `http://localhost:3000` and add the redirect URLs `/auth/callback` and `/auth/confirm` on that host. You will need the project URL, publishable key, secret key and **Session pooler** connection string.

### Backend (Windows PowerShell)

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Create backend\.env with the variables listed below (templates are not committed).
New-Item -ItemType File .env

python scripts/check_auth_config.py     # shows whether your project signs JWTs with JWKS or HS256
python scripts/migrate.py               # applies database/migrations/*.sql in order
python scripts/generate_bid_key.py      # writes BID_ENCRYPTION_KEYS to backend\.env (never printed)
python scripts/generate_oauth_secret.py # optional: OAUTH_INTENT_SECRET for Google sign-in

uvicorn app.main:create_app --factory --reload --port 8000
```

After registering in the app, promote accounts and optionally add sample data:

```powershell
python scripts/promote_admin.py you@example.com   # admin role (audited)
python scripts/promote_owner.py you@example.com   # optional: the single Owner
python scripts/migrate.py --seed                  # small sample data set
python scripts/seed_catalog.py                    # demo catalogue (idempotent; --dry-run to preview)
```

> ⚠️ **Back up the bid key.** Sealed bids can only be opened with the key that encrypted them. To rotate, add a new key version and change `BID_ACTIVE_KEY_VERSION`; never remove old versions.

### Frontend

```powershell
cd frontend
npm install
New-Item -ItemType File .env.local   # add the three NEXT_PUBLIC_* variables below
npm run dev
```

### Environment variables

Never commit real values. Anything prefixed `NEXT_PUBLIC_` is visible in the browser.

| Variable | Required? | Purpose |
|---|---|---|
| `DATABASE_URL`, `SUPABASE_URL` | **Required** | Supabase Postgres URI (Session pooler) and project URL |
| `BID_ENCRYPTION_KEYS` | For bidding | AES keyring `1:<base64 32 bytes>[,2:…]`; without it bidding and reveal are off |
| `SUPABASE_SECRET_KEY` | For photo uploads | Storage writes; backend only |
| `BID_ACTIVE_KEY_VERSION`, `SUPABASE_JWT_SECRET` | Optional | Key version for new bids; legacy HS256 secret |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Optional | Enable Gemini and the GroqCloud fallback |
| `GEMINI_MODEL`, `GROQ_TEXT_MODEL`, `GROQ_VISION_MODEL` | Optional | Override the default models |
| `GEMINI_DAILY_REQUEST_LIMIT`, `GROQ_DAILY_REQUEST_LIMIT` | Optional | Free-usage ceilings |
| `OAUTH_INTENT_SECRET` | Optional | Enables Google sign-in |
| `CORS_ORIGINS`, `APP_ENV`, `LOG_LEVEL` | Optional | Allowed origins (default `http://localhost:3000`); `production` hides `/docs` |
| `EMAIL_MODE` | Optional (default `log`) | `log` sends nothing; `sandbox` only to an allowlist; `live` only in production after safety checks |
| `EMAIL_FROM`, `RESEND_API_KEY`, `EMAIL_TOKEN_SECRET`, `EMAIL_SANDBOX_ALLOWLIST`, `APP_PUBLIC_URL`, `API_PUBLIC_URL` | Optional | Sender, provider key, unsubscribe signing key, sandbox recipients, links in emails |
| `LIFECYCLE_ENABLED`, `EMAIL_WORKER_ENABLED`, `EMBEDDINGS_ENABLED`, `GEOIP_ENABLED` | Optional (on) | Scheduler, email worker, local search model, sign-up location |
| `TRUSTED_PROXY_HOPS`, `TRUSTED_CLIENT_IP_HEADER` | Optional | Client IP behind a proxy (Render: `CF-Connecting-IP`) |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_API_URL` | **Required (frontend)** | Supabase URL and publishable key; API base URL including `/api/v1` |

Other tuning settings (AI timeouts, cache lifetime, breakers, intervals, pool size) have defaults in `backend/app/core/config.py`. Smart Search and the Integrity Monitor need no API key.

### Running the application

Run the backend and frontend in two terminals (activate the virtual environment first in the backend terminal):

```powershell
cd backend; uvicorn app.main:create_app --factory --reload --port 8000   # terminal 1
cd frontend; npm run dev                                                 # terminal 2
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API | http://127.0.0.1:8000/api/v1 (health: `/health`, database: `/health/ready`) |
| Interactive API docs | http://127.0.0.1:8000/docs (development only) |

Set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1` rather than `localhost`: Node may resolve `localhost` to IPv6 while Uvicorn listens on IPv4.

---

## 🔌 API Reference

All routes are under `/api/v1`. The backend registers **62 operations across 11 routers**; the complete OpenAPI schema is available at `/docs` when running locally. Errors always use `{"error": {"code": "...", "message": "..."}}`. "Admin" routes accept the admin and owner roles.

| Router | Key endpoints | Access |
|---|---|---|
| `health` | `GET /health`, `GET /health/ready` | Public |
| `auctions` | `GET /auctions` (`status`, `category`, `limit`, `offset`), `GET /auctions/categories`, `GET /auctions/{id}` | Public |
| `search` | `GET /search?q=` | Public (40/min per IP) |
| `bids` | `POST /auctions/{id}/bid`, `POST /auctions/{id}/bid/withdraw` | Bidder |
| `bids` | `GET /auctions/{id}/my-bid`, `GET /auctions/{id}/results`, `GET /me/bids`, `GET /me/bids/{id}/events` | Signed in |
| `bids` | `GET /me/notifications`, `GET /me/notifications/page`, `POST /me/notifications/{id}/read`, `POST /me/notifications/read-all` | Signed in |
| `me` | `GET /me`, `GET /me/home`, `POST /me/registration-context`, `GET /me/deletion-preview`, `DELETE /me` | Signed in |
| `auth` | `POST /auth/oauth/intent`, `POST /auth/oauth/complete` | Google sign-in flow |
| `admin` | `GET`/`POST /admin/auctions`; `GET`/`PATCH`/`DELETE /admin/auctions/{id}`; `POST …/publish`, `…/unpublish`, `…/cancel`, `…/close`; photo upload, update and delete | Admin |
| `admin` | `GET /admin/auctions/{id}/results`, `GET /admin/audit/verify`, `GET /admin/analytics`, `POST /admin/analytics/report` | Admin |
| `ai` | `GET /admin/ai/status`, `POST /admin/ai/listing-suggestions`, `POST /admin/ai/integrity/runs`, `GET /admin/ai/integrity/latest`, `PATCH /admin/ai/integrity/flags/{id}` | Admin |
| `owner` | overview, registrations, accounts (list, detail, suspend, activate), admin activity, audit log, AI quotas, email delivery and retry, client-IP diagnostics | Owner |
| `email` | `GET`/`PATCH /me/email-preferences`, `GET`/`POST /email/unsubscribe` | Signed in / signed link |
| `telemetry` | `POST /telemetry/pageview` | Public (120/min per IP) |

**Example: submit a sealed bid**

```jsonc
// POST /api/v1/auctions/{auction_id}/bid   (Authorization: Bearer <access token>)
{ "amount": 1250000, "nonce": "<64 hex chars>", "commitment": "<64 hex chars>" }
// 200 OK: a receipt with no amount
{ "auction_id": "…", "bid_id": "…", "revision": 1, "commitment": "…",
  "submitted_at": "…", "first_submitted_at": "…", "duplicate": false, "withdrawn": false }
```

---

## 🧪 Running Tests

```powershell
# Backend (from backend\, virtual environment active)
python -m pytest                                    # unit tests; no network or database needed
python -m pytest tests/test_ai_router.py tests/test_ai_fallback_chain.py tests/test_ai_service.py   # AI fallback
python scripts/run_db_tests.py tests/integration    # live-database tests (opt-in)

# Frontend (from frontend\)
npm test            # Vitest
npx tsc --noEmit    # type check
npm run lint        # ESLint
npm run build       # production build
```

Unit tests cover cryptography, auction rules, bidding, JWT security, image handling, search parsing, the integrity model and AI fallback. Integration tests (RLS, audit chain, bid and lifecycle guards, email outbox) are skipped unless `RUN_DB_TESTS` is set; they write test data, so run them **only against a dedicated test Supabase project**, never production.

---

## 🌐 Deployment

| Part | Platform | Configuration |
|---|---|---|
| Frontend | **Vercel**: [aurelot.vercel.app](https://aurelot.vercel.app) | Root `frontend`, Next.js preset, Node 22.x; the three `NEXT_PUBLIC_*` variables (inlined at build time) |
| Backend | **Render**: [aurelot-api.onrender.com](https://aurelot-api.onrender.com/api/v1/health) | `render.yaml`: Python 3.12.6, one Uvicorn worker, health check `/api/v1/health`, Singapore, free plan |
| Database, auth, storage | **Supabase** | Migrations above, email and Google sign-in, Realtime for `notifications` and `auction_events`, public `auction-images` bucket |

To deploy:
1. Back up the database, then run `python scripts/migrate.py` against it.
2. Deploy the backend from `render.yaml`. Secrets are declared `sync: false` and entered only in the Render dashboard. `autoDeploy: false`, so backend deploys are manual. `EMAIL_MODE` stays `log`.
3. Deploy the frontend with `NEXT_PUBLIC_API_URL` set to the Render URL.
4. Set Render's `CORS_ORIGINS` and `APP_PUBLIC_URL` to the Vercel domain, and add its `/auth/callback` and `/auth/confirm` URLs to Supabase Auth.

The free Render instance sleeps when idle, pausing the in-process scheduler until the next request wakes it (30–60 seconds). Vercel's auto-deploy setting is not stored in this repository.

---

## 📌 Roadmap

**Implemented**

- [x] Three-tier architecture with RLS, grants and database triggers
- [x] Email/password and Google sign-in with User / Admin account types and a single Owner
- [x] Auction management, scheduling and automatic lifecycle
- [x] Sealed bidding with commitments, AES-256-GCM, revisions, withdrawal and re-submission
- [x] Deterministic reveal, verifiable results and downloadable receipts
- [x] Hash-chained, append-only audit log with verification
- [x] AI Listing Studio and AI Analytics Report with Gemini → GroqCloud → template fallback
- [x] Smart Search with local embeddings, pgvector and full-text fallback
- [x] Bid Integrity Monitor with human review
- [x] Realtime notifications, Owner Dashboard, self-service account deletion
- [x] Email pipeline (outbox, preferences, unsubscribe, retries) running in log mode
- [x] Production deployment on Vercel, Render and Supabase

**Planned**

- [ ] Real email delivery: verify a sending domain (SPF, DKIM, DMARC), test in sandbox, then switch to `live`
- [ ] Custom SMTP for Supabase Auth emails (the built-in sender is rate-limited)
- [ ] Remove the remaining operator trust in sealed bids. Someone holding both the bid key and database access could decrypt early; threshold or time-lock encryption is future work
- [ ] An always-on backend instance so scheduled jobs never pause
