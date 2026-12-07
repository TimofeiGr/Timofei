"""Entrypoint for an extracted Windows CPython 3.12 release (python -I -S)."""

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

base = Path(__file__).resolve().parent
sys.path[:0] = [str(base), str(base / "vendor")]
from waitress import serve  # noqa: E402

from app import app  # noqa: E402
from db import Database  # noqa: E402

folder = Path(os.environ["SHOP_STATE"])
release = os.environ["SHOP_RELEASE"]
token = os.environ["SHOP_INSTANCE"]
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
Database(app.config["DATABASE_PATH"]).initialize()


@app.get("/healthz")
def health():
    from contextlib import closing

    with closing(Database(app.config["DATABASE_PATH"]).connect()) as conn:
        conn.execute("SELECT id FROM products LIMIT 1").fetchone()
    return {
        "service": "PokemonDreamShop",
        "release": release,
        "environment": app.config["SHOP_ENV"],
        "instance": token,
    }


def supervise():
    while not (folder / ("stop-" + token)).exists():
        time.sleep(0.2)
    os._exit(0)


def measured(environ, start_response):
    started = time.perf_counter()

    def record(status, headers, exc_info=None):
        logging.info(
            json.dumps(
                {
                    "method": environ["REQUEST_METHOD"],
                    "status": int(status[:3]),
                    "ms": round((time.perf_counter() - started) * 1000, 1),
                }
            )
        )
        return start_response(status, headers, exc_info)

    return app(environ, record)


threading.Thread(target=supervise, daemon=True).start()
serve(measured, host="127.0.0.1", port=int(os.environ["SHOP_PORT"]), threads=6)
