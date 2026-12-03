"""AI provider routing: Gemini (primary) -> GroqCloud (secondary) -> caller's local/template fallback.

* Cache first (one shared cache, any provider's validated answer).
* A provider over its free-usage ceiling is skipped and recorded as `budget_blocked`;
  no request is sent to it.
* Each provider gets at most its own single pass (Gemini: its configured model chain,
  one attempt per model; GroqCloud: one attempt). No retry loops.
* If both are unavailable, AIUnavailable propagates and the calling feature uses its
  deterministic local fallback (unchanged behaviour).
"""

from __future__ import annotations

from app.ai import usage
from app.ai.gemini import AIResult, AIUnavailable, GeminiService, cache_key
from app.ai.groq import GroqService
from app.core.config import Settings
from app.services import ai_quota


class AIRouter:
    def __init__(self, settings: Settings, gemini: GeminiService, groq: GroqService, session_factory):
        self.settings, self.gemini, self.groq, self._sessions = settings, gemini, groq, session_factory

    # Backwards-compatible surface used by /admin/ai/status and dashboards.
    @property
    def configured(self) -> bool:
        return self.gemini.configured or self.groq.configured

    @property
    def chain(self) -> tuple[str, ...]:
        return self.gemini.chain

    @property
    def breakers(self):
        return self.gemini.breakers

    async def generate_json(self, *, task: str, schema, prompt: str, image: bytes | None = None,
                            image_mime: str = "image/webp", temperature: float = 0.2,
                            max_output_tokens: int = 2048, use_cache: bool = True) -> AIResult:
        key = cache_key(task, schema, prompt, image)
        if use_cache and (hit := await self.gemini._cache_get(key, schema)):
            await usage.record(self._sessions, usage.UsageEvent("cache", hit[1], task, "cache_hit", latency_ms=0))
            return AIResult(hit[0], hit[1], True, 0)

        kwargs = dict(task=task, schema=schema, prompt=prompt, image=image, image_mime=image_mime,
                      temperature=temperature, max_output_tokens=max_output_tokens, use_cache=False)
        error: AIUnavailable = AIUnavailable("not_configured")
        for provider in (self.gemini, self.groq):
            name = "gemini" if provider is self.gemini else "groq"
            if not provider.configured:
                continue
            if await ai_quota.blocked(self._sessions, self.settings, name):
                await usage.record(self._sessions, usage.UsageEvent(name, "-", task, "budget_blocked"))
                error = AIUnavailable("budget_limit", f"{name} daily free-usage limit reached")
                continue
            try:
                result = await provider.generate_json(**kwargs)
            except AIUnavailable as exc:
                error = exc
                continue
            finally:
                await ai_quota.check_alerts(self._sessions, self.settings, name)
            if use_cache:
                await self.gemini._cache_put(key, task, result.model, result.data)
            return result
        raise error
