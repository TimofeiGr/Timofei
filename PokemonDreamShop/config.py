"""Environment settings and a persistent local-only random signing key."""

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def settings(overrides=None):
    config = dict(
        SHOP_ENV=os.environ.get("SHOP_ENV", "local"),
        DATABASE_PATH=Path(os.environ.get("DATABASE_PATH", ROOT / "database/shop.db")),
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        MAX_CONTENT_LENGTH=16384,
        WTF_CSRF_TIME_LIMIT=3600,
        ADMIN_USERNAME=os.environ.get("ADMIN_USERNAME", "admin"),
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(32),
    )
    config.update(overrides or {})
    if not config["SECRET_KEY"]:
        if os.environ.get("SHOP_ENV") == "production":
            raise RuntimeError("SECRET_KEY is required in production")
        directory = ROOT / "instance"
        directory.mkdir(exist_ok=True)
        keyfile = directory / "local-secret"
        if not keyfile.exists():
            try:
                with keyfile.open("x", encoding="ascii") as out:
                    out.write(secrets.token_hex(32))
            except FileExistsError:
                pass
        config["SECRET_KEY"] = keyfile.read_text(encoding="ascii").strip()
    return config
