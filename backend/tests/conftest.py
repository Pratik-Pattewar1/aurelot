"""Shared fixtures. Unit tests need no network and no database."""

import time
import uuid
from dataclasses import dataclass
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import SupabaseTokenVerifier
from app.main import create_app

SUPABASE_URL = "https://unit-test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
KID = "test-key-1"


@dataclass
class _SigningKey:
    key: Any


class FakeJWKSClient:
    """Stands in for PyJWKClient: resolves our test public key by `kid`."""

    def __init__(self, public_key: Any, kid: str = KID):
        self._public_key = public_key
        self._kid = kid

    def get_signing_key_from_jwt(self, token: str) -> _SigningKey:
        # Like the real PyJWKClient: parses the whole token (unverified) first,
        # so malformed payloads surface here exactly as they do in production.
        unverified = jwt.api_jwt.decode_complete(token, options={"verify_signature": False})
        if unverified["header"].get("kid") != self._kid:
            raise jwt.PyJWKClientError("Unable to find a signing key that matches")
        return _SigningKey(self._public_key)


@pytest.fixture(scope="session")
def ec_private_key():
    return ec.generate_private_key(ec.SECP256R1())


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "postgresql://user:pass@127.0.0.1:1/unit_test",
        "supabase_url": SUPABASE_URL,
        "app_env": "test",
        "lifecycle_enabled": False,
        "email_worker_enabled": False,
        "embeddings_enabled": False,
        "_env_file": None,  # never read a developer's real backend/.env in unit tests
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def verifier(settings, ec_private_key) -> SupabaseTokenVerifier:
    return SupabaseTokenVerifier(settings, jwks_client=FakeJWKSClient(ec_private_key.public_key()))


@pytest.fixture
def make_token(ec_private_key):
    def _make(
        *,
        sub: str | None = None,
        aud: str = "authenticated",
        iss: str = ISSUER,
        role: str = "authenticated",
        exp_in: int = 3600,
        kid: str = KID,
        **extra: Any,
    ) -> str:
        now = int(time.time())
        claims = {
            "sub": sub or str(uuid.uuid4()),
            "aud": aud,
            "iss": iss,
            "role": role,
            "iat": now,
            "exp": now + exp_in,
            "email": "bidder@example.com",
            **extra,
        }
        return jwt.encode(claims, ec_private_key, algorithm="ES256", headers={"kid": kid})

    return _make


@pytest.fixture
def client(settings, verifier):
    app = create_app(settings=settings, token_verifier=verifier)
    with TestClient(app) as test_client:
        yield test_client
