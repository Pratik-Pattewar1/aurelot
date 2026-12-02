"""Sealed-bid cryptography (pure, no database)."""

import ast
import base64
import os
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.bid_crypto import (
    BidCipher,
    BidDecryptionError,
    InvalidBidFormat,
    KeyConfigurationError,
    commitments_root,
    compute_commitment,
    generate_key_b64,
    parse_keyring,
    verify_commitment,
)

# Shared cross-language test vector (frontend WebCrypto must produce the same value).
# Computed independently with: printf '%s' "<message>" | sha256sum
VECTOR = {
    "auction_id": "11111111-2222-4333-8444-555555555555",
    "bidder_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "amount": 250050,
    "nonce": "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f",
    "commitment": "29da797758008f2357fd08bb38595b7ece1ea7ad5c663bb49c1318d41736190e",
}
NONCE = "ab" * 32


def cipher(versions=(1,), active=1) -> BidCipher:
    return BidCipher({v: os.urandom(32) for v in versions}, active)


# --- commitments ---------------------------------------------------------------
def test_known_answer_vector():
    c = compute_commitment(VECTOR["auction_id"], VECTOR["bidder_id"], VECTOR["amount"], VECTOR["nonce"])
    assert c == VECTOR["commitment"]


def test_uuid_case_is_canonicalised():
    upper = compute_commitment(VECTOR["auction_id"].upper(), VECTOR["bidder_id"].upper(), VECTOR["amount"], VECTOR["nonce"])
    assert upper == VECTOR["commitment"]


@pytest.mark.parametrize("field, value", [
    ("amount", 250051), ("nonce", "01" * 32), ("auction_id", str(uuid4())), ("bidder_id", str(uuid4())),
])
def test_commitment_binds_every_field(field, value):
    args = {k: VECTOR[k] for k in ("auction_id", "bidder_id", "amount", "nonce")}
    args[field] = value
    assert compute_commitment(args["auction_id"], args["bidder_id"], args["amount"], args["nonce"]) != VECTOR["commitment"]


def test_verify_commitment():
    v = VECTOR
    assert verify_commitment(v["auction_id"], v["bidder_id"], v["amount"], v["nonce"], v["commitment"])
    assert not verify_commitment(v["auction_id"], v["bidder_id"], v["amount"] + 1, v["nonce"], v["commitment"])
    assert not verify_commitment(v["auction_id"], v["bidder_id"], v["amount"], v["nonce"], v["commitment"].upper())
    assert not verify_commitment(v["auction_id"], v["bidder_id"], v["amount"], v["nonce"], "not-hex")


@pytest.mark.parametrize("nonce", ["", "ab" * 31, "AB" * 32, "zz" * 32, "ab" * 33, None, 123])
def test_invalid_nonce_rejected(nonce):
    with pytest.raises(InvalidBidFormat):
        compute_commitment(uuid4(), uuid4(), 100, nonce)  # type: ignore[arg-type]


@pytest.mark.parametrize("amount", [-1, 1.5, "100", True, 10**13, None])
def test_invalid_amount_rejected(amount):
    with pytest.raises(InvalidBidFormat):
        compute_commitment(uuid4(), uuid4(), amount, NONCE)  # type: ignore[arg-type]


def test_root_is_order_independent_and_set_sensitive():
    a, b, c = ("1" * 64, "2" * 64, "3" * 64)
    assert commitments_root([a, b, c]) == commitments_root([c, a, b])
    assert commitments_root([a, b]) != commitments_root([a, b, c])
    assert commitments_root([]) != commitments_root([a])


# --- encryption ----------------------------------------------------------------
def test_encrypt_decrypt_round_trip():
    c, aid, bid = cipher(), uuid4(), uuid4()
    ct, iv, kv = c.encrypt(auction_id=aid, bidder_id=bid, revision=3, amount=123456, nonce_hex=NONCE)
    assert len(iv) == 12 and kv == 1
    assert c.decrypt(auction_id=aid, bidder_id=bid, revision=3, ciphertext=ct, iv=iv, key_version=kv) == (123456, NONCE)


def test_ciphertext_does_not_contain_plaintext():
    c = cipher()
    ct, _, _ = c.encrypt(auction_id=uuid4(), bidder_id=uuid4(), revision=1, amount=987654321, nonce_hex=NONCE)
    assert b"987654321" not in ct and NONCE.encode() not in ct


def test_fresh_iv_every_time():
    c, aid, bid = cipher(), uuid4(), uuid4()
    first = c.encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=5, nonce_hex=NONCE)
    second = c.encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=5, nonce_hex=NONCE)
    assert first[1] != second[1] and first[0] != second[0]


@pytest.mark.parametrize("swap", ["auction", "bidder", "revision"])
def test_ciphertext_cannot_be_moved_to_another_row(swap):
    """AAD binding: copying a ciphertext to another bidder/auction/revision fails."""
    c, aid, bid = cipher(), uuid4(), uuid4()
    ct, iv, kv = c.encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=5, nonce_hex=NONCE)
    target = {"auction_id": aid, "bidder_id": bid, "revision": 1}
    target[{"auction": "auction_id", "bidder": "bidder_id", "revision": "revision"}[swap]] = (
        2 if swap == "revision" else uuid4()
    )
    with pytest.raises(BidDecryptionError):
        c.decrypt(**target, ciphertext=ct, iv=iv, key_version=kv)


def test_tampered_ciphertext_or_iv_fails():
    c, aid, bid = cipher(), uuid4(), uuid4()
    ct, iv, kv = c.encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=5, nonce_hex=NONCE)
    flipped = bytes([ct[0] ^ 1]) + ct[1:]
    with pytest.raises(BidDecryptionError):
        c.decrypt(auction_id=aid, bidder_id=bid, revision=1, ciphertext=flipped, iv=iv, key_version=kv)
    with pytest.raises(BidDecryptionError):
        c.decrypt(auction_id=aid, bidder_id=bid, revision=1, ciphertext=ct, iv=os.urandom(12), key_version=kv)


def test_wrong_key_fails():
    aid, bid = uuid4(), uuid4()
    ct, iv, kv = cipher().encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=5, nonce_hex=NONCE)
    with pytest.raises(BidDecryptionError):
        cipher().decrypt(auction_id=aid, bidder_id=bid, revision=1, ciphertext=ct, iv=iv, key_version=kv)


def test_key_rotation_old_bids_still_decrypt():
    k1, k2 = os.urandom(32), os.urandom(32)
    aid, bid = uuid4(), uuid4()
    old = BidCipher({1: k1}, 1).encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=77, nonce_hex=NONCE)
    rotated = BidCipher({1: k1, 2: k2}, 2)
    assert rotated.decrypt(auction_id=aid, bidder_id=bid, revision=1, ciphertext=old[0], iv=old[1], key_version=1)[0] == 77
    assert rotated.encrypt(auction_id=aid, bidder_id=bid, revision=2, amount=78, nonce_hex=NONCE)[2] == 2


def test_unknown_key_version_fails():
    c, aid, bid = cipher(), uuid4(), uuid4()
    ct, iv, _ = c.encrypt(auction_id=aid, bidder_id=bid, revision=1, amount=5, nonce_hex=NONCE)
    with pytest.raises(BidDecryptionError):
        c.decrypt(auction_id=aid, bidder_id=bid, revision=1, ciphertext=ct, iv=iv, key_version=9)


def test_repr_never_shows_key_material():
    key = os.urandom(32)
    text = repr(BidCipher({1: key}, 1))
    assert base64.b64encode(key).decode() not in text and key.hex() not in text


def test_fingerprint_is_keyed_and_stable():
    c = cipher()
    assert c.fingerprint("203.0.113.7") == c.fingerprint("203.0.113.7")
    assert c.fingerprint("203.0.113.7") != cipher().fingerprint("203.0.113.7")
    assert c.fingerprint(None) is None


# --- keyring parsing -----------------------------------------------------------
def test_parse_keyring():
    k1, k2 = generate_key_b64(), generate_key_b64()
    keys = parse_keyring(f"1:{k1}, 2:{k2}")
    assert set(keys) == {1, 2} and all(len(k) == 32 for k in keys.values())


@pytest.mark.parametrize("raw", [
    "", "nocolon", "x:abc", "1:not_base64!!", f"1:{base64.b64encode(os.urandom(16)).decode()}",
    f"1:{generate_key_b64()},1:{generate_key_b64()}", f"0:{generate_key_b64()}",
])
def test_bad_keyrings_rejected(raw):
    with pytest.raises(KeyConfigurationError):
        parse_keyring(raw)


def test_active_version_must_exist():
    with pytest.raises(KeyConfigurationError):
        BidCipher({1: os.urandom(32)}, 2)


# --- structural guarantee: only the reveal engine decrypts ---------------------
def test_only_reveal_engine_calls_decrypt():
    app_dir = Path(__file__).resolve().parents[1] / "app"
    callers = set()
    for path in app_dir.rglob("*.py"):
        if path.name == "bid_crypto.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "decrypt":
                callers.add(path.relative_to(app_dir).as_posix())
    assert callers <= {"services/bid_reveal.py"}, f"decrypt() used outside the reveal engine: {callers}"
