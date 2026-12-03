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
LATEST = "https://api.github.com/repos/pyw31337/people/contents/data/ledger.json?ref=main"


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
    environment = os.environ.copy()
    if not shutil.which("npx"):
        environment["PATH"] = os.pathsep.join(("/opt/homebrew/bin", "/usr/local/bin", os.defpath))
    subprocess.run([*WRANGLER, "r2", "object", verb, f"{bucket}/{key}", "--remote", "--file", str(path)],
                   env=environment, check=True)


def replace_file(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".people-ledger-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            with source.open("rb") as original:
                shutil.copyfileobj(original, stream)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def get_manifest(latest=False):
    if latest:
        req = Request(LATEST, headers={
            "User-Agent": "LetsPeopleLedger/1.0",
            "Accept": "application/vnd.github.raw+json",
            "Cache-Control": "no-cache",
        })
        with urlopen(req, timeout=20) as response:
            manifest = json.load(response)
    else:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for field in ("sha256", "evidence_sha256"):
        if field in manifest and not re.fullmatch(r"[a-f0-9]{64}", manifest[field]):
            raise ValueError(f"Invalid {field}")
    if not manifest.get("sha256") or not manifest.get("records") or not manifest.get("bytes"):
        raise ValueError("Incomplete ledger manifest")
    return manifest


def restore(destination, staging_root, manifest):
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
    manifest = {"sha256": sha, "bytes": LEDGER.stat().st_size, "records": records}
    if raw.is_file():
        raw_sha = digest(raw)
        transfer("put", f"evidence/{raw_sha}.json", raw)
        manifest["evidence_sha256"] = raw_sha
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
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


def mirror(latest=False):
    if not VAULT_ROOT.is_dir():
        raise SystemExit(f"External vault is unavailable: {VAULT_ROOT}")
    data = VAULT_ROOT / "services" / "people" / "data"
    staging = VAULT_ROOT / "backups"
    staging.mkdir(exist_ok=True)
    manifest_path = VAULT_ROOT / "manifests" / "people-ledger.json"
    manifest = get_manifest(latest)
    destination = data / LEDGER.name
    if not destination.is_file() or digest(destination) != manifest["sha256"]:
        restore(destination, staging, manifest)
    if evidence := manifest.get("evidence_sha256"):
        raw = data / "raw" / "wikipedia_south_korean_politicians.json"
        if not raw.is_file() or digest(raw) != evidence:
            with tempfile.TemporaryDirectory(dir=staging) as directory:
                original = Path(directory) / raw.name
                transfer("get", f"evidence/{evidence}.json", original)
                if digest(original) != evidence:
                    raise ValueError("The source evidence does not match its manifest")
                replace_file(original, raw)

    payload = json.dumps(manifest, indent=2) + "\n"
    if not manifest_path.exists() or manifest_path.read_text(encoding="utf-8") != payload:
        with tempfile.TemporaryDirectory(dir=staging) as directory:
            temp = Path(directory) / manifest_path.name
            temp.write_text(payload, encoding="utf-8")
            replace_file(temp, manifest_path)
    print(f"External vault verified: {manifest['records']:,} records")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("restore", "publish", "mirror", "probe"))
    parser.add_argument("--latest", action="store_true", help="read the current production manifest when mirroring")
    args = parser.parse_args()
    action = args.action
    if action == "mirror":
        mirror(latest=args.latest)
    elif action == "probe":
        probe()
    elif action == "publish":
        publish()
    else:
        restore(LEDGER, None, get_manifest())


if __name__ == "__main__":
    main()
