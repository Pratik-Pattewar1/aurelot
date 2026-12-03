"""Live AI fallback check: Gemini -> GroqCloud -> template, plus the free-usage guard.

    python scripts/e2e_ai_fallback_check.py

Makes at most ~3 real provider requests (cache disabled). Gemini failure is forced by
giving it a model id that does not exist (the provider answers 404); GroqCloud failure
by leaving it unconfigured. API keys are never printed.
"""

import asyncio
import io
import os
import random
import sys
from pathlib import Path

from PIL import Image
from pydantic import BaseModel
from sqlalchemy import text

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from app.ai.gemini import AIUnavailable, GeminiService  # noqa: E402
from app.ai.groq import GroqService  # noqa: E402
from app.ai.listing import suggest_listing  # noqa: E402
from app.ai.router import AIRouter  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.session import create_engine, create_session_factory  # noqa: E402
from app.services.image_processing import process_image  # noqa: E402
from e2e_auth_check import check, results  # noqa: E402


class Colour(BaseModel):
    colour: str


def probe_image() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), tuple(random.randrange(256) for _ in range(3))).save(buf, "PNG")
    return process_image(buf.getvalue()).data


async def rows_since(sessions, mark: int) -> list[dict]:
    async with sessions() as s:
        return [dict(r) for r in (await s.execute(text(
            "select provider, model, status, input_tokens, rl_limit_requests from public.ai_usage where id > :m order by id"),
            {"m": mark})).mappings().all()]


async def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    engine = create_engine(settings)
    sessions = create_session_factory(engine)
    async with sessions() as s:
        mark = await s.scalar(text("select coalesce(max(id), 0) from public.ai_usage"))
    try:
        groq = GroqService(settings, sessions)
        check(groq.configured, "GroqCloud configured from GROQ_API_KEY")

        print("\n1. Normal routing (Gemini primary):")
        router = AIRouter(settings, GeminiService(settings, sessions), groq, sessions)
        try:
            r = await router.generate_json(task="e2e.text.v1", schema=Colour, use_cache=False,
                                           prompt="Return JSON with the colour of a ripe banana.")
            check(True, f"answered by {r.model}")
        except AIUnavailable as exc:
            check(False, f"no provider answered ({exc.reason})")

        print("\n2. Gemini fails -> GroqCloud:")
        broken = GeminiService(settings, sessions, chain=("gemini-model-that-does-not-exist",))
        broken.chain = ("gemini-model-that-does-not-exist",)
        router2 = AIRouter(settings, broken, groq, sessions)
        r = await router2.generate_json(task="e2e.vision.v1", schema=Colour, use_cache=False, image=probe_image(),
                                        prompt="Return JSON with the dominant colour of this image.")
        check(r.model == settings.groq_vision_model, f"image task answered by GroqCloud vision model {r.model}")
        new = await rows_since(sessions, mark)
        g = [x for x in new if x["provider"] == "groq" and x["status"] == "ok"]
        check(bool(g) and bool(g[-1]["input_tokens"]) and bool(g[-1]["rl_limit_requests"]),
              f"GroqCloud usage recorded with provider tokens and rate-limit header (RPD {g[-1]['rl_limit_requests'] if g else None})")

        print("\n3. Both unavailable -> template fallback:")
        no_groq = GroqService(settings.model_copy(update={"groq_api_key": None}), sessions)
        router3 = AIRouter(settings, broken, no_groq, sessions)
        s = await suggest_listing(router3, probe_image())
        check(s.source == "template", f"Listing Studio falls back to its template (reason: {s.fallback_reason})")

        print("\n4. Free-usage guard (zero paid usage):")
        capped = settings.model_copy(update={"gemini_daily_request_limit": 1, "groq_daily_request_limit": 1})
        router4 = AIRouter(capped, GeminiService(capped, sessions), GroqService(capped, sessions), sessions)
        async with sessions() as db:
            before = await db.scalar(text("select coalesce(max(id), 0) from public.ai_usage"))
        try:
            await router4.generate_json(task="e2e.capped.v1", schema=Colour, use_cache=False, prompt="Return any colour.")
            check(False, "a capped provider was called")
        except AIUnavailable as exc:
            after = await rows_since(sessions, before)
            check(exc.reason == "budget_limit" and {x["status"] for x in after} == {"budget_blocked"},
                  f"both providers over their limit -> no request sent ({[x['provider'] + ':' + x['status'] for x in after]})")
    finally:
        await engine.dispose()
    passed = sum(bool(ok) for ok, _ in results)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
