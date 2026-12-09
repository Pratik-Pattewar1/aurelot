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

---

## 📑 Table of Contents

1. [Technology Overview](#-technology-overview)
2. [Project Overview](#-project-overview)
3. [Key Impacts & Capabilities](#-key-impacts--capabilities)
4. [Interactive Features](#-interactive-features)
5. [System Architecture](#%EF%B8%8F-system-architecture)
6. [Backend Architecture & AI Pipeline](#-backend-architecture--ai-pipeline)
7. [Database Schema](#%EF%B8%8F-database-schema)
8. [Table-by-Table Schema Summary](#-table-by-table-schema-summary)
9. [Technology Stack](#-technology-stack)
10. [Folder Structure](#-folder-structure)
11. [Installation & Setup](#%EF%B8%8F-installation--setup)
12. [Key API Endpoints](#-key-api-endpoints)
13. [Running Tests](#-running-tests)
14. [Deployment](#-deployment)
15. [Roadmap](#%EF%B8%8F-roadmap)

---

## 🧰 Technology Overview

| Area | Technologies |
|---|---|
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4, shadcn/ui on Base UI, TanStack Query, Supabase JS client, jsPDF (bid receipts) |
| **Backend** | FastAPI, Pydantic v2, SQLAlchemy 2 (async) with asyncpg, APScheduler, PyJWT, httpx, Jinja2 (email templates), Pillow |
| **Database & storage** | Supabase PostgreSQL with Row Level Security, the `pgvector` extension, Supabase Auth, Supabase Storage (`auction-images` bucket), Supabase Realtime |
| **AI & machine learning** | Google Gemini (`google-genai`), GroqCloud (OpenAI-compatible API), local sentence embeddings with fastembed (`all-MiniLM-L6-v2`, ONNX Runtime), scikit-learn `IsolationForest`, NetworkX |
| **Security & cryptography** | SHA-256 bid commitments with a 256-bit random nonce, AES-256-GCM with a versioned keyring, an HMAC-keyed IP/user-agent fingerprint, a SHA-256 hash-chained append-only audit log, JWKS/HS256 JWT verification |
| **Deployment & infrastructure** | Vercel (frontend), Render Blueprint (backend, `render.yaml`), Supabase (database, auth, storage), Resend adapter for transactional email (log mode by default) |

---

## 📖 Project Overview

### What AURELOT is

AURELOT is a full-stack **silent (sealed-bid) auction marketplace**. Admins publish listings with photos, a starting price, an optional reserve price and a fixed time window. Bidders submit one private offer per auction. They may revise or withdraw it while the auction is live, but nobody else can see it: not other bidders, not admins, and not the platform owner. When the time window ends, the backend opens all bids at once and settles the auction. Prices are stored in Indian rupees, as paise.

### The problem it solves

In an open (English) auction everyone sees the current price. That invites last-second sniping and bidding wars driven by other people's offers rather than by what the item is worth to you. Sealed bidding removes that dynamic: each bidder simply states what the item is worth to them.

The catch is **trust**. In a conventional online sealed-bid system, bidders have to believe the operator did not peek at bids, change them or pick the winner arbitrarily. AURELOT is built to reduce that trust:

- **Bids are committed before they are hidden.** The browser computes `SHA-256("sbn-bid-v1|auction|bidder|amount|nonce")` with a fresh 256-bit random nonce. The bidder keeps a receipt with the commitment, and can download it as a PDF.
- **Bids are encrypted at rest.** The server encrypts the amount and nonce with AES-256-GCM. The ciphertext is bound to its row, so copying it to another bid makes decryption fail.
- **Bids are opened only at closing, by one piece of code.** A test enforces that only the reveal engine may decrypt. Every opened bid is re-checked against its commitment.
- **Results are verifiable.** Public results list each revealed amount, nonce and commitment (without bidder identities), so any bidder can recompute their own commitment and confirm it was counted honestly.
- **Administrative actions are tamper-evident.** Every important action goes into an append-only, SHA-256 hash-chained audit log that an admin or the owner can verify at any time.

### How it works at a high level

1. An **admin** creates a draft listing, optionally with **AI Listing Studio** drafting it from a photo, then publishes it on a schedule.
2. The **lifecycle scheduler** opens the auction at its start time and closes bidding at its end time.
3. **Bidders** browse the marketplace, use **Smart Search** in plain language, and submit or revise sealed bids.
4. At closing, the **reveal engine** decrypts, verifies and settles the auction **deterministically**: highest amount wins; ties go to the earliest final revision, then to the lowest bid id. If the reserve is not met, there is no winner.
5. Everyone involved receives in-app notifications, delivered as live signals over Supabase Realtime, and the closing writes the results.
6. Admins review **analytics** (with an optional AI narrative) and the **Bid Integrity Monitor**. The single **owner** oversees accounts, traffic, AI quota usage, the audit log and email delivery.

### How it differs from a conventional auction marketplace

| Conventional online auction | AURELOT |
|---|---|
| Current highest bid is public | Every bid is sealed until closing |
| The operator can read bids at any time | Bids are encrypted and only the reveal engine decrypts, at closing |
| Winner is whatever the server says | Winner follows a fixed rule; commitments let bidders verify their own bids |
| Logs can be edited silently | The audit log is append-only and hash-chained; edits break the chain |
| AI, if any, may rank or pick | AI never sees sealed bids and never selects winners |

---

## 🚀 Key Impacts & Capabilities

- **Confidential sealed bidding.** Bids can be submitted, revised (up to 50 revisions) and withdrawn while an auction is live. Amounts are never logged, audited, returned by the API or sent to an AI provider before closing.
- **Cryptographic bid verification.** Browser-side SHA-256 commitments with a 256-bit nonce, AES-256-GCM encryption with associated data bound to the row, a `commitments_root` hash computed over all final commitments before decryption, and downloadable receipts.
- **Tamper-evident audit history.** Database triggers make `audit_logs`, `bid_events` and `auction_results` append-only. Each audit row's SHA-256 hash links to the previous one, and `audit_chain_verify()` reports the first broken link, if there is one.
- **Database-level rule enforcement.** Triggers enforce valid status transitions, lock prices and times once an auction is live, allow only active bidders to bid, prevent bids from being deleted, and allow reveal data to be written only during closing. These rules hold even if application code is wrong.
- **Three role-specific experiences.** Bidders (called "Users" in the interface), Admins and a single Owner each get their own navigation and pages. Roles can only be changed server-side, and suspension takes effect on the next API request.
- **Auction creation and lifecycle management.** Draft, publish, unpublish, cancel (with a reason), close now, photo management, optimistic locking on edits, and automatic scheduling from draft through to closed.
- **AI-assisted listing generation.** A photo becomes an editable title, description, category, condition and attributes. It is never saved or published automatically.
- **AI analytics narrative.** Platform metrics computed in SQL and Python, plus an optional AI-written summary that may only describe those aggregate numbers.
- **Semantic marketplace search.** Plain-language queries such as *"vintage cameras under 10000 ending this week"* are parsed into filters and matched by meaning, using an embedding model that runs on the server. No external AI provider is involved.
- **Suspicious bidding activity detection.** Unsupervised anomaly detection plus transparent rules over activity metadata only (never amounts). Results go to a human review queue; nothing is acted on automatically.
- **Live notifications and transactional email.** In-app notifications with duplicate protection, Realtime refresh signals, and an email outbox with per-category preferences, one-click unsubscribe and retries. Delivery stays in log-only mode until a sending domain is approved.

---

## 🧭 Interactive Features

### Platform features

| Feature | Description | Available To |
|---|---|---|
| Landing page | Hero search, a "Closing soon & upcoming" strip whose cards expand on hover, how-it-works and FAQ sections | Public visitors |
| Marketplace | 16 auctions per page with pagination, status filters (Live / Upcoming / Closed) and 17 category filters | Public visitors |
| Smart Search | Plain-language search with parsed filters (price, ending time, status, category) shown as chips | Public visitors |
| Auction details | Photo gallery with thumbnails, countdown, description, starting price and status | Public visitors |
| Registration & sign-in | Email and password sign-up as a User or Admin, email confirmation, password reset, and Google sign-in with a signed account-type intent | Public visitors |
| Sealed bidding | Submit, revise or withdraw a sealed bid; get a receipt with the commitment; download it as a PDF | Users (bidders) |
| My Bids | Every auction you bid on, with your bid history (commitments and times only) | Users (bidders) |
| Results & self-verification | After closing: anonymised revealed results, and an in-browser recomputation of your own commitment | Signed-in users |
| Notifications | Bell with unread count, a paged notifications page, mark one or all as read; refreshed live over Realtime | Signed-in users |
| Account | Profile, email preferences (optional categories on or off) and self-service account deletion with a preview of what would be removed | Users and Admins |
| Email unsubscribe | One-click unsubscribe page for optional email categories | Email recipients |
| Auction management | Create drafts, edit (optimistic locking), publish, unpublish, cancel with a reason, close now, delete drafts | Admins and Owner |
| Photo management | Upload JPEG, PNG or WebP (max 5 MB; re-encoded to WebP with metadata stripped), set the primary photo, edit alt text, remove | Admins and Owner |
| Closed-auction results | Revealed results with bidder identities, available only after closing | Admins and Owner |
| Audit verification | Verify the hash chain of the audit log | Admins and Owner |
| Owner Dashboard | Traffic, registrations, auctions, AI usage, per-admin activity, the audit log, AI quotas, email delivery (with retry) and a client-IP diagnostic | Owner |
| Account administration | Registered users and admins with signup IP and approximate location; suspend or reactivate with a reason | Owner |

### AI and machine-learning features

| Feature | Description | Available To | Runs on |
|---|---|---|---|
| **1. AI Listing Studio** | Upload a product photo and get an editable listing draft: title, description, category, condition and attributes, plus locally computed image facts | Admins and Owner | **Gemini → GroqCloud → local template** |
| **2. AI Analytics Report** | A short headline with highlights, concerns and recommendations, written only from aggregate platform metrics | Admins and Owner | **Gemini → GroqCloud → deterministic template** |
| **3. Smart Search** | Rule-based query parsing plus semantic matching with local 384-dimensional embeddings in pgvector | Everyone | **Local only** (fastembed + pgvector, with Postgres full-text search as fallback) |
| **4. Bid Integrity Monitor** | Flags unusual bidding patterns with an anomaly score, plain-language indicators and a relationship graph for human review | Admins and Owner | **Local only** (scikit-learn IsolationForest, rules, NetworkX) |

**Which features call external AI APIs?** Only the two generative features, Listing Studio and Analytics Report. They share one routing layer:

1. **Cache first.** A validated answer from any provider is stored in `ai_cache`, keyed by a SHA-256 hash of the task, schema, prompt and image, and is reused for 7 days.
2. **Gemini (primary).** An ordered model chain: `GEMINI_MODEL` (default `gemini-3.8-flash`), then `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite`. Each model has its own circuit breaker (opened by 3 failures, 120 s cooldown), and retired models are disabled.
3. **GroqCloud (secondary).** One attempt, with strict JSON-schema output: `qwen/qwen3.8-27b` for image tasks and `openai/gpt-oss-20b` for text tasks.
4. **Deterministic fallback.** If neither provider is configured, available or within its daily free-usage limit, the feature returns a template result and says why.

Smart Search and the Bid Integrity Monitor never call an external AI service. Sealed bid amounts, nonces, commitments and keys are never sent to any AI, and no AI or heuristic takes part in choosing a winner.

---

## 🏗️ System Architecture

AURELOT uses a strict three-tier architecture. The browser talks to Supabase only for authentication and Realtime signals. **All business data goes through FastAPI**, which is the only component holding database credentials, the Storage secret key and the bid encryption keys.

```mermaid
flowchart TB
    subgraph T1["Tier 1: Presentation (Next.js 16 · React 19 · TypeScript · Tailwind on Vercel)"]
        direction LR
        UI_PUBLIC["Public pages<br/>Landing · Marketplace<br/>Auction detail · Smart Search"]
        UI_USER["Bidder pages<br/>Bid panel · My Bids<br/>Notifications · Account"]
        UI_ADMIN["Admin pages<br/>Auction editor · Listing Studio<br/>Analytics · Integrity"]
        UI_OWNER["Owner Dashboard<br/>Accounts · Traffic · AI quotas<br/>Audit · Email delivery"]
        UI_AUTH["Auth UI<br/>Sign in · Register<br/>Password reset · Google"]
        CRYPTO["Browser crypto<br/>SHA-256 commitment<br/>+ random nonce"]
        RQ["TanStack Query API clients<br/>Bearer access token"]
        PROXY["Next.js proxy + route handlers<br/>session refresh · /auth/callback<br/>/auth/oauth/start"]
    end

    subgraph T2["Tier 2: Application (FastAPI on Render)"]
        direction TB
        MW["Middleware<br/>RequestGuard body caps · CORS · request log"]
        AUTHZ["Auth & roles<br/>JWT via JWKS or HS256 · bidder / admin / owner · suspension check"]
        ROUTERS["API routers under /api/v1<br/>health · auth · me · auctions · bids · admin · ai · search · owner · telemetry · email"]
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

**How a request flows**

- **Signed-in API calls.** The frontend attaches the Supabase access token as a `Bearer` header. FastAPI verifies the token locally, using the cached JWKS public keys (or the legacy HS256 secret if one is configured), then loads the profile and rejects suspended accounts. Admin and Owner routes add a role check.
- **Public pages** (marketplace, auction details, search) call FastAPI without a token. Only public listing fields are returned.
- **Next.js server code** (the session proxy, the OAuth start and the auth callback) calls the same API from the server. The proxy also refreshes the session and redirects signed-out visitors away from private pages. This is a convenience only: authorization is always enforced by FastAPI and the database.
- **Database privileges.** FastAPI connects with the database owner role. Browser clients get no table privileges except a few read-only, RLS-protected ones: their own profile, their own notifications, public auction events, and their own email preferences.
- **Realtime.** Supabase Realtime pushes row changes on `notifications` and `auction_events`. The frontend uses them only as signals and re-fetches the data through FastAPI. `bids` and `bid_events` are never published.

---

## 🧠 Backend Architecture & AI Pipeline

### Main components

| Component / Module | Responsibility |
|---|---|
| `app/main.py` | App factory (`create_app`) that wires settings, database engine, token verifier, Storage client, bid cipher, AI router, rate limiters, embedder, email mode validation and the APScheduler jobs. Registers 11 routers under `/api/v1` |
| `app/core/config.py` | Typed settings (pydantic-settings) loaded from the environment or `backend/.env`. Secrets are `SecretStr` |
| `app/core/security.py` | `SupabaseTokenVerifier`: fixed algorithm allow-list, JWKS for ES256/RS256, HS256 only with a configured secret; audience, issuer, expiry and subject are required |
| `app/core/request_guard.py` | ASGI middleware that caps request bodies and verifies the token on upload routes **before** any upload bytes are read |
| `app/core/bid_crypto.py` | Commitments, AES-256-GCM `BidCipher` with a versioned keyring, `commitments_root`, keyed IP/UA fingerprints |
| `app/api/deps.py` | `get_current_user` (rejects suspended accounts), `require_admin` (admin or owner), `require_owner` |
| `app/api/routers/*` | HTTP layer: `health`, `auth`, `me`, `auctions`, `bids`, `admin`, `ai`, `search`, `owner`, `telemetry`, `email` |
| `app/repositories/*` | SQL access for auctions, bids, images, audit, lifecycle, notification events and profiles |
| `app/domain/auction_rules.py` | Status-transition and editability rules shared with the database triggers |
| `app/services/auction_admin.py`, `auctions.py`, `storage.py`, `image_processing.py` | Admin auction workflows, public listing reads, Storage uploads, and image sanitising (content sniffing, pixel limit, EXIF removal, WebP re-encode) |
| `app/services/bidding.py` | Sealed-bid submission, revision, withdrawal and re-submission, one transaction each with row locks |
| `app/services/bid_reveal.py` | **The only code allowed to decrypt bids**: verify commitments, choose the winner deterministically and write the results atomically |
| `app/services/lifecycle.py` | Idempotent scheduler steps (scheduled → live → closing → closed), closing reminders, embedding refresh |
| `app/services/results.py`, `my_bids.py`, `notifications.py` | Post-closing results, the bidder's own bid list and history, the in-app notification inbox |
| `app/ai/router.py` | `AIRouter`: cache → Gemini → GroqCloud → caller's fallback; skips providers that hit their budget |
| `app/ai/gemini.py`, `app/ai/groq.py` | Provider clients with schema-validated JSON output, per-model circuit breakers, scrubbed error logging and usage recording |
| `app/ai/listing.py` | AI Listing Studio prompt, local image facts, template fallback, per-admin `RateLimiter` |
| `app/services/analytics.py` | Analytics computed in SQL and Python, plus the AI narrative with a template fallback |
| `app/ai/search.py`, `app/services/search.py` | Query parser, `Embedder` (fastembed `all-MiniLM-L6-v2`), pgvector similarity search, full-text fallback |
| `app/ai/integrity.py`, `app/services/integrity.py` | Feature extraction from activity metadata, IsolationForest scoring, rule indicators, relationship graph, review decisions |
| `app/ai/usage.py`, `app/services/ai_quota.py` | Per-call usage records (provider-reported tokens and rate-limit headers), daily request limits and threshold alerts |
| `app/services/accounts.py`, `oauth.py`, `owner_analytics.py` | Owner account administration, suspension, registration context, self-deletion; Google OAuth account-type intent; Owner dashboard aggregates |
| `app/mail/*`, `app/services/email_center.py` | Email modes (`log` / `sandbox` / `live`, fail-closed), Resend provider, Jinja templates, signed unsubscribe tokens, outbox worker |

### Auction lifecycle

Status transitions are enforced by the `guard_auction_update` trigger as well as the application code.

```mermaid
stateDiagram-v2
    [*] --> draft: admin creates
    draft --> scheduled: publish (future start)
    draft --> live: publish (start time reached)
    scheduled --> draft: unpublish
    scheduled --> live: scheduler at start_time
    live --> closing: scheduler at end_time / admin "close now"
    closing --> closed: reveal engine settles
    draft --> cancelled: cancel
    scheduled --> cancelled: cancel (reason)
    live --> cancelled: cancel (reason)
    closed --> [*]
    cancelled --> [*]
```

### Sealed bid: submission and reveal

```mermaid
sequenceDiagram
    autonumber
    actor B as Bidder (browser)
    participant API as FastAPI /auctions/{id}/bid
    participant DB as PostgreSQL
    participant JOB as Lifecycle job
    participant REV as Reveal engine

    B->>B: nonce = 32 random bytes (Web Crypto)
    B->>B: C = SHA-256("sbn-bid-v1|auction|bidder|amount|nonce")
    B->>API: POST {amount, nonce, commitment} + Bearer JWT
    API->>API: verify JWT, role = bidder, not suspended
    API->>DB: lock auction row, check live and deadline (DB clock)
    API->>API: recompute C and compare
    API->>API: AES-256-GCM encrypt {amount, nonce}, AAD bound to auction, bidder, revision, key version
    API->>DB: upsert bid (ciphertext, iv, commitment) + bid_events row + audit entry
    Note over DB: guard_bid_write trigger rejects writes after end_time
    API-->>B: receipt (commitment, revision, time), never the amount
    JOB->>DB: at end_time: live → closing
    JOB->>REV: settle closing auctions
    REV->>DB: lock auction and bids, compute commitments_root first
    REV->>REV: decrypt each bid, re-verify its commitment (failures are excluded and recorded)
    REV->>DB: winner = highest amount → earliest final revision → lowest id (reserve check)
    REV->>DB: write auction_results (write-once), status closed, notifications, audit
```

### AI Listing Studio pipeline

An admin uploads a product photo. The backend sanitises the image, then asks Gemini for a structured listing draft. If Gemini fails, it tries GroqCloud, and if both fail it returns a template. The validated suggestion goes back to the admin's form, where they review, edit and save it themselves.

```mermaid
sequenceDiagram
    autonumber
    actor A as Admin
    participant UI as Listing Studio (Next.js)
    participant API as POST /admin/ai/listing-suggestions
    participant IMG as image_processing
    participant R as AIRouter
    participant C as ai_cache / ai_usage
    participant G as Gemini
    participant Q as GroqCloud

    A->>UI: choose product photo
    UI->>API: multipart upload + Bearer JWT
    API->>API: RequestGuard: verify token before body · require_admin · 12 req/min per admin
    API->>IMG: sniff real format, pixel limit, strip EXIF/GPS, re-encode WebP
    IMG-->>API: sanitised WebP + local image facts (size, colours)
    API->>R: generate_json(task="listing_studio.v1", schema, prompt, image ≤ 768 px)
    R->>C: cache lookup (SHA-256 key)
    alt cache hit
        C-->>R: validated draft
    else cache miss
        R->>C: daily request limit check
        R->>G: structured JSON request (model chain, per-model breaker)
        alt Gemini returns valid JSON
            G-->>R: draft (Pydantic-validated)
        else Gemini unavailable, quota, timeout or invalid
            R->>Q: one attempt, strict json_schema (vision model)
            alt GroqCloud returns valid JSON
                Q-->>R: draft (Pydantic-validated)
            else both unavailable
                R-->>API: AIUnavailable(reason)
            end
        end
        R->>C: store validated answer · record usage
    end
    API-->>UI: ListingSuggestion (AI draft or template + reason)
    UI-->>A: editable suggestions
    A->>UI: review, edit, save
    UI->>API: POST /admin/auctions (draft), then upload photo
```

### Other pipelines

**AI Analytics Report** (`POST /admin/analytics/report`)
1. `analytics.compute()` builds every figure in SQL and Python. Money comes only from `auction_results` (written at closing) and public starting prices. Live auctions contribute counts only, and nothing is decrypted.
2. The router passes only these aggregates (no names, ids or per-bid data) to `AIRouter` with a prompt that forbids inventing numbers.
3. The answer must validate against `AnalyticsReportAI` (headline, highlights, concerns, recommendations). Otherwise a deterministic `template_report` is returned with the reason.
4. Listing Studio and this report share the same per-admin limit (12 requests per minute), the cache and the quota checks.

**Smart Search** (`GET /search?q=`)
1. `parse_query()` uses explicit rules to extract a price range ("under ₹10k", "over 2 lakh"), an ending window ("today", "this week", "ending soon"), a status and a category. The rest of the query becomes the semantic text.
2. That text is embedded **on the server** with `all-MiniLM-L6-v2` (fastembed, ONNX Runtime, 384 dimensions).
3. pgvector cosine search over `auction_embeddings` (HNSW index) is combined with the parsed filters and public statuses. A listing counts as a match at cosine similarity ≥ 0.3, or ≥ 0.1 when it is in a category the user named, which also gets a +0.12 boost.
4. If the model cannot load, the search falls back to Postgres full-text search (`websearch_to_tsquery`).
5. The lifecycle job keeps embeddings up to date, re-embedding a listing only when the SHA-256 hash of its public text changes. Search is limited to 40 requests per minute per IP.

**Bid Integrity Monitor** (`POST /admin/ai/integrity/runs`)
1. The monitor loads **metadata only** from `bid_events`: event times, revision counts, auction and bidder ids, and keyed IP/user-agent fingerprints. It never reads amounts, ciphertexts or commitments.
2. It builds one sample per (bidder, auction) pair. **Machine learning:** an `IsolationForest` (200 trees) gives each sample an anomaly score, expressed as its percentile rank among the samples.
3. **Rules:** transparent indicators, each with a plain-language explanation and a benign alternative: `shared_device`, `shared_network`, `revision_burst`, `late_activity`, `new_account` and `frequent_copartner`.
4. **Graph:** a NetworkX relationship graph of shared devices, shared networks and co-participation.
5. The run and its flags (risk level `low`, `medium` or `high`) are stored. Admins record a review decision (`dismissed` or `needs_follow_up`) with a note. Nothing happens automatically. A labelled synthetic dataset is used only by the automated evaluation tests.

### Provider priority, validation, caching and quotas

| Concern | Implementation |
|---|---|
| Priority | Cache → Gemini model chain → GroqCloud → deterministic local template |
| Response validation | Every provider answer is parsed into a Pydantic schema; anything invalid counts as a failure (`invalid_response`) |
| Resilience | Per-model circuit breakers (`AI_BREAKER_FAILURES`, `AI_BREAKER_COOLDOWN_SECONDS`); a 429 is classified as rate-limited or quota-exhausted; GroqCloud's `retry-after` is respected; no retry loops |
| Caching | `ai_cache` keyed by SHA-256 of task + schema + prompt + image, TTL `AI_CACHE_TTL_HOURS` (default 168) |
| Usage tracking | One `ai_usage` row per call or cache hit: provider, model, task, status, provider-reported token counts, latency and rate-limit headers. The Owner dashboard shows usage and an estimated list-price cost |
| Quotas | A daily request limit per provider, from Owner settings (`ai_quota_settings`), environment variables (`*_DAILY_REQUEST_LIMIT`) or GroqCloud's reported limit; the smallest known limit applies. Over the limit, the provider is skipped (`budget_blocked`); alerts fire at 70 %, 85 %, 95 % and 100 % |
| Rate limiting | In-process per-key limiters: AI 12 per minute per admin, search 40 per minute per IP, telemetry 120 per minute per IP |

---

## 🗄️ Database Schema

The schema is defined by **22 ordered SQL migrations** in [`database/migrations`](database/migrations). They create **25 tables** in the `public` schema, all with Row Level Security enabled, plus the pgvector extension. `scripts/migrate.py` records the migrations it has applied, with checksums, in `bidnet_meta.schema_migrations`.

The diagrams below are split by domain. `auth_users` stands for Supabase's `auth.users` table.

### Accounts, auctions and sealed bids

```mermaid
erDiagram
    auth_users ||--|| profiles : "id (on delete cascade)"
    profiles ||--o{ auctions : "created_by"
    auctions ||--o{ auction_images : "auction_id"
    auctions ||--o| auction_embeddings : "auction_id"
    auctions ||--o{ auction_events : "auction_id"
    auctions ||--o{ bids : "auction_id"
    profiles ||--o{ bids : "bidder_id"
    bids ||--o{ bid_events : "bid_id"
    auctions ||--o{ bid_events : "auction_id"
    profiles ||--o{ bid_events : "bidder_id"
    auctions ||--o| auction_results : "auction_id"
    bids |o--o| auction_results : "winner_bid_id"
    profiles |o--o{ auction_results : "winner_id"

    profiles {
        uuid id PK "FK auth.users"
        text full_name
        app_role role "bidder | admin | owner"
        boolean is_suspended
        timestamptz suspended_at
        uuid suspended_by
        text suspension_reason
        timestamptz deleted_at
        timestamptz created_at
    }
    auctions {
        uuid id PK
        uuid created_by FK
        text title
        text description
        text category
        text item_condition
        bigint starting_price "paise"
        bigint reserve_price "nullable"
        char3 currency "INR"
        timestamptz start_time
        timestamptz end_time
        auction_status status
        boolean show_bid_count
        int version "optimistic lock"
        text cancel_reason
        text catalog_key UK "demo listings only"
    }
    auction_images {
        uuid id PK
        uuid auction_id FK
        text storage_path UK
        text alt_text
        boolean is_primary "one per auction"
        int sort_order
        text content_type
        int width
        int height
        int size_bytes
    }
    auction_embeddings {
        uuid auction_id PK "FK auctions"
        vector384 embedding "HNSW cosine"
        text model
        char64 text_hash
        timestamptz embedded_at
    }
    auction_events {
        bigint id PK
        uuid auction_id FK
        auction_status status
        text title
        timestamptz created_at
    }
    bids {
        uuid id PK
        uuid auction_id FK
        uuid bidder_id FK
        bytea ciphertext "AES-256-GCM"
        bytea iv
        smallint key_version
        char64 commitment "SHA-256"
        int revision "1..50"
        timestamptz first_submitted_at
        timestamptz submitted_at
        timestamptz withdrawn_at
        int withdrawn_revision
        bigint revealed_amount "after closing"
        char64 revealed_nonce
        boolean commitment_verified
        text invalid_reason
    }
    bid_events {
        bigint id PK "append-only"
        uuid bid_id FK
        uuid auction_id FK
        uuid bidder_id FK
        text event "submitted | revised | withdrawn | resubmitted"
        int revision
        char64 commitment
        text ip_hash "HMAC"
        text ua_hash "HMAC"
        timestamptz created_at
    }
    auction_results {
        uuid auction_id PK "FK auctions, write-once"
        uuid winner_bid_id FK
        uuid winner_id FK
        bigint clearing_price
        int total_bids
        int valid_bids
        boolean reserve_met
        text outcome "winner | reserve_not_met | no_valid_bids | no_bids"
        char64 commitments_root
        timestamptz finalized_at
    }
```

### Notifications, email and account administration

```mermaid
erDiagram
    profiles ||--o{ notifications : "user_id"
    notifications ||--o| email_outbox : "notification_id (unique)"
    profiles ||--o{ email_outbox : "user_id"
    email_templates_map ||--o{ email_outbox : "template"
    profiles ||--o| email_preferences : "user_id"
    profiles ||--o{ account_status_events : "user_id"
    profiles ||--o| registration_context : "user_id"
    profiles ||--o| oauth_role_confirmations : "user_id"

    profiles {
        uuid id PK
        app_role role
    }
    notifications {
        uuid id PK
        uuid user_id FK
        text type
        jsonb payload
        text dedupe_key "unique per user"
        timestamptz read_at
        timestamptz created_at
    }
    email_outbox {
        uuid id PK
        uuid notification_id FK
        uuid user_id FK
        text template FK
        text category
        jsonb params "no confidential keys"
        text status "queued | sending | sent | failed_retrying | dead | skipped | cancelled"
        text skip_reason
        int attempts
        timestamptz next_attempt_at
        timestamptz locked_until
        text provider_message_id
        timestamptz sent_at
    }
    email_templates_map {
        text template PK
        text notification_type
        text category
        text_array param_keys
        boolean enabled
    }
    email_preferences {
        uuid user_id PK "FK profiles"
        boolean bid_receipts
        boolean closing_reminders
        boolean admin_lifecycle
        boolean owner_alerts
    }
    email_suppressions {
        char64 email_sha256 PK
        text reason
        timestamptz created_at
    }
    account_status_events {
        bigint id PK
        uuid user_id FK
        text action "suspended | activated"
        text reason
        uuid actor_id
        timestamptz created_at
    }
    registration_context {
        uuid user_id PK "FK profiles"
        inet ip_address
        text city
        text region
        text country
        text geo_status
    }
    oauth_role_confirmations {
        uuid user_id PK "FK profiles"
        text account_type
        timestamptz confirmed_at
    }
    oauth_intent_uses {
        text nonce PK "single-use"
        uuid user_id
        timestamptz used_at
    }
```

### Audit, AI and monitoring

```mermaid
erDiagram
    integrity_runs ||--o{ integrity_flags : "run_id (cascade)"
    auctions |o--o{ integrity_flags : "auction_id (set null)"
    profiles |o--o{ integrity_flags : "bidder_id (set null)"

    auctions {
        uuid id PK
    }
    profiles {
        uuid id PK
    }
    audit_logs {
        bigint id PK "append-only"
        bigint chain_seq UK
        uuid actor_id "deliberately not a FK"
        text action
        text entity_type
        text entity_id
        jsonb metadata
        char64 prev_hash
        char64 hash "SHA-256 chain"
        timestamptz created_at
    }
    integrity_runs {
        uuid id PK
        boolean synthetic
        text model_version
        uuid ran_by
        int samples
        int flagged
        jsonb metrics
        jsonb graph
        timestamptz ran_at
    }
    integrity_flags {
        uuid id PK
        uuid run_id FK
        uuid auction_id FK
        uuid bidder_id FK
        text subject_label
        text risk_level "low | medium | high"
        real anomaly_score "0..1"
        jsonb indicators
        jsonb features
        integrity_review_status review_status
        text resolution_note
        uuid reviewed_by
    }
    ai_cache {
        char64 key PK
        text task
        text model
        jsonb response
        timestamptz expires_at
    }
    ai_usage {
        bigint id PK
        text provider "gemini | groq | cache"
        text model
        text task
        text status
        int input_tokens
        int output_tokens
        int total_tokens
        int latency_ms
        int rl_remaining_requests
        timestamptz occurred_at
    }
    ai_quota_settings {
        text provider PK "gemini | groq"
        int daily_request_limit
        uuid updated_by
    }
    ai_quota_alerts {
        text provider PK
        date day PK
        int threshold PK "70 | 85 | 95 | 100"
    }
    page_views {
        bigint id PK
        text route
        uuid visitor_id "anonymous"
        boolean signed_in
        text referrer
        timestamptz occurred_at
    }
```

**Key database functions and triggers**

| Function / trigger | Purpose |
|---|---|
| `handle_new_user` (on `auth.users` insert) | Creates the profile; the role is `admin` only when sign-up asked for an admin account, otherwise `bidder` (never `owner`) |
| `guard_auction_update` / `guard_auction_delete` | Valid status transitions only; title, prices and times locked once live; closed or cancelled auctions are frozen; only drafts can be deleted; bumps `version` |
| `guard_auction_creator` / `guard_auction_actor` | Only active admins or the owner create auctions; when an actor is set, only the creator may modify an auction or its images |
| `guard_bid_write` / `guard_bid_bidder_role` | Bids only while live and before `end_time` (database clock); revisions increase by exactly one; reveal data only while closing, and only once; withdrawals follow strict rules; no deletes |
| `prevent_mutation` | Makes `audit_logs`, `bid_events` and `auction_results` append-only (no update, delete or truncate) |
| `audit_chain_link` / `audit_chain_verify()` | Assigns `chain_seq` and `prev_hash` and computes the SHA-256 row hash under an advisory lock; verification returns the first broken sequence, if any |
| `guard_profile_update` / `guard_owner_delete` | The single owner can never be suspended or deleted; deleted profiles stay suspended |
| `emit_auction_event` | Records public status changes in `auction_events` for Realtime |
| `notifications_enqueue_email` / `email_template_for` | Turns qualifying notifications into an `email_outbox` row, applying preferences, suppressions, suspension and deletion, without storing an address |

**Storage:** migration 004 creates a public `auction-images` bucket (5 MB limit; WebP, JPEG and PNG only). Only FastAPI writes to it, using the secret key. Objects are served through public URLs and optimised by `next/image`.

---

## 📋 Table-by-Table Schema Summary

### Identity and accounts

| Table | Primary Key | Important Columns | Foreign Keys / Relationships | Purpose |
|---|---|---|---|---|
| `profiles` | `id` (uuid) | `full_name`, `role` (`bidder` / `admin` / `owner`), `is_suspended`, `suspended_at`, `suspension_reason` (nullable), `deleted_at` (nullable) | `id` → `auth.users.id` (cascade). Partial unique index allows **one** owner | Application identity and role for each Supabase Auth user |
| `account_status_events` | `id` (identity) | `action` (`suspended` / `activated`), `reason`, `actor_id` | `user_id` → `profiles` (cascade) | History of suspensions and reactivations shown to the Owner |
| `registration_context` | `user_id` | `ip_address` (inet, nullable), `city`, `region`, `country`, `geo_status` | `user_id` → `profiles` (cascade) | IP and approximate location observed at sign-up; Owner-only, never guessed |
| `oauth_intent_uses` | `nonce` | `user_id`, `used_at` | none | Burns each signed Google sign-in intent so it can be used only once |
| `oauth_role_confirmations` | `user_id` | `account_type` (`user` / `admin` / `owner`) | `user_id` → `profiles` (cascade) | Records that a Google account's type was settled |

### Auctions and sealed bidding

| Table | Primary Key | Important Columns | Foreign Keys / Relationships | Purpose |
|---|---|---|---|---|
| `auctions` | `id` | `title` (3–140 chars), `description`, `category`, `starting_price`, `reserve_price` (nullable, ≥ start), `currency`, `start_time` < `end_time`, `status`, `version`, `cancel_reason`, `catalog_key` (unique when set) | `created_by` → `profiles` (restrict) | Auction listings and their lifecycle state |
| `auction_images` | `id` | `storage_path` (unique), `alt_text`, `is_primary` (one per auction), `sort_order`, `content_type`, `width`, `height`, `size_bytes` | `auction_id` → `auctions` (cascade) | Photos stored in Supabase Storage |
| `auction_embeddings` | `auction_id` | `embedding` vector(384), `model`, `text_hash` | `auction_id` → `auctions` (cascade). HNSW cosine index | Semantic search vectors built from public listing text |
| `auction_events` | `id` (identity) | `status`, `title`, `created_at` | `auction_id` → `auctions` (cascade) | Public status-change feed for Realtime |
| `bids` | `id` | `ciphertext`, `iv`, `key_version`, `commitment` (64 hex), `revision` (1–50), `submitted_at`, `withdrawn_at` / `withdrawn_revision` (nullable, consistent pair), `revealed_amount` / `revealed_nonce` / `commitment_verified` / `invalid_reason` (null until closing) | `auction_id` → `auctions`, `bidder_id` → `profiles` (both restrict). **Unique (`auction_id`, `bidder_id`)** | One sealed bid per bidder per auction; no client access at all |
| `bid_events` | `id` (identity) | `event` (`submitted` / `revised` / `withdrawn` / `resubmitted`), `revision`, `commitment`, `ip_hash`, `ua_hash` | `bid_id` → `bids`, `auction_id` → `auctions`, `bidder_id` → `profiles` | Append-only history of bid activity; input to the Integrity Monitor |
| `auction_results` | `auction_id` | `outcome`, `clearing_price` (nullable), `total_bids`, `valid_bids`, `reserve_met`, `commitments_root`, `finalized_at` | `auction_id` → `auctions`; `winner_bid_id` → `bids` (nullable); `winner_id` → `profiles` (nullable) | Write-once settlement record produced by the reveal engine |

### Notifications and email

| Table | Primary Key | Important Columns | Foreign Keys / Relationships | Purpose |
|---|---|---|---|---|
| `notifications` | `id` | `type`, `payload` (jsonb), `read_at` (nullable), `dedupe_key` (unique per user when set) | `user_id` → `profiles` (cascade) | In-app notifications; published to Realtime; RLS lets users read and mark only their own |
| `email_templates_map` | `template` | `notification_type`, `category`, `param_keys` (no confidential keys allowed), `enabled` | none (17 seeded rows) | Which notifications become emails, and which payload keys a template may use |
| `email_preferences` | `user_id` | `bid_receipts`, `closing_reminders`, `admin_lifecycle`, `owner_alerts` | `user_id` → `profiles` (cascade) | Optional email categories; essential emails cannot be switched off |
| `email_suppressions` | `email_sha256` | `reason` (`hard_bounce` / `complaint` / `unsubscribe_all` / `manual`) | none | Hashed addresses that must never be emailed |
| `email_outbox` | `id` | `template`, `category`, `params`, `status`, `skip_reason`, `attempts`, `next_attempt_at`, `locked_until`, `provider_message_id`, `last_error` | `notification_id` → `notifications` (**unique**), `user_id` → `profiles`, `template` → `email_templates_map` | Transactional email queue and delivery log; never stores an email address |

### Audit, AI and monitoring

| Table | Primary Key | Important Columns | Foreign Keys / Relationships | Purpose |
|---|---|---|---|---|
| `audit_logs` | `id` (identity) | `chain_seq` (unique), `action`, `entity_type`, `entity_id`, `metadata`, `prev_hash`, `hash` | `actor_id` is **deliberately not a foreign key**, so the log survives account deletion | Append-only, hash-chained record of important actions |
| `integrity_runs` | `id` | `synthetic`, `model_version`, `samples`, `flagged`, `metrics`, `graph` | none | One Integrity Monitor run and its relationship graph |
| `integrity_flags` | `id` | `subject_label`, `risk_level`, `anomaly_score` (0–1), `indicators`, `features`, `review_status`, `resolution_note` | `run_id` → `integrity_runs` (cascade); `auction_id`, `bidder_id` (nullable, set null) | Flagged (bidder, auction) pairs awaiting human review |
| `ai_cache` | `key` (SHA-256) | `task`, `model`, `response`, `expires_at` | none | Validated AI answers reused across providers |
| `ai_usage` | `id` (identity) | `provider`, `model`, `task`, `status`, token counts, `latency_ms`, `retry_after_s`, rate-limit header columns | none | Per-call AI usage telemetry for the Owner |
| `ai_quota_settings` | `provider` | `daily_request_limit` (nullable), `note`, `updated_by` | none | Owner-configured daily request ceilings |
| `ai_quota_alerts` | (`provider`, `day`, `threshold`) | `threshold` ∈ {70, 85, 95, 100} | none | Ensures each quota alert fires once per provider per day |
| `page_views` | `id` (identity) | `route`, `visitor_id` (anonymous uuid), `signed_in`, `referrer` (external host only) | none | Anonymous traffic statistics for the Owner Dashboard |

Browser clients can only read their own profile, notifications and email preferences, public auction events, and published auctions and images (public columns only). Everything else, including `bids`, `bid_events` and `audit_logs`, has **no client grants** and is reachable only through FastAPI.

---

## 🧱 Technology Stack

Versions come from `frontend/package.json`, `backend/requirements*.txt` and `backend/pyproject.toml`.

| Layer | Technologies | Purpose |
|---|---|---|
| **Frontend** | Next.js 16.4.6 · React 19.3.0 · TypeScript 5 · Tailwind CSS 4.3.3 · shadcn 4 on `@base-ui/react` 1.9 · TanStack Query 5.108 · lucide-react · sonner · next-themes | App Router UI, data fetching and caching, components, toasts |
| **Frontend auth** | `@supabase/ssr` 0.12.7 · `@supabase/supabase-js` 2.120 | Session cookies, sign-in, OAuth (PKCE), Realtime |
| **Backend** | Python ≥ 3.12 · FastAPI 0.165.0 · Uvicorn 0.55.0 · Pydantic 2.14.4 · pydantic-settings 2.16.3 · python-multipart 0.0.34 | REST API, validation, configuration, uploads |
| **Database access** | SQLAlchemy 2.1.9 (asyncio) · asyncpg 0.32.0 | Async PostgreSQL access with explicit SQL |
| **Database** | Supabase PostgreSQL · pgvector · RLS, triggers, PL/pgSQL functions | Data, integrity rules, vector search |
| **Background jobs** | APScheduler 3.11.3 | Auction lifecycle (every 10 s) and email worker (every 15 s) |
| **AI and ML** | google-genai 3.6.1 · GroqCloud over httpx 0.29.0 · fastembed 0.9.1 · scikit-learn 1.9.1 · NetworkX 3.7 · Pillow 13.0.0 | Generative AI with fallback, local embeddings, anomaly detection, graphs, image handling |
| **Security** | `cryptography` (AES-GCM, via PyJWT[crypto]) · PyJWT 2.15.1 · Web Crypto API · HMAC-SHA-256 | Sealed-bid encryption, JWT verification, browser commitments, fingerprints, signed tokens |
| **Storage** | Supabase Storage (`auction-images`) · `next/image` | Listing photos and optimised delivery |
| **Email** | Jinja2 3.1.6 · Resend adapter | Transactional email rendering and delivery (log mode by default) |
| **Documents** | jsPDF 4.2 | Downloadable bid receipts |
| **Testing** | pytest 9.2.0 · pytest-asyncio 1.5.0 · Vitest 5.1 · ESLint 9 (`eslint-config-next`) · TypeScript compiler | Unit, integration and component tests, linting, type checks |
| **Deployment** | Vercel · Render Blueprint (`render.yaml`, Python 3.12.6) · Supabase | Hosting for frontend, backend and data |

> The PostgreSQL and pgvector versions are managed by Supabase and are not pinned in this repository.

---

## 📁 Folder Structure

```text
aurelot/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI factory, middleware, scheduler, router registration
│   │   ├── api/
│   │   │   ├── deps.py             # current user, admin/owner guards, injected services
│   │   │   └── routers/            # health, auth, me, auctions, bids, admin, ai, search, owner, telemetry, email
│   │   ├── ai/                     # router (fallback chain), gemini, groq, listing, search, integrity, usage
│   │   ├── core/                   # config, security (JWT), bid_crypto, request_guard, errors
│   │   ├── db/session.py           # async engine, sessions, unit of work
│   │   ├── domain/auction_rules.py # status and editability rules
│   │   ├── mail/                   # email modes, provider, rendering, tokens, worker, templates/
│   │   ├── repositories/           # SQL access (auctions, bids, images, audit, lifecycle, ...)
│   │   ├── schemas/                # Pydantic models (auction, bid, user, common)
│   │   └── services/               # business logic (bidding, bid_reveal, lifecycle, analytics, ...)
│   ├── scripts/                    # migrate, seed, promote_admin/owner, key generators, e2e checks
│   ├── tests/                      # unit tests
│   │   └── integration/            # live-database tests (opt-in)
│   ├── pyproject.toml              # Python ≥ 3.12, pytest configuration
│   ├── requirements.txt            # runtime dependencies
│   └── requirements-dev.txt        # + pytest, pytest-asyncio
├── database/
│   ├── migrations/                 # 001_core_schema.sql … 022_email_outbox.sql
│   ├── catalog/                    # demo catalogue image metadata
│   └── seed.sql                    # small sample data set
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx            # landing page
│   │   │   ├── (app)/              # marketplace, auctions/[id], my-bids, notifications, account, admin/*, owner
│   │   │   ├── (auth)/             # login, register, forgot-password, reset-password
│   │   │   ├── auth/               # callback, confirm, oauth/start route handlers
│   │   │   └── privacy/
│   │   ├── components/             # header, footer, image carousel, pagination, ui/ (shadcn)
│   │   ├── features/               # admin, auctions, auth, bidding, email, landing, notifications, owner, realtime
│   │   ├── lib/                    # api clients, supabase clients, env, route access, formatting
│   │   └── proxy.ts                # session refresh + optimistic route redirects
│   ├── next.config.ts              # next/image: allows public Supabase Storage objects
│   ├── package.json
│   └── vitest.config.mts
├── render.yaml                     # Render Blueprint for the backend
└── README.md
```

---

## ⚙️ Installation & Setup

### Prerequisites

| Requirement | Version / notes |
|---|---|
| Python | **3.12 or newer** (`requires-python = ">=3.12"`; Render uses 3.12.6) |
| Node.js | **22.x** recommended (the deployment runbook targets 22.x; developed on 22.12) |
| npm | Comes with Node.js (lockfile: `package-lock.json`) |
| Supabase project | A free-tier project works. It needs the `vector` extension (enabled by migration 012) and Storage |
| Git | To clone the repository |
| Optional | A Gemini API key and/or a GroqCloud API key (AI features fall back to templates without them); a Google OAuth client for Google sign-in |

**Supabase dashboard (one time)**
- **Authentication → URL Configuration:** Site URL `http://localhost:3000`; redirect URLs `http://localhost:3000/auth/callback` and `http://localhost:3000/auth/confirm`.
- Collect the **project URL**, the **publishable key** (`sb_publishable_…`), the **secret key** (`sb_secret_…`, backend only) and the **Session pooler** connection string (`DATABASE_URL`).

### A. Backend setup (Windows PowerShell)

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Create backend\.env and fill in the variables listed in section C.
# The .env templates are not committed; the table below is the reference.
New-Item -ItemType File .env

python scripts/check_auth_config.py     # shows whether your project signs JWTs with JWKS or HS256
python scripts/migrate.py               # applies database/migrations/*.sql in order
python scripts/generate_bid_key.py      # creates BID_ENCRYPTION_KEYS in backend\.env (never printed; back it up)
python scripts/generate_oauth_secret.py # optional: OAUTH_INTENT_SECRET for Google sign-in

uvicorn app.main:create_app --factory --reload --port 8000
```

- Health: `http://127.0.0.1:8000/api/v1/health` · database readiness: `/api/v1/health/ready`
- Interactive API docs: `http://127.0.0.1:8000/docs` (disabled when `APP_ENV=production`)

> ⚠️ **Keep the bid key safe.** Sealed bids can only be opened with the key that encrypted them. Losing `BID_ENCRYPTION_KEYS` makes existing bids impossible to reveal. Rotate by adding a new version and changing `BID_ACTIVE_KEY_VERSION`, never by removing old versions.

**First admin, owner and sample data**

```powershell
# Register in the app first, then:
python scripts/promote_admin.py you@example.com    # admin role (audited)
python scripts/promote_owner.py you@example.com    # optional: the single Owner
python scripts/migrate.py --seed                   # small sample data set (database/seed.sql)
python scripts/seed_catalog.py --dry-run           # preview the demo catalogue
python scripts/seed_catalog.py                     # create demo listings (idempotent, no fake bids)
```

### B. Frontend setup

```powershell
cd frontend
npm install
# Create frontend\.env.local with the three NEXT_PUBLIC_* variables from section C.
New-Item -ItemType File .env.local
npm run dev
```

The app runs at **http://localhost:3000**. Set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1` rather than `localhost`, because Node may resolve `localhost` to IPv6 only while Uvicorn listens on IPv4.

### C. Environment variables

Variable names are taken from `backend/app/core/config.py` and `frontend/src/lib/env.ts`. **Never commit real values.** Anything prefixed `NEXT_PUBLIC_` is visible in the browser.

**Backend (`backend/.env`)**

| Variable | Used By | Required / Optional | Purpose |
|---|---|---|---|
| `DATABASE_URL` | Backend | **Required** | Supabase Postgres URI (Session pooler); converted to `postgresql+asyncpg://` automatically |
| `SUPABASE_URL` | Backend | **Required** | Project URL; used for JWT issuer and JWKS |
| `SUPABASE_JWT_SECRET` | Backend | Optional | Only for projects still signing tokens with the legacy HS256 secret |
| `SUPABASE_SECRET_KEY` | Backend | Required for photo uploads | Storage writes (bypasses RLS); must not be the publishable key |
| `BID_ENCRYPTION_KEYS` | Backend | Required for bidding | Keyring `1:<base64 32 bytes>[,2:…]`; without it bidding and reveal are disabled |
| `BID_ACTIVE_KEY_VERSION` | Backend | Optional (default `1`) | Key version used for new bids |
| `GEMINI_API_KEY` | Backend | Optional | Enables Gemini for Listing Studio and Analytics Report |
| `GEMINI_MODEL` | Backend | Optional | First model in the Gemini chain (default `gemini-3.8-flash`) |
| `GROQ_API_KEY` | Backend | Optional | Enables the GroqCloud fallback |
| `GROQ_TEXT_MODEL` / `GROQ_VISION_MODEL` | Backend | Optional | Defaults `openai/gpt-oss-20b` / `qwen/qwen3.8-27b` |
| `GEMINI_DAILY_REQUEST_LIMIT` / `GROQ_DAILY_REQUEST_LIMIT` | Backend | Optional | Free-usage ceilings; the provider is skipped once reached |
| `AI_TIMEOUT_SECONDS`, `AI_CACHE_TTL_HOURS`, `AI_BREAKER_FAILURES`, `AI_BREAKER_COOLDOWN_SECONDS` | Backend | Optional | AI timeouts, cache lifetime and circuit breaker tuning |
| `EMBEDDINGS_ENABLED` / `EMBEDDINGS_CACHE_DIR` | Backend | Optional (default on) | Local Smart Search model; when off, search uses full-text only |
| `OAUTH_INTENT_SECRET` | Backend | Optional | HMAC key for Google sign-in intents; empty means Google sign-in is disabled |
| `CORS_ORIGINS` | Backend | Optional (default `http://localhost:3000`) | Comma-separated allowed frontend origins |
| `APP_ENV` / `LOG_LEVEL` | Backend | Optional | `development` / `test` / `production`; production hides `/docs` |
| `LIFECYCLE_ENABLED`, `LIFECYCLE_INTERVAL_SECONDS`, `CLOSING_REMINDER_HOURS` | Backend | Optional | Scheduler on/off, tick interval (10 s), reminder lead (24 h) |
| `EMAIL_MODE` | Backend | Optional (default `log`) | `log` (nothing sent), `sandbox` (allowlist only) or `live` (production only, fail-closed checks) |
| `EMAIL_FROM`, `RESEND_API_KEY`, `EMAIL_SANDBOX_ALLOWLIST`, `EMAIL_TOKEN_SECRET` | Backend | Optional | Sender, provider key, sandbox recipients, unsubscribe-link signing key |
| `EMAIL_WORKER_ENABLED`, `EMAIL_WORKER_INTERVAL_SECONDS`, `EMAIL_BATCH_SIZE`, `EMAIL_MAX_ATTEMPTS`, `EMAIL_PREVIEW_DIR` | Backend | Optional | Email worker tuning; preview files in log mode |
| `APP_PUBLIC_URL` / `API_PUBLIC_URL` | Backend | Optional | Absolute links used inside emails |
| `TRUSTED_PROXY_HOPS` / `TRUSTED_CLIENT_IP_HEADER` | Backend | Optional | Client-IP detection behind a proxy (Render uses `CF-Connecting-IP`) |
| `GEOIP_ENABLED` | Backend | Optional (default on) | Approximate sign-up location (city, region, country) for the Owner |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `JWT_AUDIENCE`, `JWT_LEEWAY_SECONDS`, `JWKS_CACHE_SECONDS`, `STORAGE_BUCKET`, `OAUTH_INTENT_TTL_SECONDS`, `GEOIP_URL`, `EMAIL_PROVIDER`, `APP_NAME` | Backend | Optional (advanced) | Connection pool, token verification, Storage bucket name, OAuth intent lifetime and other settings with safe defaults |

**Frontend (`frontend/.env.local`)**

| Variable | Used By | Required / Optional | Purpose |
|---|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Frontend | **Required** | Supabase project URL; also allows `next/image` to load public Storage objects |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Frontend | **Required** | Publishable (anon) key for Supabase Auth and Realtime; never the secret key |
| `NEXT_PUBLIC_API_URL` | Frontend | **Required** | FastAPI base URL including `/api/v1` |

**Which features need API keys?** Only AI Listing Studio and the AI Analytics Report use `GEMINI_API_KEY` or `GROQ_API_KEY`. Without them, both return deterministic template results. Smart Search (local embeddings) and the Bid Integrity Monitor (scikit-learn) need **no** external key. The embedding model is downloaded once, on first use, into `EMBEDDINGS_CACHE_DIR`.

### D. Running the complete application

Use two terminals:

```powershell
# Terminal 1: backend
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:create_app --factory --reload --port 8000
```

```powershell
# Terminal 2: frontend
cd frontend
npm run dev
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API | http://127.0.0.1:8000/api/v1 |
| API docs (development) | http://127.0.0.1:8000/docs |

---

## 🔌 Key API Endpoints

All routes are under **`/api/v1`**. FastAPI registers **62 operations on 55 paths** (counted from the generated OpenAPI schema). Errors always use `{"error": {"code": "...", "message": "..."}}`.

Access levels: **Public**: no token. **Signed in**: any active account. **Bidder**: role `bidder`. **Admin**: role `admin` or `owner`. **Owner**: role `owner`.

### Health and authentication

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| GET | `/health` | Liveness | Public |
| GET | `/health/ready` | Database readiness | Public |
| POST | `/auth/oauth/intent` | Signed, short-lived account-type intent for Google sign-in | Called by the Next.js server |
| POST | `/auth/oauth/complete` | Settle a new Google account's type or check an existing role | Signed in |
| GET | `/me` | Your profile and role | Signed in |
| GET | `/me/home` | Role and home page only (auth callback) | Signed in |
| POST | `/me/registration-context` | Record the sign-up IP (once) | Signed in |
| GET | `/me/deletion-preview` | What deleting your account would remove, keep or block | Signed in |
| DELETE | `/me` | Delete your own account (recent sign-in required) | Signed in (Users and Admins) |

### Auctions, marketplace and search

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| GET | `/auctions` | Browse published auctions (`status`, `category`, `limit`, `offset`) | Public |
| GET | `/auctions/categories` | Supported categories | Public |
| GET | `/auctions/{auction_id}` | Public auction details | Public |
| GET | `/search?q=` | Natural-language Smart Search | Public (40 req/min per IP) |
| POST | `/telemetry/pageview` | Record an anonymous page view | Public (120 req/min per IP) |

### Bidding and results

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| POST | `/auctions/{auction_id}/bid` | Submit or revise a sealed bid; returns a receipt, never the amount | Bidder |
| POST | `/auctions/{auction_id}/bid/withdraw` | Withdraw your current bid while live | Bidder |
| GET | `/auctions/{auction_id}/my-bid` | Your current sealed-bid receipt | Signed in |
| GET | `/me/bids` | Auctions you have bid on | Signed in |
| GET | `/me/bids/{auction_id}/events` | Your own bid history (commitments and times) | Signed in |
| GET | `/auctions/{auction_id}/results` | Revealed results after closing, without bidder identities | Signed in |

**Example: submit a sealed bid** (fields from `BidSubmit` / `BidReceipt`)

```jsonc
// POST /api/v1/auctions/{auction_id}/bid   (Authorization: Bearer <access token>)
{
  "amount": 1250000,                  // paise (₹12,500)
  "nonce": "<64 lowercase hex chars>", // 32 random bytes, fresh per revision
  "commitment": "<64 lowercase hex chars>" // SHA-256("sbn-bid-v1|auction|bidder|amount|nonce")
}
// 200 OK: a receipt with no amount
{
  "auction_id": "…", "bid_id": "…", "revision": 1,
  "commitment": "…", "submitted_at": "…", "first_submitted_at": "…",
  "duplicate": false, "withdrawn": false
}
```

### Notifications and email preferences

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| GET | `/me/notifications` | Latest notifications (bell) | Signed in |
| GET | `/me/notifications/page` | Paged notifications with unread count | Signed in |
| POST | `/me/notifications/{notification_id}/read` | Mark one as read | Signed in |
| POST | `/me/notifications/read-all` | Mark all as read | Signed in |
| GET / PATCH | `/me/email-preferences` | Read or change optional email categories | Signed in |
| GET | `/email/unsubscribe` | Describe an unsubscribe link (no change) | Signed token |
| POST | `/email/unsubscribe` | One-click unsubscribe (RFC 8058) | Signed token |

### Admin: auctions, results, audit and analytics

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| GET / POST | `/admin/auctions` | Your auctions including drafts / create a draft | Admin |
| GET / PATCH / DELETE | `/admin/auctions/{auction_id}` | Admin view / edit with optimistic locking / delete a draft | Admin |
| POST | `/admin/auctions/{auction_id}/publish` | Draft → scheduled (or live) | Admin |
| POST | `/admin/auctions/{auction_id}/unpublish` | Scheduled → draft | Admin |
| POST | `/admin/auctions/{auction_id}/cancel` | Cancel with a reason | Admin |
| POST | `/admin/auctions/{auction_id}/close` | Close a live auction now | Admin |
| POST | `/admin/auctions/{auction_id}/images` | Upload a photo (JPEG/PNG/WebP, ≤ 5 MB) | Admin |
| PATCH / DELETE | `/admin/auctions/{auction_id}/images/{image_id}` | Set primary or alt text / remove | Admin |
| GET | `/admin/auctions/{auction_id}/results` | Results with bidder identities (after closing) | Admin |
| GET | `/admin/audit/verify` | Verify the audit hash chain | Admin |
| GET | `/admin/analytics` | Computed platform analytics | Admin |
| POST | `/admin/analytics/report` | AI narrative of the analytics (template fallback) | Admin (12 req/min) |

### AI and integrity monitoring

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| GET | `/admin/ai/status` | AI availability, model chain and breaker states (no secrets) | Admin |
| POST | `/admin/ai/listing-suggestions` | AI Listing Studio: photo → editable draft | Admin (12 req/min) |
| POST | `/admin/ai/integrity/runs` | Run the Bid Integrity Monitor on real activity | Admin |
| GET | `/admin/ai/integrity/latest` | Latest run with flags and relationship graph | Admin |
| PATCH | `/admin/ai/integrity/flags/{flag_id}` | Record a human review decision | Admin |

### Owner operations

| Method | Endpoint | Description | Authentication / Role |
|---|---|---|---|
| GET | `/owner/overview` | Traffic, users, auctions, AI usage (aggregates) | Owner |
| GET | `/owner/registrations` | Registration statistics | Owner |
| GET | `/owner/accounts` | Users or admins with IP and approximate location | Owner |
| GET | `/owner/accounts/{user_id}` | One account with suspension history | Owner |
| POST | `/owner/accounts/{user_id}/suspend` | Suspend a user or admin | Owner |
| POST | `/owner/accounts/{user_id}/activate` | Reactivate an account | Owner |
| GET | `/owner/admin-activity` | Per-admin auction activity | Owner |
| GET | `/owner/audit` | Platform audit log (read-only) | Owner |
| GET | `/owner/ai-quotas` | Provider quota status | Owner |
| PATCH | `/owner/ai-quotas/{provider}` | Set a daily request limit | Owner |
| GET | `/owner/email-delivery` | Email delivery status (no addresses) | Owner |
| POST | `/owner/email-delivery/{outbox_id}/retry` | Queue a failed email again (audited) | Owner |
| GET | `/owner/diagnostics/client-ip` | The IP the backend observes for you | Owner |

---

## 🧪 Running Tests

### Backend

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

# Unit tests: no network or database needed (settings never read backend\.env)
python -m pytest

# AI provider routing and fallback only
python -m pytest tests/test_ai_router.py tests/test_ai_fallback_chain.py tests/test_ai_service.py

# Integration tests against a real database (opt-in; skipped otherwise)
python scripts/run_db_tests.py tests/integration
```

> ⚠️ Integration tests write test data. Run them **only against a dedicated test Supabase project**, never production.

The unit tests cover bid cryptography, auction rules, bidding and withdrawal, JWT security, the request guard, image processing, the search parser, the integrity model, AI routing and fallback, OAuth, mail, owner features and the API surface. The integration tests (`tests/integration/`) check RLS and privileges, the audit chain, bid and lifecycle guards, manual closing, search, notifications, the email outbox and worker, roles, account deletion and withdrawal.

### Frontend

```powershell
cd frontend
npm test              # Vitest (unit and component tests)
npx tsc --noEmit      # TypeScript
npm run lint          # ESLint
npm run build         # production build
```

### Most recent local run

| Suite | Result |
|---|---|
| Backend `python -m pytest` (without `RUN_DB_TESTS`) | **481 passed, 273 skipped** (the skipped tests are the database integration tests) |
| Frontend `npm test` | **123 passed** (20 files) |

The backend scripts folder also has end-to-end checks against a running API (`scripts/e2e_*_check.py`), for example `e2e_bidding_check.py` and `e2e_ai_fallback_check.py`. These were not part of the run above.

---

## 🌐 Deployment

| Part | Platform | Configuration |
|---|---|---|
| Frontend | **Vercel**: https://aurelot.vercel.app | Root directory `frontend`, Next.js preset, `npm ci` + `next build`, Node 22.x. Environment: the three `NEXT_PUBLIC_*` variables (inlined at build time) |
| Backend | **Render**: https://aurelot-api.onrender.com | `render.yaml` Blueprint: Python 3.12.6, `rootDir: backend`, `pip install -r requirements.txt`, `uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT --workers 1`, health check `/api/v1/health`, one instance, Singapore region, free plan |
| Database & auth | **Supabase** | PostgreSQL with the migrations above, Supabase Auth (email + Google), Realtime publication for `notifications` and `auction_events` |
| Storage | **Supabase Storage** | Public `auction-images` bucket, written only by the backend |

**Process, at a high level**

1. Back up the database, then apply pending migrations with `python scripts/migrate.py`, run from a machine whose `backend/.env` points at the target database.
2. Deploy the backend on Render from `render.yaml`. Secrets are declared with `sync: false` and entered only in the Render dashboard. The Blueprint sets `autoDeploy: false`, so backend deploys are started manually. `EMAIL_MODE` stays `log` until a sending domain is verified.
3. Deploy the frontend on Vercel with `NEXT_PUBLIC_API_URL` pointing at the Render URL.
4. Set Render's `CORS_ORIGINS` and `APP_PUBLIC_URL` to the Vercel domain, and add `/auth/callback` and `/auth/confirm` for that domain to the Supabase Auth redirect URLs.

**Notes**

- The free Render instance sleeps after inactivity. The lifecycle and email jobs run inside the API process, so they pause while it sleeps and catch up on the next request; the first request can take 30–60 seconds.
- Whether Vercel deploys automatically on every push depends on the Vercel project's Git settings, which are not stored in this repository.
- Interactive API docs are disabled in production (`APP_ENV=production`).

---

## 🗺️ Roadmap

**Implemented**

- [x] Three-tier architecture (Next.js → FastAPI → Supabase) with RLS, grants and database triggers
- [x] Email/password and Google sign-in with User / Admin account types and a single Owner
- [x] Auction management: drafts, scheduling, publish/unpublish, cancel, close now, photos, optimistic locking
- [x] Sealed bidding with browser commitments, AES-256-GCM, revisions, withdrawal and re-submission
- [x] Deterministic reveal engine, verifiable public results and downloadable bid receipts
- [x] Append-only, SHA-256 hash-chained audit log with verification
- [x] AI Listing Studio and AI Analytics Report with the Gemini → GroqCloud → template fallback
- [x] Smart Search with local embeddings, pgvector and full-text fallback
- [x] Bid Integrity Monitor (IsolationForest + rules + relationship graph) with human review
- [x] In-app notifications with Realtime signals and duplicate protection
- [x] Owner Dashboard: traffic, accounts, suspension, AI quotas and usage, audit log, email delivery
- [x] Transactional email pipeline (outbox, preferences, unsubscribe, retries) running in log mode
- [x] Self-service account deletion
- [x] Production deployment on Vercel, Render and Supabase

**Planned / open**

- [ ] Turn on real email delivery: verify a sending domain (SPF, DKIM, DMARC), test in sandbox, then switch `EMAIL_MODE` to `live`
- [ ] Custom SMTP for Supabase Auth emails (the built-in sender is rate-limited)
- [ ] Remove the remaining operator trust in sealed bids. Someone holding both the bid key and database access could decrypt early; threshold or time-lock encryption is noted as future work
- [ ] An always-on backend instance, so lifecycle jobs do not pause while the free Render instance sleeps

---

<div align="center">

Built with Next.js, FastAPI and Supabase. Sealed bids stay sealed until closing.

</div>
