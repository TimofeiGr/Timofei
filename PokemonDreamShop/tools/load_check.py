"""Small external read-load probe; thresholds are assumptions, not approved NFRs."""

import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

parser = argparse.ArgumentParser()
parser.add_argument("--base-url", required=True)
parser.add_argument("--output", default="artifacts/load.json")
parser.add_argument("--users", type=int, default=5)
parser.add_argument("--requests", type=int, default=100)
args = parser.parse_args()
results = []
for route in ["/", "/products/1"]:

    def request(_):
        started = time.perf_counter()
        try:
            with urlopen(args.base_url.rstrip("/") + route, timeout=10) as response:
                response.read()
                ok = response.status == 200
        except Exception:
            ok = False
        return ok, (time.perf_counter() - started) * 1000

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.users) as pool:
        samples = list(pool.map(request, range(args.requests)))
    timings = sorted(x[1] for x in samples)
    results.append(
        dict(
            route=route,
            requests=args.requests,
            concurrent=args.users,
            failures=sum(not x[0] for x in samples),
            mean_ms=round(statistics.mean(timings), 2),
            p95_ms=round(timings[int(0.95 * (len(timings) - 1))], 2),
            elapsed_s=round(time.perf_counter() - start, 2),
        )
    )
target = Path(args.output)
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(json.dumps(results, indent=2))
raise SystemExit(0 if all(r["failures"] == 0 and r["p95_ms"] <= 2000 for r in results) else 1)
