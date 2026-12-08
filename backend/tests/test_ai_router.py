"""Provider priority, zero-paid-usage guard, GroqCloud parsing (no network, no DB)."""

import json
import logging

import httpx
import pytest
from pydantic import BaseModel

from app.ai import router as router_mod
from app.ai.gemini import AIResult, AIUnavailable
from app.ai.groq import GroqService, strict_schema
from app.ai.listing import ListingDraftAI
from app.services.analytics import AnalyticsReportAI
from app.core.config import Settings
from app.services import ai_quota

FAKE_KEY = "gsk_test_secret_value_should_never_be_logged"


class Out(BaseModel):
    colour: str


class FakeProvider:
    def __init__(self, result=None, error=None, configured=True):
        self.result, self.error, self.configured, self.calls = result, error, configured, 0
        self.chain, self.breakers = ("m",), None

    async def generate_json(self, **kw):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result

    async def _cache_get(self, *a):
        return None

    async def _cache_put(self, *a):
        return None


def _router(gemini, groq, monkeypatch, blocked=()):
    async def is_blocked(_s, _settings, name):
        return name in blocked

    async def no_alerts(*a):
        return None

    async def no_record(*a):
        return None

    monkeypatch.setattr(ai_quota, "blocked", is_blocked)
    monkeypatch.setattr(ai_quota, "check_alerts", no_alerts)
    monkeypatch.setattr(router_mod.usage, "record", no_record)
    return router_mod.AIRouter(Settings(_env_file=None, database_url="postgresql://u:p@h/d", supabase_url="https://x.supabase.co"),
                               gemini, groq, None)


async def test_gemini_is_primary(monkeypatch):
    gem, groq = FakeProvider(AIResult(Out(colour="red"), "gemini-x", False, 1)), FakeProvider(AIResult(Out(colour="blue"), "g", False, 1))
    r = await _router(gem, groq, monkeypatch).generate_json(task="t", schema=Out, prompt="p")
    assert r.model == "gemini-x" and groq.calls == 0


@pytest.mark.parametrize("reason", ["rate_limited", "quota_exhausted", "upstream_error", "timeout", "circuit_open",
                                    "invalid_response"])
async def test_gemini_failure_falls_back_to_groq(monkeypatch, reason):
    gem, groq = FakeProvider(error=AIUnavailable(reason)), FakeProvider(AIResult(Out(colour="blue"), "qwen", False, 1))
    r = await _router(gem, groq, monkeypatch).generate_json(task="t", schema=Out, prompt="p")
    assert r.model == "qwen" and gem.calls == 1 and groq.calls == 1


async def test_both_failing_raises_for_template_fallback(monkeypatch):
    gem, groq = FakeProvider(error=AIUnavailable("rate_limited")), FakeProvider(error=AIUnavailable("quota_exhausted"))
    with pytest.raises(AIUnavailable) as exc:
        await _router(gem, groq, monkeypatch).generate_json(task="t", schema=Out, prompt="p")
    assert exc.value.reason == "quota_exhausted" and gem.calls == groq.calls == 1   # exactly one pass each


async def test_providers_over_their_free_limit_are_never_called(monkeypatch):
    gem, groq = FakeProvider(AIResult(Out(colour="r"), "g", False, 1)), FakeProvider(AIResult(Out(colour="b"), "q", False, 1))
    with pytest.raises(AIUnavailable) as exc:
        await _router(gem, groq, monkeypatch, blocked=("gemini", "groq")).generate_json(task="t", schema=Out, prompt="p")
    assert exc.value.reason == "budget_limit" and gem.calls == groq.calls == 0


async def test_unconfigured_groq_is_skipped(monkeypatch):
    gem, groq = FakeProvider(error=AIUnavailable("rate_limited")), FakeProvider(configured=False)
    with pytest.raises(AIUnavailable):
        await _router(gem, groq, monkeypatch).generate_json(task="t", schema=Out, prompt="p")
    assert groq.calls == 0


def test_strict_schema_is_closed_and_fully_required():
    s = strict_schema(ListingDraftAI)
    assert "$defs" not in json.dumps(s) and "$ref" not in json.dumps(s)
    assert s["additionalProperties"] is False and set(s["required"]) == set(s["properties"])
    item = s["properties"]["attributes"]["items"]
    assert item["additionalProperties"] is False and set(item["required"]) == set(item["properties"])


@pytest.mark.parametrize("model", [ListingDraftAI, AnalyticsReportAI])
def test_strict_schema_keeps_every_field(model):
    """Regression: stripping the `title` KEYWORD once deleted the listing's `title` FIELD, so Groq
    could never return a valid listing draft."""
    s = strict_schema(model)
    fields = set(model.model_fields)
    assert set(s["properties"]) == fields and set(s["required"]) == fields
    assert "title" not in s and all("title" not in p for p in s["properties"].values())  # metadata still stripped


def test_strict_schema_keeps_the_listing_title_field():
    s = strict_schema(ListingDraftAI)
    assert s["properties"]["title"] == {"type": "string"} and "title" in s["required"]


def test_strict_schema_keeps_fields_named_like_keywords():
    class Tricky(BaseModel):
        title: str
        default: str = "x"
        properties: list[str]

    s = strict_schema(Tricky)
    assert set(s["properties"]) == set(s["required"]) == {"title", "default", "properties"}
    assert "default" not in s["properties"]["default"]  # the default VALUE (keyword) is still stripped


def _groq(handler):
    settings = Settings(_env_file=None, database_url="postgresql://u:p@h/d", supabase_url="https://x.supabase.co", groq_api_key=FAKE_KEY)
    return GroqService(settings, None, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


HDRS = {"x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": "999", "x-ratelimit-reset-requests": "1m26s",
        "x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "7000"}


async def test_groq_success_uses_vision_model_for_images_and_parses(monkeypatch):
    seen = {}

    def handler(req):
        body = json.loads(req.content)
        seen["model"], seen["fmt"] = body["model"], body["response_format"]["type"]
        seen["auth_ok"] = req.headers["authorization"] == f"Bearer {FAKE_KEY}"
        return httpx.Response(200, headers=HDRS, json={"choices": [{"message": {"content": '{"colour":"red"}'}}],
                                                     "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}})
    recorded = []

    async def rec(_s, ev):
        recorded.append(ev)
    monkeypatch.setattr("app.ai.groq.usage.record", rec)
    r = await _groq(handler).generate_json(task="t.v1", schema=Out, prompt="p", image=b"\x00\x01")
    assert r.data.colour == "red" and seen == {"model": "qwen/qwen3.8-27b", "fmt": "json_schema", "auth_ok": True}
    ev = recorded[-1]
    assert (ev.status, ev.input_tokens, ev.output_tokens, ev.rl_limit_requests, ev.rl_remaining_requests) == ("ok", 10, 3, 1000, 999)


async def test_groq_429_with_nothing_left_is_quota_exhausted_and_key_never_logged(monkeypatch, caplog):
    def handler(req):
        return httpx.Response(429, headers={**HDRS, "x-ratelimit-remaining-requests": "0", "retry-after": "30"}, json={"error": {}})

    async def rec(_s, ev):
        pass
    monkeypatch.setattr("app.ai.groq.usage.record", rec)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(AIUnavailable) as exc:
        await _groq(handler).generate_json(task="t", schema=Out, prompt="p")
    assert exc.value.reason == "quota_exhausted"
    assert FAKE_KEY not in caplog.text and FAKE_KEY not in str(exc.value)


@pytest.mark.parametrize("pct, lvl", [(None, "unknown"), (10, "ok"), (70, "warning"), (85, "high"), (95, "critical"), (100, "exhausted")])
def test_quota_levels(pct, lvl):
    assert ai_quota.level(pct) == lvl
