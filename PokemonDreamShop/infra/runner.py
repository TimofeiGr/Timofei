"""Run once, watch the repository, or roll back the local Production."""

import argparse
import json
import msvcrt
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime

from delivery import ROOT, STATE, config, deploy, health, signature


@contextmanager
def lock(name):
    STATE.mkdir(exist_ok=True)
    with (STATE / name).open("a+b") as f:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def once():
    with lock("release.lock"):
        work = STATE / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        work.mkdir(parents=True)
        env = dict(os.environ, SHOP_CI_RUN=str(work), PYTHONIOENCODING="utf-8")
        if "NODE_PATH" not in env:
            env["NODE_PATH"] = str(ROOT / "tests/e2e/node_modules")
        with (work / "pipeline.log").open("wb") as log:
            code = subprocess.call(
                [sys.executable, "-m", "doit", "-f", str(ROOT / "infra/dodo.py")],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
            )
        print(work, code, flush=True)
        return code


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["once", "watch", "rollback", "status"])
    action = p.parse_args().action
    if action == "once":
        sys.exit(once())
    if action == "watch":
        with lock("watch.lock"):
            last = None
            while True:
                current = signature()
                if last != current:
                    time.sleep(1)
                    if signature() != current:
                        continue
                    once()
                    last = current
                time.sleep(4)
    elif action == "rollback":
        with lock("release.lock"):
            old = json.loads((STATE / "production/active.json").read_text())["previous"]
            if not old:
                sys.exit("No previous release")
            deploy("production", old)
    else:
        for name in ["staging", "production"]:
            config(name)
            print(name, health(name))
