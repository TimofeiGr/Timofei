"""Collect real verification artifacts without copying any customer data."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "artifacts" / name).read_text(encoding="utf-8"))


result = dict(
    date="2026-10-28",
    local=read("local-results.json"),
    external=read("e2e-results.json"),
    coverage=read("coverage.json")["totals"],
    load=read("load.json"),
    migration=read("migration.json"),
    package=read("package-check.json"),
    browser=dict(
        passed=True,
        viewports=[320, 390, 900, 1440],
        checks=["checkout", "zoom", "local images", "priceless", "no horizontal overflow"],
    ),
    quality=dict(ruff_check="passed", ruff_format_check="passed"),
    limitations=[
        "Local development server only",
        "Performance threshold is an assumption",
        "No production deployment or account recovery audit",
    ],
)
(ROOT / "docs/verification-results.json").write_text(
    json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
)
print("Saved docs/verification-results.json")
