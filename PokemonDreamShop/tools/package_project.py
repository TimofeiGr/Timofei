"""Build source and runtime archives from explicit allowlists, excluding all user data."""

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
OUT.mkdir(exist_ok=True)
runtime = [
    "app.py",
    "cart_store.py",
    "config.py",
    "db.py",
    "errors.py",
    "models.py",
    "policy.py",
    "repositories.py",
    "routes.py",
    "security.py",
    "seed.py",
    "services.py",
    "requirements.txt",
    "README.md",
    "database/schema.sql",
]
runtime += [str(p.relative_to(ROOT)) for p in (ROOT / "templates").glob("*.html")]
runtime += [
    str(p.relative_to(ROOT))
    for folder in ["static/css", "static/js"]
    for p in (ROOT / folder).iterdir()
    if p.is_file()
]
runtime += [
    "static/images/" + name
    for name in [
        "shop-avatar.png",
        "pikachu-artwork.jpg",
        "bulbasaur-artwork.jpg",
        "charmander-artwork.jpg",
        "alyobuzovr-dream.png",
        "magic-forest.png",
        "ocean-adventures.png",
        "flower-meadow.png",
        "pokemon-artwork-sources.md",
    ]
]
source = runtime + [
    "requirements-dev.txt",
    "pyproject.toml",
    "CONTRIBUTING.md",
    ".gitignore",
    "test_product_detail.py",
]
source += [
    str(p.relative_to(ROOT))
    for folder in ["docs", "tools", "tests"]
    for p in (ROOT / folder).rglob("*")
    if p.is_file() and "__pycache__" not in p.parts and "node_modules" not in p.parts
]
for name, files in [("shop-app.zip", runtime), ("shop-source.zip", source)]:
    with zipfile.ZipFile(OUT / name, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in sorted(set(files)):
            archive.write(ROOT / item, item)
    print(OUT / name)
