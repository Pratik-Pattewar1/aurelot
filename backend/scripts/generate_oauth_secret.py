"""Create OAUTH_INTENT_SECRET (HMAC key for Google sign-in account-type intents) in backend/.env.

    python scripts/generate_oauth_secret.py

* 32 random bytes from the OS CSPRNG. The value is never printed.
* Does nothing if the variable is already set. Rotating it is harmless: it only invalidates
  Google sign-ins started in the last few minutes (they must click the button again).
"""

import base64
import os
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / ".env"


def main() -> int:
    if not ENV.exists():
        print("backend/.env not found. Create it from backend/.env.example first.")
        return 1
    text = ENV.read_text(encoding="utf-8")
    if any(line.strip().startswith("OAUTH_INTENT_SECRET=") and line.split("=", 1)[1].strip()
           for line in text.splitlines()):
        print("OAUTH_INTENT_SECRET already set. Not changed.")
        return 0
    lines = [line for line in text.splitlines() if not line.strip().startswith("OAUTH_INTENT_SECRET=")]
    lines += ["", "# Google sign-in account-type intent signing key (backend only).",
              f"OAUTH_INTENT_SECRET={base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('=')}"]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Added OAUTH_INTENT_SECRET to backend/.env (value not shown). Restart the backend.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
