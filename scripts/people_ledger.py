#!/usr/bin/env python3
"""Read and publish content-addressed ledger snapshots in private R2."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MANIFEST = DATA / "ledger.json"
LEDGER = DATA / "people_master.db"
VAULT_ROOT = Path("/Volumes/My Passport for Mac/LETS_DATA_VAULT")
WRANGLER = ["npx", "--yes", "wrangler@4.170.0"]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(path):
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        result = db.execute("PRAGMA quick_check").fetchone()
        if result != ("ok",):
            raise ValueError("SQLite integrity check failed")
        return db.execute("SELECT count(*) FROM people").fetchone()[0]


def transfer(verb, key, path):
    bucket = os.environ.get("PEOPLE_LEDGER_BUCKET", "lets-people-ledger")
    subprocess.run([*WRANGLER, "r2", "object", verb, f"{bucket}/{key}", "--remote", "--file", str(path)], check=True)


def replace_file(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            with source.open("rb") as original:
                shutil.copyfileobj(original, stream)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def get_manifest():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not re.fullmatch(r"[a-f0-9]{64}", manifest["sha256"]):
        raise ValueError("Invalid ledger digest")
    return manifest


def restore(destination, staging_root):
    manifest = get_manifest()
    with tempfile.TemporaryDirectory(dir=staging_root) as directory:
        temporary = Path(directory) / "people_master.db"
        transfer("get", f"ledger/{manifest['sha256']}.db", temporary)
        if (temporary.stat().st_size != manifest["bytes"] or digest(temporary) != manifest["sha256"]
                or inspect(temporary) != manifest["records"]):
            raise ValueError("The R2 ledger does not match its manifest")
        replace_file(temporary, destination)
    print(f"Verified ledger restored: {manifest['records']:,} records")


def publish():
    records = inspect(LEDGER)
    if not records:
        raise ValueError("Cannot publish an empty ledger")
    sha = digest(LEDGER)
    key = f"ledger/{sha}.db"
    transfer("put", key, LEDGER)
    with tempfile.TemporaryDirectory() as directory:
        downloaded = Path(directory) / "ledger.db"
        transfer("get", key, downloaded)
        if digest(downloaded) != sha:
            raise ValueError("Uploaded ledger failed digest verification")
    raw = DATA / "raw" / "wikipedia_south_korean_politicians.json"
    if raw.is_file():
        transfer("put", f"evidence/{digest(raw)}.json", raw)
    MANIFEST.write_text(json.dumps({"sha256": sha, "bytes": LEDGER.stat().st_size, "records": records}, indent=2) + "\n",
                        encoding="utf-8")
    print(f"Verified ledger snapshot: {records:,} records")


def mirror():
    if not VAULT_ROOT.is_dir():
        raise SystemExit(f"External vault is unavailable: {VAULT_ROOT}")
    staging = VAULT_ROOT / "backups"
    staging.mkdir(exist_ok=True)
    destination = VAULT_ROOT / "services" / "people" / "data" / LEDGER.name
    serve = VAULT_ROOT / "manifests" / "people-ledger.json"
    restore(destination, staging)
    replace_file(MANIFEST, serve)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("restore", "publish", "mirror"))
    action = parser.parse_args().action
    if action == "mirror":
        mirror()
    elif action == "publish":
        publish()
    else:
        restore(LEDGER, None)


if __name__ == "__main__":
    main()
