"""Inspect how YOUR Supabase project signs access tokens.

    python scripts/check_auth_config.py

Reads SUPABASE_URL from backend/.env, fetches the public JWKS and reports
whether the project uses asymmetric signing keys (ES256/RS256) or only the
legacy shared secret (HS256). Prints public key metadata only.
"""

import json
import os
import sys
import urllib.request
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))

from app.core.config import get_settings  # noqa: E402


def main() -> int:
    settings = get_settings()
    url = settings.jwks_url
    print(f"JWKS endpoint: {url}")
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:  # noqa: S310 - fixed https URL
            jwks = json.load(resp)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not fetch JWKS: {exc}")
        return 1

    keys = jwks.get("keys", [])
    if not keys:
        print("\nNo public signing keys published -> project uses the LEGACY HS256 secret.")
        if settings.supabase_jwt_secret:
            print("SUPABASE_JWT_SECRET is set: legacy tokens will be verified.")
        else:
            print("Action: either migrate to JWT Signing Keys in the Supabase dashboard\n"
                  "(recommended), or set SUPABASE_JWT_SECRET in backend/.env.")
        return 0

    print(f"\n{len(keys)} public key(s) published -> asymmetric JWT signing keys in use:")
    for k in keys:
        print(f"  kid={k.get('kid')}  alg={k.get('alg')}  kty={k.get('kty')}  crv={k.get('crv', '-')}")
    print("\nThe backend verifies these automatically. SUPABASE_JWT_SECRET is NOT required"
          + (" (it is set, so legacy HS256 tokens are also still accepted)." if settings.supabase_jwt_secret else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
