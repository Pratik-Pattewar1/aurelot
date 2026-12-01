"""Supabase JWT verification: accepted and rejected tokens."""

import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives import serialization

from app.core.errors import AuthenticationError
from app.core.security import SupabaseTokenVerifier
from tests.conftest import ISSUER, FakeJWKSClient, make_settings


def test_valid_es256_token_is_accepted(verifier, make_token):
    sub = str(uuid.uuid4())
    claims = verifier.verify(make_token(sub=sub))
    assert claims.user_id == sub
    assert claims.email == "bidder@example.com"


@pytest.mark.parametrize(
    "overrides, reason",
    [
        ({"aud": "some-other-audience"}, "wrong audience"),
        ({"iss": "https://evil.example.com/auth/v1"}, "wrong issuer"),
        ({"exp_in": -3600}, "expired"),
        ({"role": "anon"}, "anon key, not a signed-in user"),
        ({"kid": "unknown-kid"}, "unknown signing key"),
    ],
)
def test_invalid_tokens_are_rejected(verifier, make_token, overrides, reason):
    with pytest.raises(AuthenticationError):
        verifier.verify(make_token(**overrides))


def test_expired_token_has_specific_code(verifier, make_token):
    with pytest.raises(AuthenticationError) as exc:
        verifier.verify(make_token(exp_in=-3600))
    assert exc.value.code == "token_expired"


def test_token_signed_by_different_key_is_rejected(verifier):
    from cryptography.hazmat.primitives.asymmetric import ec

    attacker_key = ec.generate_private_key(ec.SECP256R1())
    now = int(time.time())
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": "authenticated", "iss": ISSUER,
         "role": "authenticated", "iat": now, "exp": now + 600},
        attacker_key, algorithm="ES256", headers={"kid": "test-key-1"},
    )
    with pytest.raises(AuthenticationError):
        verifier.verify(forged)


def test_alg_none_is_rejected(verifier):
    now = int(time.time())
    unsigned = jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": "authenticated", "iss": ISSUER,
         "role": "authenticated", "iat": now, "exp": now + 600},
        key=None, algorithm="none",
    )
    with pytest.raises(AuthenticationError):
        verifier.verify(unsigned)


def test_missing_subject_is_rejected(verifier, ec_private_key):
    now = int(time.time())
    token = jwt.encode(
        {"aud": "authenticated", "iss": ISSUER, "role": "authenticated",
         "iat": now, "exp": now + 600},
        ec_private_key, algorithm="ES256", headers={"kid": "test-key-1"},
    )
    with pytest.raises(AuthenticationError):
        verifier.verify(token)


def _hs256_token(secret: str | bytes) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": "authenticated", "iss": ISSUER,
         "role": "authenticated", "iat": now, "exp": now + 600},
        secret, algorithm="HS256",
    )


def test_hs256_rejected_when_no_legacy_secret_configured(verifier):
    with pytest.raises(AuthenticationError):
        verifier.verify(_hs256_token("x" * 32))


def test_hs256_accepted_with_configured_legacy_secret(ec_private_key):
    secret = "legacy-project-jwt-secret-at-least-32-chars"
    v = SupabaseTokenVerifier(
        make_settings(supabase_jwt_secret=secret),
        jwks_client=FakeJWKSClient(ec_private_key.public_key()),
    )
    assert v.verify(_hs256_token(secret)).user_id


def test_algorithm_confusion_with_public_key_is_rejected(ec_private_key):
    """An attacker signs HS256 using the (public) EC key as the HMAC secret."""
    public_pem = ec_private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    v = SupabaseTokenVerifier(
        make_settings(supabase_jwt_secret="the-real-legacy-secret-value-123456"),
        jwks_client=FakeJWKSClient(ec_private_key.public_key()),
    )
    # PyJWT refuses to sign with a PEM key, so forge the token by hand like an attacker would.
    import base64, hashlib, hmac, json

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    now = int(time.time())
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(json.dumps({
        "sub": str(uuid.uuid4()), "aud": "authenticated", "iss": ISSUER,
        "role": "authenticated", "iat": now, "exp": now + 600,
    }).encode())
    signature = b64(hmac.new(public_pem, f"{header}.{payload}".encode(), hashlib.sha256).digest())
    with pytest.raises(AuthenticationError):
        v.verify(f"{header}.{payload}.{signature}")


def test_tampered_payload_with_invalid_json_is_401_not_500(verifier, make_token):
    """Regression: a payload edited to invalid JSON used to escape as a 500."""
    head, payload, sig = make_token().split(".")
    tampered = payload[:-4] + ("AAAA" if payload[-4:] != "AAAA" else "BBBB")
    with pytest.raises(AuthenticationError):
        verifier.verify(f"{head}.{tampered}.{sig}")


@pytest.mark.parametrize("garbage", ["a.b.c", "eyJhbGciOiJFUzI1NiJ9.!!!.x", "....", "x" * 50])
def test_garbage_tokens_never_raise_unexpected_errors(verifier, garbage):
    with pytest.raises(AuthenticationError):
        verifier.verify(garbage)
