"""Run local checks or the separate external suite and save actual results."""

import argparse
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument("--external", action="store_true")
args = parser.parse_args()
loader = unittest.TestLoader()
suite = unittest.TestSuite()
folders = ["e2e"] if args.external else ["unit", "integration"]
for folder in folders:
    suite.addTests(loader.discover(str(ROOT / "tests" / folder), top_level_dir=str(ROOT)))
if not args.external:
    suite.addTests(loader.loadTestsFromName("test_product_detail"))
start = time.perf_counter()
result = unittest.TextTestRunner(verbosity=2).run(suite)
report = dict(
    tests=result.testsRun,
    failures=len(result.failures),
    errors=len(result.errors),
    skipped=len(result.skipped),
    duration_s=round(time.perf_counter() - start, 3),
    external=args.external,
    successful=result.wasSuccessful(),
)
out = ROOT / "artifacts" / ("e2e-results.json" if args.external else "local-results.json")
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(report, indent=2), encoding="utf-8")
raise SystemExit(0 if result.wasSuccessful() else 1)
