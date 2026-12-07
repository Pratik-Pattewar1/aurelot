"""FastAPI application factory.

Run locally:  uvicorn app.main:create_app --factory --reload --port 8000
API docs:     http://localhost:8000/docs
"""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import admin, ai, auctions, auth, bids, email, health, me, owner, search, telemetry
from app.ai.gemini import GeminiService
from app.ai.groq import GroqService
from app.ai.router import AIRouter
from app.services.accounts import AuthAdmin
from app.ai.listing import RateLimiter
from app.ai.search import Embedder
from app.core.bid_crypto import BidCipher, parse_keyring
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.request_guard import RequestGuardMiddleware
from app.core.security import SupabaseTokenVerifier
from app.db.session import create_engine, create_session_factory
from app.mail import modes as mail_modes, providers as mail_providers, worker as mail_worker
from app.services import lifecycle
from app.services.storage import StorageClient

API_PREFIX = "/api/v1"


def build_bid_cipher(settings: Settings) -> BidCipher | None:
    """Fails fast on a malformed keyring rather than starting with broken crypto."""
    if settings.bid_encryption_keys is None:
        return None
    return BidCipher(parse_keyring(settings.bid_encryption_keys.get_secret_value()), settings.bid_active_key_version)


def create_app(
    settings: Settings | None = None,
    token_verifier: SupabaseTokenVerifier | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.getLogger("apscheduler").setLevel(logging.WARNING)  # one line per 10s tick is noise
    logger = logging.getLogger("app.request")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.token_verifier = token_verifier or SupabaseTokenVerifier(settings)
        app.state.storage = StorageClient(settings)
        app.state.bid_cipher = build_bid_cipher(settings)
        app.state.ai = AIRouter(settings, GeminiService(settings, app.state.session_factory),
                                GroqService(settings, app.state.session_factory), app.state.session_factory)
        app.state.auth_admin = AuthAdmin(settings)
        app.state.ai_rate_limiter = RateLimiter(limit=12, per_seconds=60)
        app.state.telemetry_rate_limiter = RateLimiter(  # public endpoint: per client IP
            limit=120, per_seconds=60, message="Too many requests.", code="telemetry_rate_limited")
        app.state.search_rate_limiter = RateLimiter(  # public endpoint: per client IP
            limit=40, per_seconds=60, message="Too many searches. Please wait a minute.", code="search_rate_limited")
        app.state.embedder = Embedder(Path(settings.embeddings_cache_dir), enabled=settings.embeddings_enabled)
        if not app.state.ai.gemini.configured:
            logging.getLogger("app").warning("GEMINI_API_KEY not set: Gemini is skipped")
        if not app.state.ai.groq.configured:
            logging.getLogger("app").warning("GROQ_API_KEY not set: GroqCloud fallback is skipped")
        if app.state.bid_cipher is None:
            logging.getLogger("app").warning("BID_ENCRYPTION_KEYS not set: bidding and reveal are disabled")
        if not app.state.storage.configured:
            logging.getLogger("app").warning("SUPABASE_SECRET_KEY not set: image uploads are disabled")

        # Email: validate the mode BEFORE anything can be sent. An unsafe combination (e.g. live
        # outside production, or live on the isolated test database) stops the app (fail closed).
        async with app.state.session_factory() as mail_session:
            app.state.mail_config = await mail_modes.validate(settings, mail_session)
        app.state.mail_provider = mail_providers.build_provider(settings, app.state.mail_config)
        logging.getLogger("app.mail").info("Email mode: %s", app.state.mail_config.mode)

        scheduler: AsyncIOScheduler | None = None
        if settings.lifecycle_enabled or settings.email_worker_enabled:
            scheduler = AsyncIOScheduler(timezone="UTC")
        if settings.email_worker_enabled:
            scheduler.add_job(
                mail_worker.scheduled_job, "interval", seconds=settings.email_worker_interval_seconds,
                args=[app.state.session_factory, app.state.mail_provider, app.state.mail_config,
                      settings.email_token_secret.get_secret_value() if settings.email_token_secret else None,
                      settings.email_batch_size],
                id="email-worker", max_instances=1, coalesce=True,
            )
        if settings.lifecycle_enabled:
            scheduler.add_job(
                lifecycle.scheduled_job, "interval", seconds=settings.lifecycle_interval_seconds,
                args=[app.state.session_factory, app.state.bid_cipher, app.state.embedder,
                      timedelta(hours=settings.closing_reminder_hours) if settings.closing_reminder_hours > 0 else None],
                id="auction-lifecycle",
                max_instances=1, coalesce=True, next_run_time=datetime.now(UTC),
            )
        if scheduler:
            scheduler.start()
        try:
            yield
        finally:
            if scheduler:
                scheduler.shutdown(wait=False)
            await app.state.storage.aclose()
            await engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
    )
    app.state.settings = settings

    # Added before CORS so CORS (outer) still decorates the guard's 401/413 responses.
    app.add_middleware(RequestGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # auth uses bearer tokens, not cookies
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        # Logs method/path/status/latency only. Never bodies or headers
        # (they can contain tokens or, later, bid data).
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s (%.1f ms) rid=%s",
            request.method, request.url.path, response.status_code, elapsed_ms, request_id,
        )
        return response

    register_exception_handlers(app)

    for router in (health.router, auth.router, me.router, auctions.router, bids.router, admin.router, ai.router, search.router,
                   owner.router, telemetry.router, email.router):
        app.include_router(router, prefix=API_PREFIX)

    return app

