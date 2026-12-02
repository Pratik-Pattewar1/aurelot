"""Bid Integrity Monitor: model quality on labelled synthetic data, rules, privacy, auth."""

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.ai import integrity as core
from app.api.deps import CurrentUser, get_current_user
from app.services import integrity as service


@pytest.fixture(scope="module")
def synthetic_run():
    events, auctions, created, labels = core.synthetic_dataset()
    samples = core.build_samples(events, auctions, created)
    info = core.score(samples)
    return events, samples, info, core.evaluate(samples, labels)


def test_model_quality_on_labelled_synthetic_data(synthetic_run):
    _, _, info, m = synthetic_run
    assert info["ml_used"]
    assert m["roc_auc_anomaly_score"] >= 0.9
    assert m["precision_high"] >= 0.8 and m["recall_flagged"] >= 0.9


def test_legitimate_last_minute_bidder_is_not_marked_high(synthetic_run):
    assert synthetic_run[3]["legitimate_sniper_marked_high"] == 0


def test_shill_ring_appears_as_a_relationship_cluster(synthetic_run):
    events, samples, _, _ = synthetic_run
    graph = core.relationship_graph(events, samples, lambda b: b)
    assert sorted(graph["clusters"][0]) == ["syn-shill-0", "syn-shill-1", "syn-shill-2"]


def test_every_indicator_is_explained_with_a_benign_alternative(synthetic_run):
    indicators = [i for s in synthetic_run[1] for i in s.indicators]
    assert indicators and all(i["explanation"] and i["benign_explanation"] for i in indicators)


def test_small_data_uses_rules_only_and_says_so():
    events = [core.Event("a1", f"b{i}", 1000.0 + i, f"ip{i}", f"ua{i}") for i in range(3)]
    samples = core.build_samples(events, {"a1": core.AuctionWindow(0, 5000)}, {})
    info = core.score(samples)
    assert not info["ml_used"] and "too few" in info["note"]


def test_shared_device_is_detected():
    events = [core.Event("a1", "x", 100, "ip", "ua"), core.Event("a1", "y", 200, "ip", "ua")]
    samples = core.build_samples(events, {"a1": core.AuctionWindow(0, 5000)}, {})
    core.score(samples)
    assert all(any(i["code"] == "shared_device" for i in s.indicators) for s in samples)


def test_pseudonyms_are_stable_and_do_not_reveal_ids():
    uid = str(uuid.uuid4())
    assert core.pseudonym(uid) == core.pseudonym(uid) and uid[:6] not in core.pseudonym(uid)


def test_monitor_never_reads_confidential_bid_columns():
    """Static guarantee: the monitor's SQL/code never touches amounts, ciphertexts or commitments."""
    root = Path(__file__).resolve().parents[1] / "app"
    forbidden = re.compile(r"ciphertext|revealed_amount|revealed_nonce|commitment|public\.bids\b|\biv\b")
    for path in (root / "services" / "integrity.py", root / "ai" / "integrity.py"):
        code = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.strip().startswith("#"))
        code = re.sub(r'"""[\s\S]*?"""', "", code)  # docstrings may DESCRIBE the rule
        assert not forbidden.search(code), f"{path.name} references confidential bid data"
    assert "commitment" not in service.LIVE_EVENTS_SQL


def _user(role):
    return CurrentUser(id=uuid.uuid4(), email=None, full_name="U", role=role, created_at=datetime.now(UTC))


@pytest.mark.parametrize("method, path", [
    ("POST", "/api/v1/admin/ai/integrity/runs"), ("GET", "/api/v1/admin/ai/integrity/latest"),
    ("PATCH", f"/api/v1/admin/ai/integrity/flags/{uuid.uuid4()}"),
])
def test_integrity_endpoints_are_admin_only(client, method, path):
    assert client.request(method, path, json={"synthetic": True, "review_status": "open"}).status_code == 401
    client.app.dependency_overrides[get_current_user] = lambda: _user("bidder")
    try:
        r = client.request(method, path, json={"synthetic": True, "review_status": "open"})
    finally:
        client.app.dependency_overrides.clear()
    assert r.status_code == 403


def test_no_ai_module_touches_confidential_bid_data():
    """AI must never see unrevealed bids: no AI module may reference bid storage or decryption."""
    ai_dir = Path(__file__).resolve().parents[1] / "app" / "ai"
    forbidden = re.compile(r"ciphertext|revealed_amount|revealed_nonce|commitment|public\.bids\b|\.decrypt\(|bid_crypto")
    for path in ai_dir.rglob("*.py"):
        code = re.sub(r'"""[\s\S]*?"""', "", path.read_text(encoding="utf-8"))
        code = "\n".join(l for l in code.splitlines() if not l.strip().startswith("#"))
        assert not forbidden.search(code), f"app/ai/{path.name} references confidential bid data"
