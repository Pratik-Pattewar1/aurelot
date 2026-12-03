"""Run pytest WITH the live-database integration tests enabled.

    python scripts/run_db_tests.py [pytest args...]

Equivalent to `RUN_DB_TESTS=1 python -m pytest ...` on shells where setting an
inline environment variable is inconvenient (e.g. Windows).
"""

import os
import sys
from pathlib import Path

import pytest

os.chdir(Path(__file__).resolve().parents[1])
os.environ["RUN_DB_TESTS"] = "1"
raise SystemExit(pytest.main(["-q", "-p", "no:warnings", *sys.argv[1:]]))
