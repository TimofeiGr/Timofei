"""Local release storage, reproducible packages and verified deployment."""

import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
import zipfile
from contextlib import closing
from importlib import metadata
from pathlib import Path
from urllib.request import urlopen

from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
STATE = Path(os.environ["LOCALAPPDATA"]) / "PokemonDreamShopDelivery"
PORTS = {"staging": 5161, "production": 5162}
PY = sys.executable


def inputs():
    files = list(ROOT.glob("*.py"))
    for pattern in (
        "requirements*.txt",
        "pyproject.toml",
        ".gitignore",
        "README.md",
        "CONTRIBUTING.md",
        "database/schema.sql",
        "templates/*.html",
        "static/css/*",
        "static/js/*",
        "static/images/*",
        "tools/*.py",
        "tests/**/*.py",
        "tests/e2e/*.cjs",
        "tests/e2e/package.json",
        "infra/*.py",
        "infra/requirements.txt",
    ):
        files.extend(ROOT.glob(pattern))
    return sorted(
        p
        for p in set(files)
        if p.is_file() and p.name not in {"alyobuzovr-photo.png", "dream-guardian.png"}
    )


def signature():
    h = hashlib.sha256()
    for p in inputs():
        h.update(p.relative_to(ROOT).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def write_json(path, obj):
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex)
    tmp.write_text(json.dumps(obj, indent=2), encoding="utf8")
    tmp.replace(path)


def config(name):
    folder = STATE / name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "config.json"
    if not path.exists():
        write_json(
            path,
            dict(
                SHOP_PORT=str(PORTS[name]),
                SHOP_ENV="e2e" if name == "staging" else name,
                DATABASE_PATH=str(folder / "shop.db"),
                SECRET_KEY=secrets.token_hex(32),
                ADMIN_USERNAME="admin",
                ADMIN_PASSWORD_HASH=os.environ.get("ADMIN_PASSWORD_HASH")
                or generate_password_hash(secrets.token_urlsafe(32)),
            ),
        )
    values = json.loads(path.read_text(encoding="utf8"))
    if "ADMIN_PASSWORD" in values:
        values["ADMIN_PASSWORD_HASH"] = generate_password_hash(values.pop("ADMIN_PASSWORD"))
        write_json(path, values)
    return values


def run(*args, cwd, env=None):
    subprocess.run(list(args), cwd=cwd, env=env, check=True)


def build(work):
    src = work / "src"
    before = signature()
    for p in inputs():
        dest = src / p.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    if signature() != before:
        raise RuntimeError("Source changed during snapshot")
    for args in [("ruff", "check", "."), ("ruff", "format", "--check", ".")]:
        run(PY, "-m", *args, cwd=src)
    run(PY, "tools/package_project.py", cwd=src)
    run(PY, "tools/run_checks.py", cwd=src)
    pkg = work / "release.zip"
    entries = {}
    with zipfile.ZipFile(src / "dist/shop-app.zip") as archive:
        for item in archive.namelist():
            entries[item] = archive.read(item)
    entries["serve.py"] = (src / "infra/serve.py").read_bytes()
    for spec in [*(src / "requirements.txt").read_text().splitlines(), "waitress==3.0.2"]:
        name, version = spec.strip().split("==")
        dist = metadata.distribution(name)
        if dist.version != version:
            raise RuntimeError("Dependency version mismatch: " + name)
        for item in dist.files:
            if ".." in item.parts or item.suffix == ".pyc" or item.is_absolute():
                continue
            entries["vendor/" + item.as_posix()] = dist.locate_file(item).read_bytes()
    with zipfile.ZipFile(pkg, "w") as archive:
        for name, data in sorted(entries.items()):
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    tag = hashlib.sha256(pkg.read_bytes()).hexdigest()
    release = STATE / "releases" / tag
    if not release.exists():
        tmp = work / "unpacked"
        with zipfile.ZipFile(pkg) as archive:
            archive.extractall(tmp)
        release.parent.mkdir(exist_ok=True)
        tmp.rename(release)
    (work / "version").write_text(tag)
    print("SHA256", tag, flush=True)


def health(name):
    with urlopen("http://127.0.0.1:" + config(name)["SHOP_PORT"] + "/healthz", timeout=2) as r:
        return json.load(r)


def stop(name):
    folder = STATE / name
    state = folder / "running.json"
    if not state.exists():
        return
    instance = json.loads(state.read_text())["instance"]
    (folder / ("stop-" + instance)).touch()
    for _ in range(60):
        try:
            if health(name)["instance"] != instance:
                raise RuntimeError("unexpected listener")
        except OSError:
            return
        time.sleep(0.2)
    raise RuntimeError("Service did not stop")


def launch(name, tag):
    folder = STATE / name
    root = STATE / "releases" / tag
    token = uuid.uuid4().hex
    env = dict(
        os.environ, **config(name), SHOP_INSTANCE=token, SHOP_RELEASE=tag, SHOP_STATE=str(folder)
    )
    with (folder / "service.log").open("ab") as log:
        proc = subprocess.Popen(
            [sys._base_executable, "-I", "-S", str(root / "serve.py")],
            cwd=root,
            env=env,
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("Service exited; see service.log")
            try:
                info = health(name)
                if info["instance"] == token and info["release"] == tag:
                    write_json(folder / "running.json", info)
                    return
            except OSError:
                pass
            time.sleep(0.2)
        raise RuntimeError("Startup timeout")
    except Exception:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
        raise


def deploy(name, tag):
    settings = config(name)
    folder = STATE / name
    active = folder / "active.json"
    old = json.loads(active.read_text()) if active.exists() else {}
    stop(name)
    db = Path(settings["DATABASE_PATH"])
    backup = folder / ("before-" + uuid.uuid4().hex + ".db")
    if db.exists():
        with closing(sqlite3.connect(db)) as src, closing(sqlite3.connect(backup)) as dst:
            src.backup(dst)
    try:
        launch(name, tag)
    except Exception:
        if backup.exists():
            shutil.copyfile(backup, db)
        if old:
            launch(name, old["current"])
        raise
    previous = old.get("current") if old.get("current") != tag else old.get("previous")
    write_json(active, dict(current=tag, previous=previous))
    print(name, tag, "healthy", flush=True)


def verify(work):
    tag = (work / "version").read_text()
    if health("staging")["release"] != tag:
        raise RuntimeError("Wrong staging version")
    src = work / "src"
    url = "http://127.0.0.1:" + config("staging")["SHOP_PORT"]
    env = dict(os.environ, E2E_BASE_URL=url, SHOP_CI_RELEASE=tag)
    run(PY, "tools/run_checks.py", "--external", cwd=src, env=env)
    run(PY, "tools/load_check.py", "--base-url", url, cwd=src, env=env)
    run("node", "tests/e2e/browser_smoke.cjs", cwd=src, env=env)
