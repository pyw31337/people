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
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from urllib.request import Request, urlopen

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


def github_token():
    request_url = urlsplit(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"])
    query = urlencode([*parse_qsl(request_url.query), ("audience", "lets-people-ledger")])
    request = Request(urlunsplit(request_url._replace(query=query)), headers={
        "Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"],
    })
    with urlopen(request, timeout=20) as response:
        return json.load(response)["value"]


def worker_transfer(verb, key, path, origin):
    token = github_token()
    url = origin.rstrip("/") + "/ledger/" + key

    def send(method, tail="", data=None):
        request = Request(url + tail, method=method, data=data, headers={
            "Authorization": "Bearer " + token,
            "User-Agent": "LetsPeopleLedger/1.0 (GitHub Actions; https://github.com/pyw31337/people)",
        })
        return urlopen(request, timeout=180)

    if verb == "get":
        with send("GET") as response, path.open("wb") as target:
            shutil.copyfileobj(response, target)
        return
    part_size = 32 * 1024**2
    with path.open("rb") as source:
        if path.stat().st_size <= part_size * 2:
            with send("PUT", data=source.read()):
                return
        with send("POST", "?uploads") as response:
            upload = "?" + urlencode({"uploadId": json.load(response)["uploadId"]})
        try:
            parts = []
            while chunk := source.read(part_size):
                with send("PUT", upload + "&part=" + str(len(parts) + 1), data=chunk) as response:
                    parts.append(json.load(response))
            with send("POST", upload, data=json.dumps(parts).encode()):
                pass
        except Exception:
            try:
                with send("DELETE", upload):
                    pass
            except OSError:
                pass
            raise


def transfer(verb, key, path):
    if (origin := os.environ.get("PEOPLE_LEDGER_ORIGIN")) and os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"):
        if urlsplit(origin).scheme != "https":
            raise ValueError("The ledger API requires HTTPS")
        worker_transfer(verb, key, path, origin)
        return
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


def probe():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "verified.json"
        path.write_text(json.dumps({
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "ledger_sha256": digest(LEDGER),
            "records": inspect(LEDGER),
        }), encoding="utf-8")
        sha = digest(path)
        key = f"evidence/{sha}.json"
        transfer("put", key, path)
        transfer("get", key, path)
        if digest(path) != sha:
            raise ValueError("R2 verification record was not returned intact")
    print("Verified the ingestion workflow can write a new R2 object and restore it")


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
    parser.add_argument("action", choices=("restore", "publish", "mirror", "probe"))
    action = parser.parse_args().action
    if action == "mirror":
        mirror()
    elif action == "probe":
        probe()
    elif action == "publish":
        publish()
    else:
        restore(LEDGER, None)


if __name__ == "__main__":
    main()
