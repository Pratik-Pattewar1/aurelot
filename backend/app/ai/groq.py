"""GroqCloud (https://console.groq.com) secondary AI provider. Not xAI "Grok".

OpenAI-compatible Chat Completions with strict JSON-schema output. Models are fixed
by configuration (never upgraded automatically) and were verified against this
account: `qwen/qwen3.8-27b` accepts images + json_schema, `openai/gpt-oss-20b`
handles text + json_schema. One attempt per request (no retry loop); a 429 opens
the circuit for the provider-supplied retry-after. Every attempt is recorded in
ai_usage with provider-reported tokens and rate-limit headers.
"""

from __future__ import annotations

import base64
import copy
import logging
import time

import httpx
from pydantic import BaseModel, ValidationError

from app.ai import usage
from app.ai.gemini import AIResult, AIUnavailable, BreakerBoard
from app.core.config import Settings

logger = logging.getLogger(__name__)
API = "https://api.groq.com/openai/v1/chat/completions"


def strict_schema(model: type[BaseModel]) -> dict:
    """Pydantic JSON schema -> the subset strict json_schema mode accepts:
    refs inlined, every property required, no additional properties, no titles/defaults.

    "title" and "default" are removed only as schema KEYWORDS. Inside a `properties` block the
    keys are field names (e.g. the listing's `title` field) and are always kept."""
    raw = model.model_json_schema()
    defs = raw.pop("$defs", {})

    def walk(node, *, field_names: bool = False):
        if isinstance(node, dict):
            if field_names:  # {field name: field schema}: keep every field
                return {name: walk(schema) for name, schema in node.items()}
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            node = {k: walk(v, field_names=(k == "properties")) for k, v in node.items()
                    if k not in ("title", "default")}
            if node.get("type") == "object" and "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            return node
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(raw)


def _int(v: str | None) -> int | None:
    try:
        return int(v) if v is not None else None
    except ValueError:
        return None


class GroqService:
    provider = "groq"

    def __init__(self, settings: Settings, session_factory, http: httpx.AsyncClient | None = None):
        self._key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else None
        self.text_model = settings.groq_text_model
        self.vision_model = settings.groq_vision_model
        self._timeout = settings.ai_timeout_seconds
        self._sessions = session_factory
        self._http = http
        self.breakers = BreakerBoard(settings.ai_breaker_failures, settings.ai_breaker_cooldown_seconds)

    @property
    def configured(self) -> bool:
        return self._key is not None

    @property
    def chain(self) -> tuple[str, ...]:
        return (self.vision_model, self.text_model)

    def _scrub(self, value: object) -> str:
        s = str(value)
        return s.replace(self._key, "<redacted>") if self._key else s

    async def generate_json(self, *, task: str, schema: type[BaseModel], prompt: str, image: bytes | None = None,
                            image_mime: str = "image/webp", temperature: float = 0.2,
                            max_output_tokens: int = 2048, use_cache: bool = False) -> AIResult:
        if not self.configured:
            raise AIUnavailable("not_configured")
        model = self.vision_model if image is not None else self.text_model
        if not self.breakers.get(model).available(time.monotonic()):
            raise AIUnavailable("circuit_open", f"{model} cooling down")
        content: list | str = prompt
        if image is not None:
            content = [{"type": "text", "text": prompt},
                       {"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{base64.b64encode(image).decode()}"}}]
        body = {
            "model": model, "temperature": temperature, "max_completion_tokens": max_output_tokens,
            "messages": [{"role": "user", "content": content}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": task.replace(".", "_")[:60], "schema": strict_schema(schema), "strict": True}},
        }
        ev = usage.UsageEvent("groq", model, task, "ok")
        started = time.perf_counter()
        response = None
        try:
            client = self._http or httpx.AsyncClient(timeout=self._timeout)
            try:
                response = await client.post(API, json=body, headers={"Authorization": f"Bearer {self._key}"})
            finally:
                if self._http is None:
                    await client.aclose()
        except httpx.TimeoutException:
            self.breakers.failure(model, immediate=True)
            await self._log(ev, "timeout", started)
            raise AIUnavailable("timeout", f"{model} timed out") from None
        except httpx.HTTPError as exc:
            self.breakers.failure(model, immediate=True)
            logger.warning("GroqCloud connection error: %s", self._scrub(type(exc).__name__))
            await self._log(ev, "upstream_error", started)
            raise AIUnavailable("upstream_error", f"{model}: connection error") from None

        h = response.headers
        ev.rl_limit_requests, ev.rl_remaining_requests = _int(h.get("x-ratelimit-limit-requests")), _int(h.get("x-ratelimit-remaining-requests"))
        ev.rl_reset_requests = (h.get("x-ratelimit-reset-requests") or None)
        ev.rl_limit_tokens, ev.rl_remaining_tokens = _int(h.get("x-ratelimit-limit-tokens")), _int(h.get("x-ratelimit-remaining-tokens"))
        code = response.status_code
        if code == 429:
            ev.retry_after_s = _int(h.get("retry-after"))
            quota = (ev.rl_remaining_requests == 0)
            self.breakers.failure(model, immediate=True, cooldown=max(float(ev.retry_after_s or 0), self.breakers.cooldown))
            await self._log(ev, "quota_exhausted" if quota else "rate_limited", started)
            raise AIUnavailable("quota_exhausted" if quota else "rate_limited", f"{model}: 429")
        if code >= 500:
            self.breakers.failure(model, immediate=True)
            await self._log(ev, "upstream_error", started)
            raise AIUnavailable("upstream_error", f"{model}: {code}")
        if code >= 400:
            await self._log(ev, "rejected", started)
            logger.warning("GroqCloud rejected the request (%s)", code)
            raise AIUnavailable("upstream_error", f"request rejected ({code})")
        try:
            data_json = response.json()
            u = data_json.get("usage") or {}
            ev.input_tokens, ev.output_tokens, ev.total_tokens = u.get("prompt_tokens"), u.get("completion_tokens"), u.get("total_tokens")
            details = u.get("completion_tokens_details") or {}
            ev.thinking_tokens = details.get("reasoning_tokens")
            data = schema.model_validate_json(data_json["choices"][0]["message"]["content"] or "")
        except (ValidationError, ValueError, KeyError, IndexError, TypeError):
            self.breakers.failure(model)
            await self._log(ev, "invalid_response", started)
            raise AIUnavailable("invalid_response", f"{model} returned invalid JSON") from None
        self.breakers.success(model)
        latency = await self._log(ev, "ok", started)
        return AIResult(data, model, False, latency)

    async def _log(self, ev: usage.UsageEvent, status: str, started: float) -> int:
        ev.status = status
        ev.latency_ms = int((time.perf_counter() - started) * 1000)
        await usage.record(self._sessions, ev)
        return ev.latency_ms
