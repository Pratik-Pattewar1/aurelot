"""Gemini service layer + Listing Studio with a fake client (no network, no quota)."""

import asyncio
import uuid
from datetime import UTC, datetime
from io import BytesIO
from types import SimpleNamespace

import pytest
from google.genai import errors
from PIL import Image

from app.ai.gemini import AIUnavailable, GeminiService
from app.ai.listing import ListingDraftAI, RateLimiter, image_facts, suggest_listing
from app.api.deps import CurrentUser, get_current_user
from app.core.errors import AppError
from tests.conftest import make_settings

GOOD = {
    "is_sellable_item": True, "title": "  Vintage   brass pocket watch  ", "description": "A brass pocket watch.",
    "category": "Watches", "condition": "Used - Good", "tags": ["Watch", "watch", " brass ", ""],
    "attributes": [{"name": "Colour", "value": "brass", "confidence": "high"}],
    "identification_confidence": "medium", "uncertainty_notes": "Maker not visible.",
}
import json as _json  # noqa: E402

GOOD_JSON = _json.dumps(GOOD)


def api_error(cls, code, status, message):
    return cls(code, {"error": {"code": code, "status": status, "message": message}})


class FakeModels:
    def __init__(self, script):
        self.script, self.calls = script, []

    async def generate_content(self, *, model, contents, config):
        self.calls.append(model)
        action = self.script.get(model, GOOD_JSON)
        if isinstance(action, list):
            action = action.pop(0) if action else GOOD_JSON
        if isinstance(action, Exception):
            raise action
        if action == "SLEEP":
            await asyncio.sleep(5)
        return SimpleNamespace(text=action)


def service(script, *, key="test-secret-key-123", timeout=0.2, chain=("m1", "m2", "m3")) -> tuple[GeminiService, FakeModels]:
    models = FakeModels(script)
    settings = make_settings(gemini_api_key=key, gemini_model="", ai_timeout_seconds=timeout)
    svc = GeminiService(settings, None, client=SimpleNamespace(aio=SimpleNamespace(models=models)), chain=chain)
    return svc, models


async def gen(svc):
    return await svc.generate_json(task="t", schema=ListingDraftAI, prompt="p")


async def test_success_uses_first_model():
    svc, models = service({})
    r = await gen(svc)
    assert r.model == "m1" and not r.cached and r.data.category == "Watches" and models.calls == ["m1"]


async def test_503_falls_through_and_breaker_skips_model_next_time():
    svc, models = service({"m1": api_error(errors.ServerError, 503, "UNAVAILABLE", "high demand")})
    assert (await gen(svc)).model == "m2"
    models.calls.clear()
    assert (await gen(svc)).model == "m2"
    assert models.calls == ["m2"]  # m1's breaker is open: no second slow attempt
    assert svc.breakers.snapshot()["m1"] == "open"


async def test_404_disables_retired_model():
    svc, _ = service({"m1": api_error(errors.ClientError, 404, "NOT_FOUND", "model is no longer available")})
    assert (await gen(svc)).model == "m2"
    assert svc.breakers.snapshot()["m1"] == "disabled"


async def test_quota_exhausted_everywhere_raises_with_reason():
    quota = lambda: api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED", "You exceeded your current quota")  # noqa: E731
    svc, _ = service({"m1": quota(), "m2": quota(), "m3": quota()})
    with pytest.raises(AIUnavailable) as exc:
        await gen(svc)
    assert exc.value.reason == "quota_exhausted"
    with pytest.raises(AIUnavailable) as again:  # all breakers open now: no calls at all
        await gen(svc)
    assert again.value.reason == "circuit_open"


async def test_rate_limited_is_distinguished_from_quota():
    svc, _ = service({"m1": api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED", "Too many requests, slow down"),
                      "m2": api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED", "Too many requests"),
                      "m3": api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED", "Too many requests")})
    with pytest.raises(AIUnavailable) as exc:
        await gen(svc)
    assert exc.value.reason == "rate_limited"


async def test_timeout_moves_on():
    svc, _ = service({"m1": "SLEEP"}, timeout=0.05)
    r = await gen(svc)
    assert r.model == "m2"


async def test_invalid_json_moves_on():
    svc, _ = service({"m1": '{"title": 1}', "m2": "not json"})
    assert (await gen(svc)).model == "m3"


async def test_other_4xx_is_not_retried_on_other_models():
    svc, models = service({"m1": api_error(errors.ClientError, 400, "INVALID_ARGUMENT", "bad image")})
    with pytest.raises(AIUnavailable):
        await gen(svc)
    assert models.calls == ["m1"]


async def test_not_configured():
    svc = GeminiService(make_settings(), None)
    assert not svc.configured
    with pytest.raises(AIUnavailable) as exc:
        await gen(svc)
    assert exc.value.reason == "not_configured"


async def test_key_is_scrubbed_from_messages():
    svc, _ = service({})
    assert "test-secret-key-123" not in svc._scrub("error for key test-secret-key-123 here")


async def test_cache_hit_skips_the_model():
    svc, models = service({})
    store = {}

    async def put(key, task, model, data):
        store[key] = (data.model_dump(), model)

    async def get(key, schema):
        return (schema.model_validate(store[key][0]), store[key][1]) if key in store else None

    svc._cache_put, svc._cache_get = put, get
    await gen(svc)
    models.calls.clear()
    r = await gen(svc)
    assert r.cached and models.calls == []


# --- Listing Studio ---------------------------------------------------------------
def webp(colour=(200, 30, 30), size=(400, 300)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, colour).save(buf, "WEBP")
    return buf.getvalue()


def test_image_facts_are_local_and_deterministic():
    f = image_facts(webp())
    assert (f.width, f.height, f.orientation) == (400, 300, "landscape") and f.dominant_colours[0] == "red"


async def test_listing_normalises_ai_output():
    svc, _ = service({})
    s = await suggest_listing(svc, webp())
    assert s.source == "gemini" and s.title == "Vintage brass pocket watch"
    assert s.tags == ["watch", "brass"] and s.category == "Watches" and s.item_condition == "Used - Good"


async def test_listing_falls_back_to_template_when_ai_down():
    svc = GeminiService(make_settings(), None)
    s = await suggest_listing(svc, webp())
    assert s.source == "template" and s.fallback_reason == "not_configured"
    assert s.title == "" and "verify" in s.description.lower() and s.image_facts.dominant_colours


async def test_unknown_condition_becomes_none():
    svc, _ = service({"m1": _json.dumps({**GOOD, "condition": "Unknown"})})
    assert (await suggest_listing(svc, webp())).item_condition is None


def test_ai_schema_rejects_values_outside_allowed_lists():
    with pytest.raises(Exception):
        ListingDraftAI.model_validate({**GOOD, "category": "Weapons"})


def test_rate_limiter():
    rl, user = RateLimiter(limit=2, per_seconds=60), uuid.uuid4()
    rl.check(user)
    rl.check(user)
    with pytest.raises(AppError) as exc:
        rl.check(user)
    assert exc.value.status_code == 429


# --- endpoint authorization --------------------------------------------------------
def _user(role):
    return CurrentUser(id=uuid.uuid4(), email=None, full_name="U", role=role, created_at=datetime.now(UTC))


def test_listing_endpoint_requires_token_before_reading_body(client):
    r = client.post("/api/v1/admin/ai/listing-suggestions", files={"file": ("a.webp", webp(), "image/webp")})
    assert r.status_code == 401


@pytest.mark.parametrize("path, method", [("/api/v1/admin/ai/status", "GET"), ("/api/v1/admin/ai/listing-suggestions", "POST")])
def test_ai_endpoints_forbid_bidders(client, make_token, path, method):
    client.app.dependency_overrides[get_current_user] = lambda: _user("bidder")
    try:
        r = client.request(method, path, headers={"Authorization": f"Bearer {make_token()}"},
                           files={"file": ("a.webp", webp(), "image/webp")} if method == "POST" else None)
    finally:
        client.app.dependency_overrides.clear()
    assert r.status_code == 403


def test_admin_gets_template_when_ai_not_configured(client, make_token):
    client.app.dependency_overrides[get_current_user] = lambda: _user("admin")
    try:
        r = client.post("/api/v1/admin/ai/listing-suggestions", headers={"Authorization": f"Bearer {make_token()}"},
                        files={"file": ("a.webp", webp(), "image/webp")})
    finally:
        client.app.dependency_overrides.clear()
    assert r.status_code == 200 and r.json()["source"] == "template"
