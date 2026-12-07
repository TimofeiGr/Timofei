"""Smoke-test the allowlisted runtime archive in the separate clean environment."""

import json
import subprocess
import zipfile
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
with zipfile.ZipFile(ROOT / "dist/shop-app.zip") as archive:
    names = archive.namelist()
    assert not any(
        n.startswith("tests/") or n.endswith(".db") or "local-secret" in n for n in names
    )
    assert not any("alyobuzovr-photo" in n for n in names)
    target = ROOT / "artifacts" / ("package-check-" + uuid4().hex[:8])
    target.mkdir()
    archive.extractall(target)
python = ROOT / "artifacts/clean-env/Scripts/python.exe"
result = subprocess.run(
    [
        str(python),
        "-c",
        'from app import app; c=app.test_client(); r=c.get("/"); '
        "assert r.status_code==200; assert r.get_data(as_text=True).count('class=\"product-card\"')==7; "
        'assert c.get("/products/1").status_code==200; assert c.get("/admin/login").status_code==200; '
        'assert c.get("/admin").status_code==302; print("Clean runtime archive started successfully")',
    ],
    cwd=target,
    capture_output=True,
    text=True,
    encoding="utf-8",
)
print(result.stdout)
if result.returncode:
    print(result.stderr)
    raise SystemExit(result.returncode)
(ROOT / "artifacts/package-check.json").write_text(
    json.dumps(
        dict(
            success=True,
            runtime_files=len(names),
            tests_excluded=True,
            databases_excluded=True,
            clean_environment=True,
        ),
        indent=2,
    ),
    encoding="utf-8",
)
