"""doit task graph for one local release."""

import os
from datetime import datetime
from pathlib import Path

from delivery import build, deploy, verify, write_json

WORK = Path(os.environ["SHOP_CI_RUN"])
DOIT_CONFIG = {"default_tasks": ["production"], "dep_file": str(WORK / "tasks.db"), "verbosity": 2}
STEPS = ["build", "staging", "e2e", "production"]
results = {key: "SKIPPED" for key in STEPS}


def execute(name):
    print("doit |", name, flush=True)
    results[name] = "RUNNING"
    write_json(WORK / "status.json", results)
    try:
        if name == "build":
            build(WORK)
        elif name == "e2e":
            verify(WORK)
        else:
            deploy(name, (WORK / "version").read_text())
    except Exception:
        results[name] = "FAILED"
        raise
    else:
        results[name] = "PASSED"
    finally:
        write_json(WORK / "status.json", results)
        print(datetime.now().isoformat(timespec="seconds"), name, results[name], flush=True)


def task_build():
    return {"actions": [(execute, ["build"])]}


def task_staging():
    return {"task_dep": ["build"], "actions": [(execute, ["staging"])]}


def task_e2e():
    return {"task_dep": ["staging"], "actions": [(execute, ["e2e"])]}


def task_production():
    return {"task_dep": ["e2e"], "actions": [(execute, ["production"])]}
