"""Apply the additive migration and prove all pre-existing cell values survived."""

import hashlib
import json
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from db import Database  # noqa: E402

database = Database(ROOT / "database/shop.db")
if not database.path.exists():
    raise SystemExit("Existing shop.db is required; no database was created")
with closing(database.connect()) as connection:
    old_rubles = connection.execute("PRAGMA user_version").fetchone()[0] == 0
    columns = {
        name: [r[1] for r in connection.execute(f"PRAGMA table_info({name})")]
        for name in ["products", "orders", "order_items"]
    }


def snapshot():
    with closing(database.connect()) as connection:
        return {
            name: [
                tuple(r)
                for r in connection.execute(f"SELECT {', '.join(fields)} FROM {name} ORDER BY id")
            ]
            for name, fields in columns.items()
        }


before = snapshot()
database.initialize()
after = snapshot()
if old_rubles:
    for table, field in [("products", "price"), ("orders", "total"), ("order_items", "price")]:
        index = columns[table].index(field)
        before[table] = [
            tuple(value * 100 if i == index else value for i, value in enumerate(row))
            for row in before[table]
        ]
assert before == after, "Original data changed during migration"
result = dict(
    original_values_preserved=True,
    rows={k: len(v) for k, v in after.items()},
    sha256=hashlib.sha256(json.dumps(after, ensure_ascii=False).encode()).hexdigest(),
)
out = ROOT / "artifacts/migration.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
