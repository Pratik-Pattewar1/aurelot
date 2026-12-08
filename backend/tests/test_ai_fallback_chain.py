"""AI Listing Studio end to end through the REAL provider chain: Gemini -> Groq -> template.

Real GeminiService (fake google-genai client), real GroqService (httpx MockTransport), real
AIRouter and the real suggest_listing(). No network, no database, no quota.
"""

import json
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors

from app.ai import router as router_mod
from app.ai.gemini import GeminiService
from app.ai.groq import GroqService
from app.ai.listing import suggest_listing
from app.services import ai_quota
from tests.conftest import make_settings
from tests.test_ai_service import GOOD, GOOD_JSON, FakeModels, api_error, webp

GROQ_KEY = "gsk_test_secret_value_should_never_be_logged"
GROQ_DRAFT = {**GOOD, "title": "Red hatchback car", "category": "Other", "condition": "Unknown"}


class GroqStub:
    """Answers like GroqCloud: honours the response schema it is sent (fields it lists only)."""

    def __init__(self, status=200, content=None):
        self.status, self.content, self.requests = status, content, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        self.requests.append(body)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "stub"}})
        allowed = body["response_format"]["json_schema"]["schema"]["properties"]
        content = self.content if self.content is not None else json.dumps({k: v for k, v in GROQ_DRAFT.items() if k in allowed})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


def chain(monkeypatch, gemini_script: dict, groq: GroqStub, *, gemini_key="test-gemini-key", groq_key=GROQ_KEY):
    async def not_blocked(*_a):
        return False

    async def no_alerts(*_a):
        return None

    monkeypatch.setattr(ai_quota, "blocked", not_blocked)
    monkeypatch.setattr(ai_quota, "check_alerts", no_alerts)
    settings = make_settings(gemini_api_key=gemini_key, groq_api_key=groq_key, gemini_model="", ai_timeout_seconds=0.5)
    models = FakeModels(gemini_script)
    gemini = GeminiService(settings, None, client=SimpleNamespace(aio=SimpleNamespace(models=models)) if gemini_key else None,
                           chain=("m1", "m2", "m3"))
    groq_svc = GroqService(settings, None, http=httpx.AsyncClient(transport=httpx.MockTransport(groq)))
    return router_mod.AIRouter(settings, gemini, groq_svc, None), models


async def test_valid_gemini_answer_is_used_and_groq_is_never_called(monkeypatch):
    groq = GroqStub()
    ai, models = chain(monkeypatch, {}, groq)
    s = await suggest_listing(ai, webp())
    assert (s.source, s.model, s.title) == ("gemini", "m1", "Vintage brass pocket watch")
    assert models.calls == ["m1"] and groq.requests == []


@pytest.mark.parametrize("code, status, message", [
    (400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."),
    (401, "UNAUTHENTICATED", "Request had invalid authentication credentials."),
    (403, "PERMISSION_DENIED", "Requests from this client are blocked."),
])
async def test_gemini_auth_rejection_skips_other_gemini_models_but_still_tries_groq(monkeypatch, code, status, message):
    groq = GroqStub()
    ai, models = chain(monkeypatch, {"m1": api_error(errors.ClientError, code, status, message)}, groq)
    s = await suggest_listing(ai, webp())
    assert models.calls == ["m1"]                      # no wasted requests on m2/m3 with a rejected key
    assert len(groq.requests) == 1                     # ...but the Groq fallback is attempted
    assert s.source != "template" and s.model == "qwen/qwen3.8-27b"
    assert s.title == "Red hatchback car" and s.category == "Other" and s.item_condition is None


async def test_groq_request_schema_requires_the_title_field(monkeypatch):
    groq = GroqStub()
    ai, _ = chain(monkeypatch, {"m1": api_error(errors.ClientError, 403, "PERMISSION_DENIED", "blocked")}, groq)
    await suggest_listing(ai, webp())
    schema = groq.requests[0]["response_format"]["json_schema"]["schema"]
    assert "title" in schema["properties"] and "title" in schema["required"]
    assert groq.requests[0]["model"] == "qwen/qwen3.8-27b"  # the image goes to the vision model


async def test_gemini_unusable_answers_on_every_model_fall_back_to_groq(monkeypatch):
    groq = GroqStub()
    bad = {"m1": "not json", "m2": '{"title": 1}', "m3": json.dumps({k: v for k, v in GOOD.items() if k != "title"})}
    ai, models = chain(monkeypatch, bad, groq)
    s = await suggest_listing(ai, webp())
    assert models.calls == ["m1", "m2", "m3"] and len(groq.requests) == 1
    assert s.model == "qwen/qwen3.8-27b" and s.title == "Red hatchback car"


async def test_gemini_overloaded_on_every_model_falls_back_to_groq(monkeypatch):
    groq = GroqStub()
    busy = {m: api_error(errors.ServerError, 503, "UNAVAILABLE", "high demand") for m in ("m1", "m2", "m3")}
    ai, models = chain(monkeypatch, busy, groq)
    s = await suggest_listing(ai, webp())
    assert models.calls == ["m1", "m2", "m3"] and s.model == "qwen/qwen3.8-27b"


async def test_unconfigured_gemini_goes_straight_to_groq(monkeypatch):
    groq = GroqStub()
    ai, _ = chain(monkeypatch, {}, groq, gemini_key=None)
    s = await suggest_listing(ai, webp())
    assert s.model == "qwen/qwen3.8-27b" and len(groq.requests) == 1


async def test_groq_answer_missing_a_required_field_is_still_rejected(monkeypatch):
    """Validation is not weakened: an incomplete Groq answer still ends in the template."""
    incomplete = json.dumps({k: v for k, v in GROQ_DRAFT.items() if k != "title"})
    ai, _ = chain(monkeypatch, {"m1": api_error(errors.ClientError, 403, "PERMISSION_DENIED", "x")}, GroqStub(content=incomplete))
    s = await suggest_listing(ai, webp())
    assert (s.source, s.fallback_reason, s.title) == ("template", "invalid_response", "")


@pytest.mark.parametrize("groq, reason", [(GroqStub(status=500), "upstream_error"), (GroqStub(status=429), "rate_limited"),
                                          (GroqStub(content="not json"), "invalid_response")])
async def test_both_providers_failing_returns_the_template(monkeypatch, groq, reason):
    ai, models = chain(monkeypatch, {"m1": api_error(errors.ClientError, 400, "INVALID_ARGUMENT", "API key not valid.")}, groq)
    s = await suggest_listing(ai, webp())
    assert models.calls == ["m1"] and len(groq.requests) == 1
    assert (s.source, s.fallback_reason, s.model) == ("template", reason, None)
    assert s.description and s.image_facts.width == 400  # the existing template, unchanged


async def test_neither_provider_configured_returns_the_template(monkeypatch):
    groq = GroqStub()
    ai, _ = chain(monkeypatch, {}, groq, gemini_key=None, groq_key=None)
    s = await suggest_listing(ai, webp())
    assert (s.source, s.fallback_reason) == ("template", "not_configured") and groq.requests == []
