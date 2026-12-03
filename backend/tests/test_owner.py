"""Owner role, telemetry normalisation, AI usage parsing and cost estimation (no DB)."""

import uuid
from datetime import UTC, date, datetime
from types import SimpleNamespace

from app.ai import usage
from app.api.deps import CurrentUser
from app.api.routers.telemetry import normalise
from app.services.owner_analytics import next_pacific_midnight


def _user(role):
    return CurrentUser(id=uuid.uuid4(), email=None, full_name="", role=role, created_at=datetime.now(UTC))


def test_owner_is_a_superset_of_admin_but_admin_is_not_owner():
    assert _user("owner").is_admin and _user("owner").is_owner
    assert _user("admin").is_admin and not _user("admin").is_owner
    assert not _user("bidder").is_admin and not _user("bidder").is_owner


def test_owner_endpoints_require_authentication(client):
    assert client.get("/api/v1/owner/overview").status_code == 401


def test_telemetry_rejects_bad_payloads(client):
    assert client.post("/api/v1/telemetry/pageview", json={"path": "/x", "visitor_id": "not-a-uuid"}).status_code == 422


def test_route_normalisation_drops_ids_queries_and_junk():
    aid = uuid.uuid4()
    assert normalise(f"/auctions/{aid}?tab=1#x") == "/auctions/:id"
    assert normalise(f"/admin/auctions/{aid}/edit") == "/admin/auctions/:id/edit"
    assert normalise("/marketplace") == "/marketplace"
    assert normalise("https://evil.example/x") == "/x"           # host is never stored
    assert normalise("/<script>") is None and normalise("/" + "a" * 200) is None


def test_rate_limit_details_are_parsed_from_the_provider_error():
    exc = SimpleNamespace(details={"error": {"details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"},
    ]}})
    assert usage.rate_limit_details(exc) == (37, "GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    assert usage.rate_limit_details(SimpleNamespace(details=None)) == (None, None)


def test_tokens_come_only_from_provider_metadata():
    meta = SimpleNamespace(prompt_token_count=1200, candidates_token_count=300, thoughts_token_count=50, total_token_count=1550)
    assert usage.from_usage_metadata(meta) == {"input_tokens": 1200, "output_tokens": 300,
                                               "thinking_tokens": 50, "total_tokens": 1550}
    assert usage.from_usage_metadata(None) == {}


def test_cost_uses_official_list_prices_and_unknown_models_are_unavailable():
    assert usage.estimate_usd("gemini-3.5-flash-lite", date(2026, 12, 3), 1_000_000, 1_000_000) == 0.30 + 2.50
    assert usage.estimate_usd("gemini-3.8-flash", date(2026, 12, 31), 1_000_000, 0) == 0.75   # introductory
    assert usage.estimate_usd("gemini-3.8-flash", date(2027, 1, 1), 1_000_000, 0) == 1.50     # standard
    assert usage.estimate_usd("gemini-3.1-flash-lite", date(2026, 12, 3), 10, 10) is None


def test_daily_quota_reset_is_next_midnight_pacific():
    reset = next_pacific_midnight(datetime(2026, 12, 3, 9, 0, tzinfo=UTC))     # 01:00 PST
    assert reset == datetime(2026, 12, 4, 8, 0, tzinfo=UTC)                     # 00:00 PST next day
