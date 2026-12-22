#!/usr/bin/env python3
"""인물 사진 고해상도 보관 + 연도별 변화 색인 (위키미디어 공용 · 자유 이용 사진만).

사람마다 위키데이터 P373(공용 분류)의 사진을 모아 촬영 연도(메타데이터의 DateTimeOriginal, 없으면 파일명의 연도)가 확인되는 것만
연도당 1장(가장 큰 사진)씩 고른다. 연도를 알 수 없는 사진은 담지 않는다 — 추측하지 않는다.
사진은 RULE #74대로 정방향 회전 → 긴 변 ≤2400px · WebP q85 → SHA-256 이름으로 저장한다.
  저장소: --store(기본 env PORTRAIT_STORE 또는 data/_portrait_store, git 제외) 에 먼저 쌓고(RULE #79),
          R2 자격증명(R2_ACCOUNT_ID·R2_ACCESS_KEY_ID·R2_SECRET_ACCESS_KEY, 버킷 R2_BUCKET=letspeople-portraits)이 있으면 올린 뒤 index 에 r2=true.
  색인:   data/portrait_archive/<위키데이터 id>.json  — git 에 올라가는 것은 이 색인뿐(사진 파일은 올리지 않는다).
외부 의존 지점: commons.wikimedia.org API / upload.wikimedia.org(요청 사이 1.2초, 429·오류는 건너뛰고 다음 실행에서 이어감), Cloudflare R2.
  python3 scripts/collect_portrait_archive.py --profiles <data/profiles 폴더> [--limit 30]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.parse
from datetime import date, datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "portrait_archive"
STATE = OUT / "_state.json"
UA = "LetsPeoplePortraitArchive/1.0 (https://pyw31337.github.io/people/; archive of freely licensed portraits)"
COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
RECHECK_DAYS = 30
MAX_EDGE = 2400
MIN_WIDTH = 500
FREE = re.compile(r"^(CC[ -]|Public domain|PD|GFDL|Attribution|Copyrighted free use|KOGL|공공누리)", re.I)


def api(base, params, fixture=None):
    if fixture is not None:
        return fixture(base, params)
    url = base + "?" + urllib.parse.urlencode({**params, "format": "json"})
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": UA}), timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except OSError:
            time.sleep(4 * (attempt + 1))
    return None


def commons_categories(qids, fixture=None):
    out = {}
    for i in range(0, len(qids), 40):
        chunk = qids[i:i + 40]
        d = api(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(chunk), "props": "claims"}, fixture)
        for q, ent in ((d or {}).get("entities") or {}).items():
            try:
                out[q] = ent["claims"]["P373"][0]["mainsnak"]["datavalue"]["value"]
            except (KeyError, IndexError, TypeError):
                pass
        time.sleep(0 if fixture else 1.2)
    return out


def year_of(info, title):
    meta = info.get("extmetadata") or {}
    taken = (meta.get("DateTimeOriginal") or {}).get("value") or ""
    m = re.search(r"\b(19[0-9]{2}|20[0-9]{2})\b", re.sub(r"<[^>]+>", "", taken))
    if m:
        return int(m.group(1)), re.sub(r"<[^>]+>", "", taken).strip()[:20]
    m = re.search(r"(?<![0-9])(19[0-9]{2}|20[0-9]{2})(?![0-9])", title)
    return (int(m.group(1)), "") if m else (None, "")


def choose(pages, this_year):
    """연도마다 가장 큰 자유 이용 사진 1장."""
    best = {}
    for pg in pages:
        info = (pg.get("imageinfo") or [{}])[0]
        if info.get("mime") not in ("image/jpeg", "image/png", "image/webp") or int(info.get("width") or 0) < MIN_WIDTH:
            continue
        meta = info.get("extmetadata") or {}
        lic = re.sub(r"<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value") or "")
        if not FREE.search(lic):
            continue
        year, taken = year_of(info, pg.get("title", ""))
        if not year or year > this_year:
            continue
        area = int(info.get("width") or 0) * int(info.get("height") or 0)
        if year not in best or area > best[year][0]:
            best[year] = (area, {"year": year, "taken": taken, "title": pg["title"], "page": info.get("descriptionurl", ""),
                                 "license": lic, "artist": re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value") or "")[:120],
                                 "download": info.get("thumburl") or info.get("url") or ""})
    return [v[1] for _, v in sorted(best.items(), reverse=True)]


def to_webp(data):
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    im = im.convert("RGB")
    if max(im.size) > MAX_EDGE:
        im.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=85, method=6)
    return buf.getvalue(), im.size


def store_photo(store, webp):
    sha = hashlib.sha256(webp).hexdigest()
    path = store / sha[:2] / (sha + ".webp")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(webp)
    return sha, path


def r2_client():
    if not all(os.environ.get(k) for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")):
        return None
    try:
        import boto3
    except ImportError:
        return None
    return boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto")


def process(person, category, store, client, fixture=None, download=None):
    d = api(COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + category, "gcmtype": "file", "gcmlimit": "200",
                      "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": str(MAX_EDGE),
                      "iiextmetadatafilter": "DateTimeOriginal|LicenseShortName|Artist"}, fixture)
    if d is None:
        return None
    pages = list(((d.get("query") or {}).get("pages") or {}).values())
    photos = []
    for pick in choose(pages, date.today().year):
        try:
            data = download(pick["download"]) if download else _get(pick["download"])
            webp, (w, h) = to_webp(data)
        except Exception as error:  # 한 장이 깨져도 나머지는 계속
            print("skip", person["id"], pick["title"], str(error)[:60])
            continue
        sha, path = store_photo(store, webp)
        uploaded = False
        if client:
            try:
                client.put_object(Bucket=os.environ.get("R2_BUCKET", "letspeople-portraits"), Key=f"portraits/v1/{sha}.webp", Body=webp,
                                  ContentType="image/webp", CacheControl="public, max-age=31536000, immutable")
                uploaded = True
            except Exception as error:
                print("r2 fail", str(error)[:80])
        photos.append({"year": pick["year"], "taken": pick["taken"], "sha256": sha, "w": w, "h": h, "bytes": len(webp), "title": pick["title"],
                       "page": pick["page"], "license": pick["license"], "artist": pick["artist"], "key": f"portraits/v1/{sha}.webp", "r2": uploaded})
        time.sleep(0 if download else 1.2)
    return {"schema": 1, "id": person["id"], "name": person["name"], "category": category, "checked": date.today().isoformat(), "photos": photos}


def _get(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return r.read()
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise OSError("download failed")


def candidates(profiles_dir):
    rows = {}
    for path in Path(profiles_dir).glob("*.json"):
        for key, row in json.loads(path.read_text(encoding="utf-8")).get("profiles", {}).items():
            if key.startswith("wd-Q") and row.get("photo_url"):
                rows[key] = {"id": key, "name": row.get("name", "")}
    order = []
    for name in ("hero_wall.json", "trending_people.json"):
        p = ROOT / "data" / name
        if p.exists():
            raw = json.loads(p.read_text(encoding="utf-8"))
            order += [r["id"] for r in (raw.get("people") if isinstance(raw, dict) else raw) or []]
    seen, out = set(), []
    for pid in order + sorted(rows):
        if pid in rows and pid not in seen:
            seen.add(pid)
            out.append(rows[pid])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", required=True)
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--store", default=os.environ.get("PORTRAIT_STORE") or str(ROOT / "data" / "_portrait_store"))
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"checked": {}}
    today = date.today()
    due = [p for p in candidates(args.profiles)
           if (today - datetime.fromisoformat(state["checked"].get(p["id"], "1970-01-01")).date()).days >= RECHECK_DAYS][: args.limit]
    cats = commons_categories([p["id"][3:] for p in due])
    client = r2_client()
    wrote = failed = 0
    for person in due:
        cat = cats.get(person["id"][3:])
        if not cat:
            state["checked"][person["id"]] = today.isoformat()      # 공용 분류가 없는 사람은 한 달 뒤 다시 본다
            continue
        doc = process(person, cat, Path(args.store), client)
        if doc is None:
            failed += 1
            if failed >= 5:
                print("연속 실패 — 다음 실행에서 이어 갑니다")
                break
            continue
        if doc["photos"]:
            (OUT / f"{person['id']}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            wrote += 1
        state["checked"][person["id"]] = today.isoformat()
    STATE.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"people_checked": len(due), "indexes_written": wrote, "failed": failed, "r2": bool(client)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
