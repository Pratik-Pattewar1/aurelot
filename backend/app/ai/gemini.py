"""Gemini service layer: structured JSON generation that never takes the app down.

Guarantees:
  * Optional: without GEMINI_API_KEY every call raises AIUnavailable("not_configured")
    and callers fall back to deterministic templates.
  * Ordered model chain with a circuit breaker PER MODEL. A 503/timeout opens that
    model's breaker for a cooldown, so only the first request pays the delay.
    Retired models (404) are disabled for the life of the process.
  * 429 is classified as rate-limited (short cooldown) or quota-exhausted (long).
  * Every response is validated against a Pydantic schema before use.
  * Responses are cached in Postgres (ai_cache) keyed by SHA-256 of the inputs.
  * The API key is never logged; exception text is scrubbed before logging.
  * Callers must never pass bid data. This module is used only for listing
    suggestions and post-closure analytics narratives.
"""

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import usage
from app.core.config import Settings

logger = logging.getLogger("app.ai")
T = TypeVar("T", bound=BaseModel)

DEFAULT_CHAIN = ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


class AIUnavailable(Exception):
    """AI could not produce a validated answer. `reason` is safe to show to admins."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason)
        self.reason = reason  # not_configured | circuit_open | rate_limited | quota_exhausted | timeout | upstream_error | invalid_response
        self.detail = detail


@dataclass
class AIResult[T]:
    data: T
    model: str
    cached: bool
    latency_ms: int


@dataclass
class _Breaker:
    failures: int = 0
    open_until: float = 0.0
    disabled: bool = False

    def available(self, now: float) -> bool:
        return not self.disabled and now >= self.open_until


@dataclass
class BreakerBoard:
    threshold: int
    cooldown: float
    models: dict[str, _Breaker] = field(default_factory=dict)

    def get(self, model: str) -> _Breaker:
        return self.models.setdefault(model, _Breaker())

    def success(self, model: str) -> None:
        b = self.get(model)
        b.failures, b.open_until = 0, 0.0

    def failure(self, model: str, *, cooldown: float | None = None, immediate: bool = False) -> None:
        b = self.get(model)
        b.failures += 1
        if immediate or b.failures >= self.threshold:
            b.open_until = time.monotonic() + (cooldown or self.cooldown)

    def disable(self, model: str) -> None:
        self.get(model).disabled = True

    def snapshot(self) -> dict[str, str]:
        now = time.monotonic()
        return {m: ("disabled" if b.disabled else "open" if not b.available(now) else "closed")
                for m, b in self.models.items()}


def cache_key(task: str, schema: type[BaseModel], prompt: str, image: bytes | None) -> str:
    h = hashlib.sha256()
    for part in (task, schema.__name__, json.dumps(schema.model_json_schema(), sort_keys=True), prompt):
        h.update(part.encode())
        h.update(b"\x00")
    h.update(hashlib.sha256(image or b"").digest())
    return h.hexdigest()


class GeminiService:
    def __init__(self, settings: Settings, session_factory: async_sessionmaker[AsyncSession] | None,
                 client=None, chain: tuple[str, ...] | None = None):
        self._key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
        configured = settings.gemini_model.strip()
        base = chain or DEFAULT_CHAIN
        self.chain = tuple(dict.fromkeys(([configured] if configured else []) + list(base)))
        self._timeout = settings.ai_timeout_seconds
        self._ttl_hours = settings.ai_cache_ttl_hours
        self._sessions = session_factory
        self.breakers = BreakerBoard(settings.ai_breaker_failures, settings.ai_breaker_cooldown_seconds)
        self._client = client
        if self._client is None and self._key:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self._key,
                http_options=types.HttpOptions(
                    timeout=int(self._timeout * 1000),
                    retry_options=types.HttpRetryOptions(attempts=1),  # our chain decides retries
                ),
            )

    @property
    def configured(self) -> bool:
        return self._client is not None

    def _scrub(self, value: object) -> str:
        text_ = str(value)
        return text_.replace(self._key, "<redacted>") if self._key else text_

    # ---------------------------------------------------------------- cache --
    async def _cache_get(self, key: str, schema: type[T]) -> tuple[T, str] | None:
        if self._sessions is None:
            return None
        try:
            async with self._sessions() as s:
                row = (await s.execute(
                    text("select model, response from public.ai_cache where key=:k and expires_at > now()"),
                    {"k": key})).one_or_none()
            if row is None:
                return None
            return schema.model_validate(row[1]), row[0]
        except (ValidationError, Exception):  # a stale/incompatible cache entry is just a miss
            return None

    async def _cache_put(self, key: str, task: str, model: str, data: BaseModel) -> None:
        if self._sessions is None:
            return
        try:
            async with self._sessions() as s:
                await s.execute(text(
                    """insert into public.ai_cache (key, task, model, response, expires_at)
                       values (:k, :t, :m, cast(:r as jsonb), now() + make_interval(hours => :h))
                       on conflict (key) do update set response = excluded.response, model = excluded.model,
                         created_at = now(), expires_at = excluded.expires_at"""),
                    {"k": key, "t": task, "m": model, "r": data.model_dump_json(), "h": self._ttl_hours})
                await s.commit()
        except Exception:
            logger.warning("AI cache write failed (continuing without cache)")

    async def _log(self, ev: "usage.UsageEvent", status: str, started: float, response=None) -> None:
        ev.status = status if status in usage.STATUSES else "upstream_error"
        ev.latency_ms = int((time.perf_counter() - started) * 1000)
        for k, v in usage.from_usage_metadata(getattr(response, "usage_metadata", None)).items():
            setattr(ev, k, v)
        await usage.record(self._sessions, ev)

    # ------------------------------------------------------------- generate --
    async def generate_json(
        self, *, task: str, schema: type[T], prompt: str,
        image: bytes | None = None, image_mime: str = "image/webp",
        temperature: float = 0.2, max_output_tokens: int = 2048, use_cache: bool = True,
    ) -> AIResult[T]:
        key = cache_key(task, schema, prompt, image)
        if use_cache and (hit := await self._cache_get(key, schema)):
            await usage.record(self._sessions, usage.UsageEvent("cache", hit[1], task, "cache_hit", latency_ms=0))
            return AIResult(hit[0], hit[1], True, 0)
        if not self.configured:
            raise AIUnavailable("not_configured")

        from google.genai import errors, types

        contents: list = []
        if image is not None:
            contents.append(types.Part.from_bytes(data=image, mime_type=image_mime))
        contents.append(prompt)
        config = types.GenerateContentConfig(
            response_mime_type="application/json", response_schema=schema,
            temperature=temperature, max_output_tokens=max_output_tokens,
        )

        last = AIUnavailable("circuit_open", "all models are cooling down")
        now = time.monotonic()
        for model in self.chain:
            if not self.breakers.get(model).available(now):
                continue
            started = time.perf_counter()
            response = None
            ev = usage.UsageEvent("gemini", model, task, "ok")
            try:
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(model=model, contents=contents, config=config),
                    timeout=self._timeout + 2,
                )
                raw = response.text or ""
                data = schema.model_validate_json(raw)
            except (asyncio.TimeoutError, TimeoutError):
                self.breakers.failure(model, immediate=True)
                last = AIUnavailable("timeout", f"{model} timed out")
                await self._log(ev, "timeout", started)
                continue
            except errors.APIError as exc:
                code, status = getattr(exc, "code", 0), str(getattr(exc, "status", "") or "")
                message = self._scrub(getattr(exc, "message", "") or "")
                if code == 429:
                    quota = "quota" in message.lower() or "per day" in message.lower() or "exhausted" in message.lower()
                    self.breakers.failure(model, immediate=True,
                                          cooldown=self.breakers.cooldown * (10 if quota else 1))
                    last = AIUnavailable("quota_exhausted" if quota else "rate_limited", f"{model}: {status}")
                    ev.retry_after_s, ev.quota_id = usage.rate_limit_details(exc)
                elif code in (404,) or (code == 400 and "model" in message.lower() and "not" in message.lower()):
                    self.breakers.disable(model)  # retired / unavailable to this key
                    last = AIUnavailable("upstream_error", f"{model} unavailable ({code})")
                elif code >= 500:
                    self.breakers.failure(model, immediate=True)
                    last = AIUnavailable("upstream_error", f"{model}: {code} {status}")
                else:  # other 4xx: our request is at fault; trying other models won't help
                    logger.warning("Gemini rejected the request (%s %s)", code, status)
                    await self._log(ev, "rejected", started)
                    raise AIUnavailable("upstream_error", f"request rejected ({code})") from None
                logger.info("Gemini %s failed: %s", model, last.reason)
                await self._log(ev, last.reason, started)
                continue
            except (ValidationError, ValueError, json.JSONDecodeError):
                self.breakers.failure(model)
                last = AIUnavailable("invalid_response", f"{model} returned invalid JSON")
                await self._log(ev, "invalid_response", started, response)  # tokens were still consumed
                continue
            except Exception as exc:  # network errors etc.
                self.breakers.failure(model, immediate=True)
                last = AIUnavailable("upstream_error", f"{model}: {type(exc).__name__}")
                logger.warning("Gemini call error: %s", self._scrub(type(exc).__name__))
                await self._log(ev, "upstream_error", started)
                continue

            self.breakers.success(model)
            latency = int((time.perf_counter() - started) * 1000)
            await self._log(ev, "ok", started, response)
            if use_cache:
                await self._cache_put(key, task, model, data)
            return AIResult(data, model, False, latency)
        raise last
