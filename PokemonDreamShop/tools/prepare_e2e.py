"""Create a NEW reproducible fixture database, never reset a running database."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from db import Database  # noqa: E402

if len(sys.argv) != 2:
    raise SystemExit("Usage: python tools/prepare_e2e.py artifacts/e2e-run-NEW.db")
target = Path(sys.argv[1]).resolve()
safe_root = (ROOT / "artifacts").resolve()
if not target.is_relative_to(safe_root) or target.suffix != ".db":
    raise SystemExit("Fixture path must be a .db inside artifacts/")
if target.exists():
    raise SystemExit("File exists: use a new filename. No database was deleted.")
Database(target).initialize()
print(target)
