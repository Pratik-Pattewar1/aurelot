"""Sealed-bid cryptography: commitments and authenticated encryption.

Commitment (computed in the browser, re-verified here):
    C = SHA-256("sbn-bid-v1|<auction_id>|<bidder_id>|<amount>|<nonce_hex>")
    * amount: integer minor units (paise), canonical decimal (no sign, no leading zeros)
    * nonce : 32 random bytes as 64 lowercase hex chars
  Hiding comes from the 256-bit nonce (without it, low-entropy amounts could be
  brute-forced); binding comes from SHA-256 collision resistance. UUIDs are in
  canonical lowercase form and every field has a fixed shape, so the encoding
  is unambiguous.

Encryption at rest:
    AES-256-GCM, fresh 96-bit IV per revision, plaintext = {"a": amount, "n": nonce}
    AAD = "sbn-bid-aad-v1|<auction_id>|<bidder_id>|<revision>|<key_version>"
  The AAD binds a ciphertext to its row: copying it to another bidder, auction
  or revision makes decryption fail (tamper evidence).

Keys come from BID_ENCRYPTION_KEYS ("1:<base64 32 bytes>,2:<...>"). They are
never stored in the database, never logged, never returned by any API.
"""

import base64
import hashlib
import hmac
import json
import os
import re
from collections.abc import Iterable, Mapping
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

COMMITMENT_DOMAIN = "sbn-bid-v1"
ROOT_DOMAIN = "sbn-root-v1"
AAD_DOMAIN = "sbn-bid-aad-v1"
NONCE_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
COMMITMENT_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_AMOUNT = 1_000_000_000_000  # same ceiling as auction prices (₹10 billion in paise)
KEY_BYTES = 32
IV_BYTES = 12


class BidCryptoError(Exception):
    """Base class. Messages never contain amounts, nonces or key material."""


class InvalidBidFormat(BidCryptoError):
    pass


class BidDecryptionError(BidCryptoError):
    pass


class KeyConfigurationError(BidCryptoError):
    pass


# ---------------------------------------------------------------------------
# Commitments
# ---------------------------------------------------------------------------
def _canonical_uuid(value: UUID | str) -> str:
    return str(UUID(str(value)))  # lowercase, hyphenated


def validate_amount(amount: int) -> None:
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0 or amount > MAX_AMOUNT:
        raise InvalidBidFormat("amount must be a non-negative integer number of paise")


def validate_nonce(nonce_hex: str) -> None:
    if not isinstance(nonce_hex, str) or not NONCE_HEX_RE.fullmatch(nonce_hex):
        raise InvalidBidFormat("nonce must be 64 lowercase hex characters (32 random bytes)")


def commitment_message(auction_id: UUID | str, bidder_id: UUID | str, amount: int, nonce_hex: str) -> bytes:
    validate_amount(amount)
    validate_nonce(nonce_hex)
    return f"{COMMITMENT_DOMAIN}|{_canonical_uuid(auction_id)}|{_canonical_uuid(bidder_id)}|{amount}|{nonce_hex}".encode()


def compute_commitment(auction_id: UUID | str, bidder_id: UUID | str, amount: int, nonce_hex: str) -> str:
    return hashlib.sha256(commitment_message(auction_id, bidder_id, amount, nonce_hex)).hexdigest()


def verify_commitment(
    auction_id: UUID | str, bidder_id: UUID | str, amount: int, nonce_hex: str, commitment: str
) -> bool:
    if not isinstance(commitment, str) or not COMMITMENT_RE.fullmatch(commitment):
        return False
    try:
        expected = compute_commitment(auction_id, bidder_id, amount, nonce_hex)
    except InvalidBidFormat:
        return False
    return hmac.compare_digest(expected, commitment)


def commitments_root(commitments: Iterable[str]) -> str:
    """Order-independent fingerprint of the final set of commitments, published
    BEFORE decryption so the set cannot be altered during the reveal."""
    items = sorted(c.strip() for c in commitments)
    return hashlib.sha256(f"{ROOT_DOMAIN}|{len(items)}|{'|'.join(items)}".encode()).hexdigest()


# ---------------------------------------------------------------------------
# Authenticated encryption
# ---------------------------------------------------------------------------
def parse_keyring(raw: str) -> dict[int, bytes]:
    """'1:<b64>,2:<b64>' -> {1: key, 2: key}. Each key must decode to 32 bytes."""
    keys: dict[int, bytes] = {}
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        version_text, sep, encoded = part.partition(":")
        if not sep or not version_text.strip().isdigit():
            raise KeyConfigurationError("BID_ENCRYPTION_KEYS entries must look like '<version>:<base64 key>'")
        version = int(version_text)
        if not 1 <= version <= 32767 or version in keys:
            raise KeyConfigurationError("key versions must be unique integers between 1 and 32767")
        try:
            key = base64.b64decode(encoded.strip(), validate=True)
        except ValueError as exc:
            raise KeyConfigurationError(f"key version {version} is not valid base64") from exc
        if len(key) != KEY_BYTES:
            raise KeyConfigurationError(f"key version {version} must be exactly 32 bytes (AES-256)")
        keys[version] = key
    if not keys:
        raise KeyConfigurationError("BID_ENCRYPTION_KEYS is empty")
    return keys


def generate_key_b64() -> str:
    return base64.b64encode(os.urandom(KEY_BYTES)).decode()


def _aad(auction_id: UUID | str, bidder_id: UUID | str, revision: int, key_version: int) -> bytes:
    return f"{AAD_DOMAIN}|{_canonical_uuid(auction_id)}|{_canonical_uuid(bidder_id)}|{revision}|{key_version}".encode()


class BidCipher:
    def __init__(self, keys: Mapping[int, bytes], active_version: int):
        if active_version not in keys:
            raise KeyConfigurationError("the active bid key version is not present in BID_ENCRYPTION_KEYS")
        self._keys = {v: AESGCM(k) for v, k in keys.items()}
        self._active = active_version
        # Separate key (HKDF-style derivation) for pseudonymising IP / user agent.
        self._fingerprint_key = hmac.new(keys[active_version], b"sbn-fingerprint-v1", hashlib.sha256).digest()

    def __repr__(self) -> str:  # never reveal key material in logs/tracebacks
        return f"BidCipher(active_version={self._active}, versions={sorted(self._keys)})"

    @property
    def active_version(self) -> int:
        return self._active

    def encrypt(
        self, *, auction_id: UUID | str, bidder_id: UUID | str, revision: int, amount: int, nonce_hex: str
    ) -> tuple[bytes, bytes, int]:
        validate_amount(amount)
        validate_nonce(nonce_hex)
        iv = os.urandom(IV_BYTES)
        plaintext = json.dumps({"a": amount, "n": nonce_hex}, separators=(",", ":")).encode()
        ciphertext = self._keys[self._active].encrypt(
            iv, plaintext, _aad(auction_id, bidder_id, revision, self._active)
        )
        return ciphertext, iv, self._active

    def decrypt(
        self, *, auction_id: UUID | str, bidder_id: UUID | str, revision: int,
        ciphertext: bytes, iv: bytes, key_version: int,
    ) -> tuple[int, str]:
        """Only the reveal engine may call this (enforced by tests)."""
        aead = self._keys.get(key_version)
        if aead is None:
            raise BidDecryptionError("unknown bid key version")
        try:
            plaintext = aead.decrypt(bytes(iv), bytes(ciphertext), _aad(auction_id, bidder_id, revision, key_version))
            data = json.loads(plaintext)
            amount, nonce_hex = data["a"], data["n"]
            validate_amount(amount)
            validate_nonce(nonce_hex)
        except (InvalidTag, ValueError, KeyError, TypeError, InvalidBidFormat) as exc:
            raise BidDecryptionError("bid ciphertext failed authentication") from exc
        return amount, nonce_hex

    def fingerprint(self, value: str | None) -> str | None:
        """Keyed hash for IP / user-agent: linkable for fraud analysis, not reversible."""
        if not value:
            return None
        return hmac.new(self._fingerprint_key, value.encode()[:512], hashlib.sha256).hexdigest()
