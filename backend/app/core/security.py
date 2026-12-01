"""Supabase access-token verification.

Supabase projects sign access tokens in one of two ways:

  * Asymmetric signing keys (ES256 / RS256), the current default. Public keys are
    published at  <SUPABASE_URL>/auth/v1/.well-known/jwks.json  and selected by
    the token's `kid` header. No shared secret is needed.
  * Legacy shared secret (HS256). Only accepted if SUPABASE_JWT_SECRET is set.

Hardening:
  * The algorithm allow-list is fixed: a token cannot pick its own algorithm
    outside it, and `none` is always rejected.
  * HS256 is verified ONLY with the configured secret, never with a public key
    (prevents algorithm-confusion attacks).
  * Audience, issuer, expiry, issued-at and subject are all required.

Verification is local and CPU-bound after the JWKS is cached, so the
FastAPI dependency using it is a plain `def` (runs in the threadpool).
"""

from dataclasses import dataclass
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import Settings
from app.core.errors import AuthenticationError, ServiceUnavailableError

ASYMMETRIC_ALGORITHMS = frozenset({"ES256", "RS256"})
SYMMETRIC_ALGORITHMS = frozenset({"HS256"})


@dataclass(frozen=True, slots=True)
class TokenClaims:
    user_id: str
    email: str | None
    session_id: str | None
    raw: dict[str, Any]


class SupabaseTokenVerifier:
    def __init__(self, settings: Settings, jwks_client: PyJWKClient | None = None):
        self._audience = settings.jwt_audience
        self._issuer = settings.jwt_issuer
        self._leeway = settings.jwt_leeway_seconds
        self._hs_secret = (
            settings.supabase_jwt_secret.get_secret_value()
            if settings.supabase_jwt_secret
            else None
        )
        self._jwks = jwks_client or PyJWKClient(
            settings.jwks_url,
            cache_jwk_set=True,
            lifespan=settings.jwks_cache_seconds,
            timeout=5,
        )

    def _resolve_key(self, token: str, algorithm: str) -> Any:
        if algorithm in ASYMMETRIC_ALGORITHMS:
            try:
                return self._jwks.get_signing_key_from_jwt(token).key
            except jwt.PyJWKClientConnectionError as exc:
                raise ServiceUnavailableError(
                    "Unable to reach the authentication key service",
                    code="auth_keys_unavailable",
                ) from exc
            except (jwt.PyJWKClientError, jwt.PyJWKError) as exc:
                raise AuthenticationError("Token signing key is not recognised") from exc

        if algorithm in SYMMETRIC_ALGORITHMS:
            if not self._hs_secret:
                raise AuthenticationError(
                    "Legacy HS256 tokens are not accepted by this server"
                )
            return self._hs_secret

        raise AuthenticationError("Unsupported token algorithm")

    def verify(self, token: str) -> TokenClaims:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise AuthenticationError("Malformed access token") from exc

        algorithm = header.get("alg")
        if not isinstance(algorithm, str):
            raise AuthenticationError("Malformed access token")

        try:
            key = self._resolve_key(token, algorithm)
        except (AuthenticationError, ServiceUnavailableError):
            raise
        except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
            # PyJWKClient parses the (unverified) payload to find the key; a
            # tampered payload can raise JSONDecodeError/UnicodeDecodeError here.
            raise AuthenticationError("Malformed access token") from exc

        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[algorithm],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationError("Access token has expired", code="token_expired") from exc
        except (jwt.PyJWTError, ValueError, TypeError) as exc:
            raise AuthenticationError("Invalid access token") from exc

        if claims.get("role") != "authenticated":
            raise AuthenticationError("Token does not belong to a signed-in user")

        return TokenClaims(
            user_id=str(claims["sub"]),
            email=claims.get("email"),
            session_id=claims.get("session_id"),
            raw=claims,
        )
