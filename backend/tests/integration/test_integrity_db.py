"""Integrity Monitor persistence against the REAL database (rolled back)."""

import os

import pytest
from sqlalchemy import text

from app.ai import integrity as core
from app.services import integrity as service
from tests.integration.test_services_db import _user, db  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run"),
]


async def test_synthetic_run_is_stored_without_real_identities(db):
    admin = await _user(db, "admin")
    out = await service.run(db, synthetic=True, admin_id=admin)
    assert out["run"]["synthetic"] and out["run"]["samples"] > 100
    assert out["run"]["metrics"]["roc_auc_anomaly_score"] >= 0.9
    real_refs = await db.scalar(text(
        "select count(*) from public.integrity_flags where run_id=:r and (auction_id is not null or bidder_id is not null)"),
        {"r": out["run"]["id"]})
    assert real_refs == 0 and all("(synthetic)" in f["subject_label"] for f in out["flags"])


async def test_review_is_recorded_and_audited(db):
    admin = await _user(db, "admin")
    out = await service.run(db, synthetic=True, admin_id=admin)
    flag_id = out["flags"][0]["id"]
    await service.review(db, flag_id=flag_id, admin_id=admin,
                         payload=service.FlagReview(review_status="dismissed", resolution_note="Same household."))
    status = await db.scalar(text("select review_status::text from public.integrity_flags where id=:i"), {"i": flag_id})
    audited = await db.scalar(text("select count(*) from public.audit_logs where action='integrity.flag_reviewed' and entity_id=:i"),
                              {"i": str(flag_id)})
    assert status == "dismissed" and audited == 1


async def test_live_run_uses_pseudonyms_for_open_auctions(db):
    admin = await _user(db, "admin")
    out = await service.run(db, synthetic=False, admin_id=admin)
    assert out["run"] is not None and not out["run"]["synthetic"]
    for f in out["flags"]:
        if f["auction_status"] != "closed":
            assert f["subject_label"].startswith("Bidder ")
    for node in out["run"]["graph"].get("nodes", []):
        assert node["id"].startswith("Bidder ")  # graph is always pseudonymous
