"""Create the AES-256 bid encryption key and append it to backend/.env.

    python scripts/generate_bid_key.py

* Uses the OS CSPRNG (32 bytes). The key is never printed.
* Refuses to run if BID_ENCRYPTION_KEYS already exists: replacing a key would
  make every sealed bid encrypted with it permanently undecryptable.
  (Rotation = ADD a new version, keep the old one: see docs/architecture.md.)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.bid_crypto import generate_key_b64  # noqa: E402

ENV = Path(__file__).resolve().parents[1] / ".env"


def main() -> int:
    if not ENV.exists():
        print("backend/.env not found. Create it from backend/.env.example first.")
        return 1
    text = ENV.read_text(encoding="utf-8")
    if any(line.strip().startswith("BID_ENCRYPTION_KEYS=") and line.split("=", 1)[1].strip()
           for line in text.splitlines()):
        print("BID_ENCRYPTION_KEYS already set. Not changed (replacing it would destroy existing bids).")
        return 0
    lines = [line for line in text.splitlines() if not line.strip().startswith(("BID_ENCRYPTION_KEYS=", "BID_ACTIVE_KEY_VERSION="))]
    lines += ["", "# Sealed-bid encryption (AES-256-GCM). BACK THIS UP: losing it makes sealed bids unrecoverable.",
              f"BID_ENCRYPTION_KEYS=1:{generate_key_b64()}", "BID_ACTIVE_KEY_VERSION=1"]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Added BID_ENCRYPTION_KEYS (version 1) to backend/.env. Back up this value securely; restart the backend.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
