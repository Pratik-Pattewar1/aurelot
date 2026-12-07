"""Step 3 email system, unit level (no database, no network).

Mode guards, unsubscribe tokens, every template (HTML + text) including privacy and
escaping, the Resend adapter against mocked HTTP, the log and sandbox adapters, backoff,
and the HTTP routes' access rules."""

import logging
import re
import uuid
from pathlib import Path

import httpx
import pytest

from app.api.deps import CurrentUser, get_current_user
from app.mail import catalog, modes, providers, render, tokens, worker
from tests.conftest import make_settings

UID = uuid.UUID("11111111-2222-3333-4444-555555555555")
SECRET_AMOUNT = "987654"
KEY = "re_test_SHOULD_NEVER_APPEAR_IN_OUTPUT"
ADDRESS = "someone.private@example.org"

SAMPLE = {
    "bid_submitted": {"auction_id": "a1", "title": "Brass lamp", "revision": 1},
    "bid_resubmitted": {"auction_id": "a1", "title": "Brass lamp", "revision": 3},
    "bid_revised": {"auction_id": "a1", "title": "Brass lamp", "revision": 2},
    "bid_withdrawn": {"auction_id": "a1", "title": "Brass lamp", "revision": 2},
    "result_won": {"auction_id": "a1", "title": "Brass lamp"},
    "result_closed": {"auction_id": "a1", "title": "Brass lamp", "outcome": "winner"},
    "result_reserve_not_met": {"auction_id": "a1", "title": "Brass lamp"},
    "result_not_considered": {"auction_id": "a1", "title": "Brass lamp"},
    "result_withdrawn": {"auction_id": "a1", "title": "Brass lamp"},
    "auction_cancelled": {"auction_id": "a1", "title": "Brass lamp"},
    "closing_reminder": {"auction_id": "a1", "title": "Brass lamp", "end_time": "2026-12-08T16:33:34+00:00", "bid_active": True},
    "admin_live": {"auction_id": "a1", "title": "Brass lamp", "end_time": "2026-12-09T10:00:00Z"},
    "admin_closing": {"auction_id": "a1", "title": "Brass lamp", "end_time": "2026-12-09T10:00:00Z"},
    "admin_results": {"auction_id": "a1", "title": "Brass lamp", "outcome": "no_bids", "total_bids": 0},
    "owner_quota_limit": {"provider": "groq", "threshold": 100, "used": 100, "limit": 100},
    "owner_quota_warning": {"provider": "gemini", "threshold": 85, "used": 85, "limit": 100},
    "owner_milestone": {"metric": "registered_accounts", "threshold": 1000},
}
CATEGORY = {"bid_submitted": "bid_receipts", "bid_resubmitted": "bid_receipts", "bid_revised": "bid_receipts",
            "bid_withdrawn": "bid_receipts", "closing_reminder": "closing_reminders", "admin_live": "admin_lifecycle",
            "admin_closing": "admin_lifecycle", "admin_results": "admin_lifecycle", "owner_quota_warning": "owner_alerts",
            "owner_milestone": "owner_alerts"}


def rendered(template, params=None, category=None):
    return render.render(template, category or CATEGORY.get(template, "essential"),
                         SAMPLE[template] if params is None else params,
                         user_id=UID, app_url="https://app.test", api_url="https://api.test/api/v1", token_secret="s")


# --- mode guards -------------------------------------------------------------------
def test_log_is_the_default_and_always_safe():
    assert make_settings().email_mode == "log"
    assert modes.static_problems(make_settings()) == []


@pytest.mark.parametrize("overrides, fragment", [
    ({"email_mode": "sandbox"}, "needs a provider API key"),
    ({"email_mode": "sandbox", "resend_api_key": KEY}, "needs EMAIL_SANDBOX_ALLOWLIST"),
    ({"email_mode": "live", "resend_api_key": KEY, "email_from": "AURELOT <a@aurelot.example.com>"}, "APP_ENV=production"),
    ({"email_mode": "live", "resend_api_key": KEY, "app_env": "production"}, "real EMAIL_FROM"),
    ({"email_mode": "live", "app_env": "production", "email_from": "A <a@b.example.com>"}, "provider API key"),
    ({"email_mode": "sandbox", "resend_api_key": KEY, "email_sandbox_allowlist": "a@b.c", "email_preview_dir": "x"},
     "only allowed in log mode"),
])
def test_unsafe_modes_are_refused(overrides, fragment):
    problems = modes.static_problems(make_settings(**overrides))
    assert any(fragment in p for p in problems), problems
    assert KEY not in " ".join(problems)


class _FakeSession:
    def __init__(self, marker):
        self.marker = marker

    async def scalar(self, _sql):
        return self.marker


async def test_live_is_refused_on_the_isolated_test_database_even_in_production():
    s = make_settings(email_mode="live", app_env="production", resend_api_key=KEY, email_from="A <a@b.example.com>")
    with pytest.raises(modes.EmailModeError, match="isolated test database"):
        await modes.validate(s, _FakeSession(marker=True))
    config = await modes.validate(s, _FakeSession(marker=False))
    assert config.mode == "live"


# --- unsubscribe tokens ----------------------------------------------------------------
def test_tokens_round_trip_and_reject_tampering():
    token = tokens.make_token("secret", UID, "closing_reminders")
    assert tokens.read_token("secret", token) == (UID, "closing_reminders")
    user, category, sig = token.split(".")
    assert tokens.read_token("other-secret", token) is None
    assert tokens.read_token("secret", f"{user}.bid_receipts.{sig}") is None          # category swapped
    assert tokens.read_token("secret", f"{uuid.uuid4()}.{category}.{sig}") is None     # user swapped
    for junk in ("", "x", "a.b.c", f"{user}.essential.{sig}", "." * 500):
        assert tokens.read_token("secret", junk) is None
    with pytest.raises(ValueError):
        tokens.make_token("secret", UID, "essential")


# --- templates -------------------------------------------------------------------------
def test_every_mapped_template_has_a_builder_and_vice_versa():
    sql = (Path(__file__).resolve().parents[2] / "database" / "migrations" / "022_email_outbox.sql").read_text("utf-8")
    mapped = set(re.findall(r"^\s*\('([a-z_]+)',\s*'[a-z]+\.[a-z_]+',", sql, flags=re.M))
    assert mapped == set(catalog.BUILDERS) == set(SAMPLE)


@pytest.mark.parametrize("template", sorted(SAMPLE))
def test_every_template_renders_html_and_text_with_brand_and_links(template):
    out = rendered(template)
    assert out.subject and "\n" not in out.subject
    assert "AURELOT" in out.html and "AURELOT" in out.text and "#6e1e2b" in out.html
    assert "<!DOCTYPE html>" in out.html and "<table" in out.html
    assert "https://app.test/" in out.html and "https://app.test/" in out.text
    optional = template in CATEGORY
    assert ("List-Unsubscribe" in out.headers) is optional
    assert ("/email/unsubscribe?token=" in out.text) is optional
    if optional:
        assert out.headers["List-Unsubscribe"].startswith("<https://api.test/api/v1/email/unsubscribe?token=")
        assert out.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    else:
        assert "cannot be switched off" in out.text


@pytest.mark.parametrize("template", sorted(SAMPLE))
def test_no_template_can_output_amounts_or_identities_even_from_hostile_params(template):
    hostile = {**SAMPLE[template], "amount": SECRET_AMOUNT, "currency": "INR", "clearing_price": SECRET_AMOUNT,
               "winner_id": str(uuid.uuid4()), "bidder_id": str(uuid.uuid4()), "email": ADDRESS,
               "nonce": "ab" * 32, "full_name": "Other Bidder"}
    out = rendered(template, hostile)
    blob = out.subject + out.html + out.text + " ".join(out.headers.values())
    for secret in (SECRET_AMOUNT, ADDRESS, hostile["winner_id"], hostile["bidder_id"], hostile["nonce"], "Other Bidder", "₹"):
        assert secret not in blob, (template, secret)


def test_winner_email_has_no_amount_and_links_to_the_signed_in_result():
    out = rendered("result_won")
    assert "You won: Brass lamp" == out.subject
    assert "https://app.test/auctions/a1" in out.text and "never contain bid amounts" in out.text


def test_titles_are_escaped_in_html_and_cannot_inject_headers():
    nasty = {"auction_id": "a1", "title": '<script>alert(1)</script>"\r\nBcc: x@y.z'}
    out = rendered("result_won", nasty)
    assert "<script>" not in out.html and "&lt;script&gt;" in out.html
    assert "\r" not in out.subject and "\n" not in out.subject


def test_ids_in_links_are_url_encoded():
    out = rendered("admin_live", {"auction_id": "a/b?c", "title": "T"})
    assert "https://app.test/admin/auctions/a%2Fb%3Fc" in out.text


def test_reminder_and_results_wording():
    assert "8 Dec 2026, 10:03 pm IST" in rendered("closing_reminder").text
    withdrawn = rendered("closing_reminder", {**SAMPLE["closing_reminder"], "bid_active": False})
    assert "Your bid is withdrawn" in withdrawn.text
    assert "closed with no bids. 0 bids considered." in rendered("admin_results").text
    assert "GroqCloud has reached its daily request limit (100/100 requests)" in rendered("owner_quota_limit").text
    assert "1,000 registered accounts" in rendered("owner_milestone").subject


def test_unknown_template_is_rejected():
    with pytest.raises(render.UnknownTemplate):
        rendered("not_a_template", {}, "essential")


# --- providers ---------------------------------------------------------------------------
def message():
    return providers.OutgoingEmail(UID, "result_won", ADDRESS, "You won: T", "<p>h</p>", "t", {"X-Test": "1"})


def resend_with(handler):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return providers.ResendProvider(KEY, "AURELOT <no-reply@aurelot.example.com>", client=client)


async def test_resend_sends_with_auth_and_idempotency_key():
    seen = {}

    def handler(request: httpx.Request):
        seen["auth"] = request.headers["Authorization"]
        seen["idem"] = request.headers["Idempotency-Key"]
        seen["body"] = request.read()
        return httpx.Response(200, json={"id": "msg_123"})

    result = await resend_with(handler).send(message())
    assert result.message_id == "msg_123" and result.provider == "resend"
    assert seen["auth"] == f"Bearer {KEY}" and seen["idem"] == f"aurelot-email-{UID}"
    assert ADDRESS.encode() in seen["body"] and b'"X-Test"' in seen["body"]


@pytest.mark.parametrize("status, kind", [(429, providers.TransientEmailError), (500, providers.TransientEmailError),
                                          (503, providers.TransientEmailError), (409, providers.TransientEmailError),
                                          (400, providers.PermanentEmailError), (401, providers.PermanentEmailError),
                                          (403, providers.PermanentEmailError), (422, providers.PermanentEmailError)])
async def test_resend_errors_are_classified_and_never_echo_secrets(status, kind):
    def handler(_request):
        return httpx.Response(status, json={"message": f"bad key {KEY} for {ADDRESS}"})

    with pytest.raises(kind) as info:
        await resend_with(handler).send(message())
    assert info.value.code == f"http_{status}"
    assert KEY not in str(info.value) and ADDRESS not in str(info.value)


async def test_resend_network_failure_is_transient_without_details():
    def handler(_request):
        raise httpx.ConnectError(f"cannot reach api for {ADDRESS}")

    with pytest.raises(providers.TransientEmailError) as info:
        await resend_with(handler).send(message())
    assert info.value.code == "network" and info.value.__cause__ is None


async def test_log_provider_never_logs_the_address_and_previews_have_none(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="app.mail")
    result = await providers.LogProvider(str(tmp_path)).send(message())
    assert result.provider == "log"
    assert ADDRESS not in caplog.text and str(UID) in caplog.text
    files = list(tmp_path.iterdir())
    assert len(files) == 2 and all(ADDRESS not in f.read_text("utf-8") for f in files)


async def test_sandbox_delivers_only_to_the_allowlist():
    sent = []

    class Inner:
        name = "fake"

        async def send(self, m):
            sent.append(m.to)
            return providers.SendResult("fake", "id1")

    sandbox = providers.SandboxProvider(Inner(), frozenset({"tester@aurelot.example.com"}))
    with pytest.raises(providers.HeldBack):
        await sandbox.send(message())
    allowed = providers.OutgoingEmail(UID, "t", " Tester@AURELOT.example.com ", "s", "h", "t", {})
    assert (await sandbox.send(allowed)).provider == "sandbox:fake" and len(sent) == 1


def test_provider_choice_follows_the_validated_mode():
    s = make_settings(resend_api_key=KEY)
    base = dict(sender="A <a@b.c>", allowlist=frozenset({"a@b.c"}), app_url="x", api_url="y", max_attempts=8, preview_dir=None)
    assert isinstance(providers.build_provider(s, modes.MailConfig(mode="log", **base)), providers.LogProvider)
    assert isinstance(providers.build_provider(s, modes.MailConfig(mode="sandbox", **base)), providers.SandboxProvider)
    assert isinstance(providers.build_provider(s, modes.MailConfig(mode="live", **base)), providers.ResendProvider)


# --- backoff ------------------------------------------------------------------------------
def test_backoff_doubles_and_is_capped():
    secs = [worker.backoff(a, jitter=0).total_seconds() for a in range(1, 12)]
    assert secs[:4] == [30, 60, 120, 240]
    assert max(secs) == 6 * 60 * 60 and secs == sorted(secs)
    assert worker.backoff(3, jitter=0.1).total_seconds() == pytest.approx(132)


# --- routes -------------------------------------------------------------------------------
def as_role(client, role):
    user = CurrentUser(id=uuid.uuid4(), email=None, full_name="T", role=role, created_at=__import__("datetime").datetime.now())
    client.app.dependency_overrides[get_current_user] = lambda: user
    return user


def test_preferences_require_sign_in(client):
    assert client.get("/api/v1/me/email-preferences").status_code == 401
    assert client.patch("/api/v1/me/email-preferences", json={"bid_receipts": False}).status_code == 401


def test_owner_email_delivery_is_owner_only(client):
    assert client.get("/api/v1/owner/email-delivery").status_code == 401
    for role in ("bidder", "admin"):
        as_role(client, role)
        assert client.get("/api/v1/owner/email-delivery").status_code == 403
        assert client.post(f"/api/v1/owner/email-delivery/{uuid.uuid4()}/retry").status_code == 403


def test_preference_body_rejects_unknown_fields(client):
    as_role(client, "bidder")
    assert client.patch("/api/v1/me/email-preferences", json={"essential": False}).status_code == 422


def test_invalid_unsubscribe_tokens_are_rejected_without_a_database(client):
    assert client.get("/api/v1/email/unsubscribe", params={"token": "nope"}).status_code == 404
    assert client.post("/api/v1/email/unsubscribe", params={"token": "nope"}).status_code == 404


def test_unsubscribe_describe_does_not_change_anything(client, monkeypatch):
    from app.services import email_center

    async def boom(*_a, **_k):
        raise AssertionError("GET must never unsubscribe")

    monkeypatch.setattr(email_center, "unsubscribe", boom)
    token = tokens.make_token(None, UID, "bid_receipts")   # unit settings: no secret -> ephemeral key
    response = client.get("/api/v1/email/unsubscribe", params={"token": token})
    assert response.status_code == 200 and response.json() == {"category": "bid_receipts", "label": "Bid receipts"}


def test_browser_preflight_allows_every_new_email_route(client):
    """Regression: the browser blocked a PUT here (CORS allows GET/POST/PATCH/DELETE only)."""
    origin = "http://localhost:3000"
    for method, path in (("PATCH", "/api/v1/me/email-preferences"), ("GET", "/api/v1/me/email-preferences"),
                         ("POST", "/api/v1/email/unsubscribe"), ("GET", "/api/v1/owner/email-delivery"),
                         ("POST", f"/api/v1/owner/email-delivery/{uuid.uuid4()}/retry")):
        r = client.options(path, headers={"Origin": origin, "Access-Control-Request-Method": method,
                                          "Access-Control-Request-Headers": "authorization,content-type"})
        assert r.status_code == 200 and method in r.headers["access-control-allow-methods"], (method, path)


def test_no_route_uses_a_method_the_browser_cors_policy_blocks(client):
    """Regression: PUT routes (email preferences, Owner quota "Save limit") were blocked by the
    browser preflight because CORS allows GET/POST/PATCH/DELETE only. Every API route must use one of those."""
    allowed = {"GET", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS"}
    for route in client.app.routes:
        methods = getattr(route, "methods", None) or set()
        assert methods <= allowed, (route.path, methods)
    r = client.options("/api/v1/owner/ai-quotas/groq", headers={
        "Origin": "http://localhost:3000", "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": "authorization,content-type"})
    assert r.status_code == 200 and "PATCH" in r.headers["access-control-allow-methods"]
    assert client.patch("/api/v1/owner/ai-quotas/groq", json={"daily_request_limit": 10}).status_code == 401
