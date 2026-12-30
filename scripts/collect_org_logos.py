#!/usr/bin/env python3
"""기업·단체(조직) 로고·심볼 수집기 — 렛츠피플 조직 원장(data/orgs)의 모든 조직에 실제 로고를 모은다.

어디에서 모으나
  1) 한국어 위키백과 문서의 정보상자 `로고 = …` 파일 / 그림 파일 이름에 logo·emblem 이 든 상징 파일
  2) 위키데이터 로고(P154 로고 · P8972 소형 로고 · P2910 아이콘 · P158 인장)
  3) 공식 홈페이지의 `<link rel="apple-touch-icon">`·`<link rel="icon">`(SVG 포함)·`/favicon.ico`
     (아이콘이 전혀 없을 때만 정사각 og:image)
  공식 홈페이지 주소는 `data/logos/org_sites.json`(수동 지정) → `data/logos/sites.json`(OpenDART) →
  위키백과 정보상자 `웹사이트` → 위키데이터 `P856` 순으로 찾는다.

저장
  assets/org-logos/<해시>.webp|svg   작은 썸네일(128px 캔버스, WebP 품질 82). 다른 조직과 같은 그림이면 한 파일을 같이 쓴다.
  data/logos/org_logos.json          {"schema":1,"updated":…,"orgs":{org_id:{file,kind,source,license,site,fetched}}}
  data/logos/org_state.json          확인한 날짜·문서·QID·사이트 (다음 실행에서 이미 확인한 조직은 건너뛴다)

원칙
  * 로고를 지어내지 않는다. 찾은 그림이 없으면 화면은 첫 글자 모노그램으로 깔끔하게 떨어진다.
  * 받은 그림은 크기(16~4096px)·용량(1.5MB 이하)을 확인하고 128px 썸네일로 줄여 저장한다.
  * 외부 URL 핫링크 없이 우리 저장소에서 서빙한다. 출처·라이선스는 org_logos.json 에 남긴다.
  * 외부 오류는 조용히 기록하고 다음 실행에서 이어간다(RULE #79). 시간 예산(--minutes) 안에서 저장하며 멈춘다.

  python3 scripts/collect_org_logos.py --only org-3a315e58b18b          # 하이지음스튜디오 한 곳 먼저
  python3 scripts/collect_org_logos.py --minutes 8                      # 이어서 전체(위키데이터 → 홈페이지)
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit

from PIL import Image

socket.setdefaulttimeout(6)
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOGO_DIR = DATA / "logos"
IMG_DIR = ROOT / "assets" / "org-logos"
LOGOS_PATH = LOGO_DIR / "org_logos.json"
STATE_PATH = LOGO_DIR / "org_state.json"
SITES_PATH = LOGO_DIR / "org_sites.json"
OVERRIDE_SITES_PATH = LOGO_DIR / "org_site_overrides.json"

UA = "LetsPeopleLogos/2.0 (https://github.com/pyw31337/people; +https://pyw31337.github.io/people/)"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0.0.0 Safari/537.36")
WIKI = "https://ko.wikipedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"

RECHECK_DAYS = 90
CANVAS = 128
MAX_DOWNLOAD = 2_000_000
MAX_SVG = 200_000
THUMB_WIDTH = 128
ALLOWED_EXT = (".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif")
HOST_RE = re.compile(r"^(?=.{4,100}$)([a-z0-9-]+\.)+[a-z]{2,}$")
# 공식 홈페이지가 아니라 플랫폼 페이지를 가리키는 주소 — 파비콘을 쓰면 그 플랫폼 로고가 붙는다.
BLOCK_HOSTS = (
    "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "youtu.be", "tiktok.com",
    "linkedin.com", "threads.net", "pinterest.com", "band.us", "namu.wiki", "wikipedia.org", "wikimedia.org",
    "naver.com", "daum.net", "kakao.com", "google.com", "google.co.kr", "apple.com", "tistory.com",
    "blogspot.com", "wordpress.com", "linktr.ee", "modoo.at", "everytime.kr", "play.google.com",
)


def blocked_host(host: str) -> bool:
    host = (host or "").lower()
    return any(host == b or host.endswith("." + b) for b in BLOCK_HOSTS)


def usable_site(url: str) -> str:
    """공식 홈페이지로 볼 수 있는 주소만 호스트 루트로 정리해 돌려준다(뉴스 기사·문서 링크는 버린다)."""
    host = host_of(url)
    if not host or blocked_host(host):
        return ""
    try:
        parts = urlsplit(url if re.match(r"^https?://", url or "") else "https://" + (url or ""))
    except ValueError:
        return ""
    if parts.query or len(parts.path.strip("/")) > 40:
        return ""
    return "https://" + host + "/"


URL_RE = re.compile(r"https?://[^\s\]\|}<>\"]+")

# 조직으로 볼 수 있는 위키데이터 P31 유형 — 이름만 같은 인물·작품 문서를 조직 로고로 쓰지 않는다.
ORG_CLASSES = {
    "Q43229", "Q4830453", "Q783794", "Q891723", "Q6881511", "Q2085381", "Q22687", "Q1785271",
    "Q15911314", "Q327333", "Q1058914", "Q161726", "Q2659904", "Q1664720", "Q18127", "Q1616075",
    "Q3914", "Q3918", "Q9826", "Q1497375", "Q875538", "Q23002054", "Q189004",
    "Q476028", "Q847017", "Q2066131", "Q7278", "Q16917", "Q613142", "Q163740", "Q7998065",
    "Q1066233", "Q31855", "Q1371037", "Q134161", "Q6701072", "Q211236", "Q431289", "Q157031",
    "Q1288568", "Q13414758", "Q167037", "Q1093274", "Q1120236", "Q1320047", "Q1616075",
    "Q11264", "Q11293", "Q1073247", "Q1589009", "Q1242500", "Q41298", "Q3135816", "Q245065",
}

LOGO_FIELD_RE = re.compile(r"(로고|logo|엠블럼|emblem|문장|coat[ _]of[ _]arms|심볼|symbol|인장|seal|insignia|휘장)", re.I)
IMAGE_FIELD_RE = re.compile(r"^(그림|image|사진|photo)$", re.I)
SITE_FIELD_RE = re.compile(r"(웹사이트|홈페이지|website|official[ _]website|url|사이트)", re.I)
LOGO_FILE_HINT = re.compile(r"(logo|로고|emblem|엠블럼|symbol|심볼|coat|문장|seal|insignia|휘장|\bci\b|\bbi\b)", re.I)


# ────────────────────────────── 공통 유틸 ──────────────────────────────

def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", unescape(value or ""))).strip()


def host_of(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return ""
    match = re.search(r"https?://[^\s,;|\]}]+", raw)
    if not match:
        return ""
    try:
        host = (urlsplit(match.group(0)).hostname or "").lower()
    except ValueError:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host if HOST_RE.match(host) else ""


def site_url_from_host(host: str) -> str:
    return "https://" + host + "/"


def api(base: str, params: dict, post: bool = False, timeout: int = 60, retries: int = 4) -> dict:
    query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    encoded = urllib.parse.urlencode(query)
    for attempt in range(retries):
        try:
            if post or len(encoded) > 1800:
                req = urllib.request.Request(base, data=encoded.encode("utf-8"),
                                             headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"})
            else:
                req = urllib.request.Request(base + "?" + encoded, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read())
            if (data.get("error") or {}).get("code") == "maxlag":
                time.sleep(3 * (attempt + 1))
                continue
            return data
        except HTTPError as exc:
            if exc.code in (429, 503, 502, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except (URLError, TimeoutError, ValueError):
            time.sleep(2 * (attempt + 1))
    return {}


def http_get(url: str, timeout: int = 10, limit: int = MAX_DOWNLOAD) -> tuple[bytes, str, str]:
    """(본문, content-type, 최종 URL) — 실패하면 예외."""
    req = urllib.request.Request(url, headers={
        "User-Agent": BROWSER_UA if "wikimedia.org" not in url else UA,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = (resp.headers.get_content_type() or "").lower()
        final = resp.geturl()
        length = resp.headers.get("Content-Length")
        if length and length.isdigit() and int(length) > limit:
            raise ValueError("too large")
        chunks, total = [], 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise ValueError("too large")
            chunks.append(chunk)
        return b"".join(chunks), ctype, final


# ────────────────────────────── 이미지 정규화 ──────────────────────────────

def _trim_alpha(im: Image.Image) -> Image.Image:
    alpha = im.getchannel("A")
    bbox = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
    return im.crop(bbox) if bbox else im


def normalize_image(raw: bytes, svg_ok: bool = False) -> tuple[bytes, str, float] | None:
    """원본 이미지 → 작은 WebP 썸네일. SVG(웹사이트 아이콘)는 원문 그대로 저장.

    가로형 로고(가로/세로 ≥ 1.5)는 192×128 캔버스, 그 밖에는 128×128 캔버스로 맞춘다.
    돌려주는 세 번째 값은 잘라낸 로고의 가로/세로 비(aspect)다.
    """
    head = raw[:600].lstrip()
    if head[:5].lower() in (b"<?xml", b"<svg ") or b"<svg" in head[:400].lower():
        if not svg_ok or len(raw) > MAX_SVG:
            return None
        text = raw.decode("utf-8", "replace")
        if "<script" in text.lower() or "javascript:" in text.lower():
            return None
        return raw, "svg", 1.0
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        return None
    if im.width < 16 or im.height < 16 or im.width > 4096 or im.height > 4096:
        return None
    if getattr(im, "is_animated", False):
        try:
            im.seek(0)
        except Exception:
            pass
    im = im.convert("RGBA")
    # 투명 여백이 있으면 잘라낸다(로고가 캔버스에서 작아 보이지 않게).
    if im.getchannel("A").getextrema()[0] < 250:
        im = _trim_alpha(im)
    if im.width < 8 or im.height < 8:
        return None
    aspect = round(im.width / im.height, 3)
    canvas_w = 192 if aspect >= 1.5 else CANVAS
    span_w, span_h = canvas_w - 16, CANVAS - 16
    scale = min(span_w / im.width, span_h / im.height)
    new = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (canvas_w, CANVAS), (0, 0, 0, 0))
    canvas.paste(new, ((canvas_w - new.width) // 2, (CANVAS - new.height) // 2), new)
    out = io.BytesIO()
    canvas.save(out, "WEBP", quality=82, method=6)
    return out.getvalue(), "webp", aspect


# ────────────────────────────── 조직 목록 ──────────────────────────────

def org_list() -> list[dict]:
    candidates = load_json(DATA / "orgs" / "candidates.json", {}).get("orgs") or []
    type_rank = {"agency": 0, "broadcast": 1, "company": 2, "public": 3, "school": 4, "party": 5,
                 "sports": 6, "hospital": 7, "law": 8, "group": 9}
    return sorted(candidates, key=lambda o: (-int(o.get("count") or 0), type_rank.get(o.get("type"), 10), o.get("name", "")))


def site_overrides() -> dict[str, str]:
    """org ID(또는 이름) → 공식 홈페이지 주소. 사람이 확인한 지정(하이지음스튜디오 등)."""
    data = load_json(OVERRIDE_SITES_PATH, {}).get("sites") or {}
    return {str(k): str(v) for k, v in data.items() if v}


def dart_sites_by_name() -> dict[str, str]:
    out = {}
    for name, host in (load_json(SITES_PATH, {}).get("sites") or {}).items():
        if host and HOST_RE.match(str(host).lower()):
            out[name] = str(host).lower()
    return out


# ────────────────────────────── 위키백과·위키데이터 ──────────────────────────────

def page_title_from_url(url: str) -> str:
    try:
        path = urlsplit(url or "").path
        if "/wiki/" not in path:
            return ""
        return urllib.parse.unquote(path.split("/wiki/", 1)[1]).replace("_", " ")
    except ValueError:
        return ""


def resolve_titles(mapping: dict[str, str]) -> dict[str, str]:
    norm = {v.get("from"): v.get("to") for v in mapping.get("normalized", [])}
    redir = {v.get("from"): v.get("to") for v in mapping.get("redirects", [])}
    out = {}
    for src in {**norm, **redir}:
        cur = src
        for _ in range(4):
            if cur in norm and norm[cur] and norm[cur] != cur:
                cur = norm[cur]
                continue
            if cur in redir and redir[cur] and redir[cur] != cur:
                cur = redir[cur]
                continue
            break
        out[src] = cur
    return out


def wiki_pages_for_titles(titles: list[str]) -> dict[str, dict]:
    """제목 목록(≤50) → {요청 제목: 페이지 정보(pageprops 포함)}."""
    if not titles:
        return {}
    data = api(WIKI, {"action": "query", "prop": "pageprops", "ppprop": "wikibase_item|disambiguation",
                      "titles": "|".join(titles), "redirects": "1"})
    query = data.get("query") or {}
    pages = {p.get("title"): p for p in query.get("pages", [])}
    final = resolve_titles(query)
    out = {}
    for src in titles:
        page = pages.get(final.get(src, src)) or pages.get(src)
        if not page or page.get("missing"):
            continue
        if "disambiguation" in (page.get("pageprops") or {}):
            continue
        out[src] = page
    return out


def smart_trim(text: str) -> tuple[str, dict]:
    """정보상자에서 로고 파일 이름과 공식 홈페이지 주소를 뽑는다."""
    logo_file = ""
    site = ""

    def consider_logo(filename: str) -> None:
        nonlocal logo_file
        if logo_file:
            return
        name = filename.strip().strip("[]").replace("_", " ")
        name = re.sub(r"^(?:파일|file|image)\s*:\s*", "", name, flags=re.I).strip()
        if not name.lower().endswith(ALLOWED_EXT):
            return
        if len(name) > 160:
            return
        logo_file = name

    for raw_line in text.splitlines()[:400]:
        line = raw_line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        key, _, value = line[1:].partition("=")
        key = key.strip()
        value = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", value, flags=re.S | re.I).strip()
        if LOGO_FIELD_RE.search(key) and "크기" not in key and "설명" not in key:
            match = re.search(r"([^|\[\]{}<>\n]+?\.(?:svg|png|jpe?g|webp|gif))", value, re.I)
            if match:
                consider_logo(match.group(1))
        elif IMAGE_FIELD_RE.match(key):
            match = re.search(r"([^|\[\]{}<>\n]+?\.(?:svg|png|jpe?g|webp|gif))", value, re.I)
            if match and LOGO_FILE_HINT.search(match.group(1)):
                consider_logo(match.group(1))
        if SITE_FIELD_RE.search(key) and not site:
            site = extract_site_url(value)
    # 정보상자 밖의 {{공식 웹사이트}} / [https://... 공식 홈페이지]
    if not site:
        for match in re.finditer(r"\{\{\s*(?:공식\s*웹사이트|official\s*website|URL|url)\s*(?:\|([^}]+))?\}\}", text, re.I):
            body = (match.group(1) or "").split("|")[0].strip()
            if body:
                url = body if re.match(r"https?://", body) else "https://" + body
                if host_of(url):
                    site = url
                    break
    return logo_file, site


def extract_site_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    match = re.search(r"\{\{\s*(?:URL|url|공식\s*웹사이트|공식웹사이트|웹사이트)\s*\|\s*([^}|]+)", value)
    if match:
        body = match.group(1).strip()
        if body:
            value = body if re.match(r"https?://", body) else "https://" + body
    match = URL_RE.search(value)
    if not match:
        return ""
    url = match.group(0).rstrip(".,;)]}")
    return url if host_of(url) else ""


def fetch_wikitext(titles: list[str]) -> dict[str, str]:
    """제목 목록 → {제목: 본문}. 50개씩 POST."""
    out = {}
    for start in range(0, len(titles), 40):
        batch = titles[start:start + 40]
        data = api(WIKI, {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                          "titles": "|".join(batch), "redirects": "1"}, post=True, timeout=90)
        query = data.get("query") or {}
        final = resolve_titles(query)
        pages = {p.get("title"): p for p in query.get("pages", [])}
        for src in batch:
            page = pages.get(final.get(src, src)) or pages.get(src)
            if not page or page.get("missing"):
                continue
            revs = page.get("revisions") or []
            content = ((revs[0].get("slots") or {}).get("main") or {}).get("content", "") if revs else ""
            if content:
                out[src] = content
    return out


def claims_of(entity: dict, prop: str) -> list:
    out = []
    for claim in (entity.get("claims") or {}).get(prop, []):
        dv = (claim.get("mainsnak") or {}).get("datavalue") or {}
        value = dv.get("value")
        if isinstance(value, dict):
            value = value.get("id") or value.get("time") or value.get("text")
        if value:
            out.append(value)
    return out


def wikidata_entities(qids: list[str]) -> dict[str, dict]:
    out = {}
    for start in range(0, len(qids), 50):
        batch = qids[start:start + 50]
        data = api(WD, {"action": "wbgetentities", "ids": "|".join(batch), "props": "claims|labels|descriptions",
                        "languages": "ko|en"}, timeout=90)
        out.update(data.get("entities") or {})
    return out


def org_like(entity: dict) -> bool:
    classes = set(claims_of(entity, "P31"))
    if classes & ORG_CLASSES:
        return True
    return bool(claims_of(entity, "P414") or claims_of(entity, "P249") or claims_of(entity, "P856"))


def imageinfo_batch(base: str, files: list[str]) -> dict[str, dict]:
    """파일 이름 목록 → {정규화 이름: imageinfo[0]}."""
    out = {}
    for start in range(0, len(files), 40):
        batch = files[start:start + 40]
        data = api(base, {"action": "query", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
                          "iiurlwidth": str(THUMB_WIDTH), "titles": "|".join("File:" + name for name in batch)},
                   post=True, timeout=90)
        pages = (data.get("query") or {}).get("pages", [])
        alias = resolve_titles(data.get("query") or {})
        asked = {}
        for name in batch:
            title = "File:" + name
            asked[title.replace("_", " ").strip().lower()] = name
            asked[(alias.get(title, title)).replace("_", " ").strip().lower()] = name
        for page in pages:
            if page.get("missing"):
                continue
            info = (page.get("imageinfo") or [None])[0]
            if not info:
                continue
            key = (page.get("title") or "").replace("_", " ").strip().lower()
            original = asked.get(key, key[5:] if key.startswith("file:") else key)
            out[original] = info
    return out


def meta_value(info: dict, key: str) -> str:
    meta = ((info.get("extmetadata") or {}).get(key) or {}).get("value") or ""
    return clean_text(str(meta))[:200]


# ────────────────────────────── 홈페이지 아이콘 ──────────────────────────────

LINK_TAG_RE = re.compile(r"<link\b[^>]*>", re.I)
META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
ATTR_RE = re.compile(r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))""")
BASE_RE = re.compile(r"<base\b[^>]*href\s*=\s*['\"]?([^'\"\s>]+)", re.I)


def attrs_of(tag: str) -> dict:
    out = {}
    for match in ATTR_RE.finditer(tag):
        out[match.group(1).lower()] = unescape(match.group(3) if match.group(3) is not None else
                                               match.group(4) if match.group(4) is not None else match.group(5) or "")
    return out


def parse_icon_candidates(html: str, page_url: str) -> list[tuple[int, str, str]]:
    """(점수, URL, 힌트) 목록. 점수가 클수록 좋은 아이콘."""
    base = page_url
    base_match = BASE_RE.search(html[:20000])
    if base_match:
        try:
            base = urljoin(page_url, base_match.group(1))
        except ValueError:
            pass
    out = []
    for tag in LINK_TAG_RE.findall(html[:300000]):
        attrs = attrs_of(tag)
        rel = (attrs.get("rel") or "").lower().split()
        href = (attrs.get("href") or "").strip()
        if not href or not any(r in ("icon", "apple-touch-icon", "apple-touch-icon-precomposed", "mask-icon", "fluid-icon") for r in rel):
            continue
        url = urljoin(base, href)
        if not re.match(r"^https?://", url):
            continue
        sizes = (attrs.get("sizes") or "").lower()
        biggest = 0
        for token in sizes.split():
            match = re.match(r"(\d+)x(\d+)", token)
            if match:
                biggest = max(biggest, int(match.group(1)))
        kind = (attrs.get("type") or "").lower()
        score = 0
        if "apple-touch-icon" in rel:
            score = 1000 + (biggest or 180)
        elif "icon" in rel:
            if "svg" in kind or url.lower().split("?")[0].endswith(".svg"):
                score = 900
            else:
                score = 800 + (biggest or 32)
        elif "fluid-icon" in rel:
            score = 700 + (biggest or 0)
        else:
            score = 100 + biggest
        if biggest and biggest < 32 and "svg" not in kind:
            score -= 200
        out.append((score, url, "link"))
    # 웹앱 매니페스트(관리자·모던 사이트가 큰 아이콘을 두는 곳) + 타일 이미지
    for tag in LINK_TAG_RE.findall(html[:300000]):
        attrs = attrs_of(tag)
        rel = (attrs.get("rel") or "").lower().split()
        if "manifest" in rel and attrs.get("href"):
            try:
                manifest_url = urljoin(base, attrs["href"])
                raw, ctype, final = http_get(manifest_url, timeout=3.0, limit=200_000)
                if "json" in ctype or raw[:1] == b"{":
                    icons = json.loads(raw.decode("utf-8", "replace")).get("icons") or []
                    best = []
                    for icon in icons:
                        src = icon.get("src") or ""
                        sizes = str(icon.get("sizes") or "")
                        biggest = max((int(t.split("x")[0]) for t in sizes.split() if t.split("x")[0].isdigit()), default=0)
                        if src:
                            best.append((biggest, urljoin(final or manifest_url, src)))
                    best.sort(reverse=True)
                    for biggest, url in best[:2]:
                        out.append((600 + min(biggest, 256), url, "link"))
            except Exception:
                pass
    for tag in META_TAG_RE.findall(html[:300000]):
        attrs = attrs_of(tag)
        if (attrs.get("name") or "").lower() == "msapplication-tileimage" and attrs.get("content"):
            url = urljoin(base, attrs["content"])
            if re.match(r"^https?://", url):
                out.append((500, url, "link"))
    # og:image (아이콘이 하나도 없을 때만 정사각일 때 사용)
    for tag in META_TAG_RE.findall(html[:300000]):
        attrs = attrs_of(tag)
        if (attrs.get("property") or attrs.get("name") or "").lower() in ("og:image", "twitter:image"):
            content = (attrs.get("content") or "").strip()
            if content:
                url = urljoin(base, content)
                if re.match(r"^https?://", url):
                    out.append((10, url, "og"))
    out.sort(key=lambda row: -row[0])
    # 중복 URL 정리
    seen, unique = set(), []
    for row in out:
        if row[1] not in seen:
            seen.add(row[1])
            unique.append(row)
    return unique


def fetch_site_logo(site: str) -> tuple[bytes, str, str, str] | None:
    """공식 홈페이지 → (원본 이미지, 종류/힌트, 원본 이미지 URL, 페이지 URL). 없으면 None."""
    host = host_of(site)
    if not host:
        return None
    homes = []
    for scheme in ("https://", "http://"):
        homes.append(scheme + host + "/")
    html = ""
    page_url = ""
    for home in homes:
        try:
            raw, ctype, final = http_get(home, timeout=3.0, limit=400_000)
            if "html" not in ctype and b"<html" not in raw[:2000].lower() and b"<link" not in raw[:4000].lower():
                continue
            html = raw.decode("utf-8", "replace")
            page_url = final or home
            break
        except Exception:
            continue
    candidates: list[tuple[int, str, str]] = []
    if html:
        candidates = parse_icon_candidates(html, page_url)
    # 가장 좋은 링크 아이콘 2개와 같은 스킴의 /favicon.ico 만 시도한다(느린 사이트에서 시간을 쓰지 않게).
    tries = [row for row in candidates if row[2] != "og"][:2]
    tries += [row for row in candidates if row[2] == "og"][:1]
    tries.append((50, urljoin(page_url or ("https://" + host + "/"), "/favicon.ico"), "favicon"))
    for score, url, hint in tries:
        try:
            raw, ctype, final = http_get(url, timeout=3.0, limit=MAX_DOWNLOAD)
        except Exception:
            continue
        if not raw:
            continue
        svg = "svg" in ctype or url.lower().split("?")[0].endswith(".svg") or raw[:200].lstrip().lower().find(b"<svg") >= 0
        if not (ctype.startswith("image/") or svg):
            continue
        result = normalize_image(raw, svg_ok=(hint == "link" and svg) or (hint == "favicon" and svg))
        if not result:
            continue
        if hint == "og":
            # og:image 는 정사각형(로고 모양)일 때만 받는다.
            try:
                im = Image.open(io.BytesIO(raw))
                if not (0.8 <= im.width / max(1, im.height) <= 1.25):
                    continue
            except Exception:
                continue
        data, ext, aspect = result
        return data, ext, aspect, hint, url, page_url or ("https://" + host + "/")
    return None


# ────────────────────────────── 메인 수집 과정 ──────────────────────────────

class Collector:
    def __init__(self, minutes: float = 8.0, only: set[str] | None = None, workers: int = 10):
        LOGO_DIR.mkdir(parents=True, exist_ok=True)
        self.logos = load_json(LOGOS_PATH, {"schema": 1, "updated": "", "orgs": {}})
        self.logos.setdefault("orgs", {})
        self.state = load_json(STATE_PATH, {"schema": 1, "orgs": {}})
        self.state.setdefault("orgs", {})
        self.orgs = org_list()
        self.by_id = {o["id"]: o for o in self.orgs}
        self.only = only
        self.workers = workers
        self.deadline = time.monotonic() + minutes * 60
        self.lock = threading.Lock()
        self.today = date.today().isoformat()
        self.touched = 0

    def save(self) -> None:
        self.logos["updated"] = self.today
        save_json(LOGOS_PATH, self.logos)
        save_json(STATE_PATH, self.state)
        self.saves = getattr(self, "saves", 0) + 1
        if self.saves % 20 == 0:
            try:
                rss = int(Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0]) // 1024
                print(f"  … 저장 {self.saves}회 · 메모리 {rss}MB · 로고 {len(self.logos['orgs'])}곳", flush=True)
            except Exception:
                pass

    def due(self) -> bool:
        return time.monotonic() < self.deadline

    def selected(self) -> list[dict]:
        if self.only:
            return [o for o in self.orgs if o["id"] in self.only or o["name"] in self.only]
        return self.orgs

    # ── 1단계: 위키백과 제목·본문·위키데이터 ──
    def wiki_phase(self) -> None:
        orgs = self.selected()
        st = self.state["orgs"]
        pages = {}
        for path in sorted((DATA / "org_pages").glob("*.json")):
            if path.name == "state.json":
                continue
            pages.update(load_json(path, {}).get("orgs") or {})
        cutoff = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()

        # (a) org_pages 가 이미 확인한 문서 제목을 상태에 적는다.
        for org in orgs:
            rec = st.setdefault(org["id"], {})
            if not rec.get("wiki"):
                page = pages.get(org["id"]) or {}
                title = page.get("title") or page_title_from_url(page.get("url") or "")
                if title:
                    rec["wiki"] = title
                    rec["org_valid"] = True
        self.save()

        # (b) 문서가 없던 이름은 한국어 위키백과에서 정확히 같은 제목 찾기
        need = [o for o in orgs if not st[o["id"]].get("wiki") and st[o["id"]].get("wiki_search", "") < cutoff]
        if need:
            name_to_orgs: dict[str, list[dict]] = {}
            for org in need:
                name_to_orgs.setdefault(org["name"], []).append(org)
            names = list(name_to_orgs)
            for start in range(0, len(names), 50):
                if not self.due():
                    self.save()
                    print("위키 제목 단계에서 시간 예산 도달 — 다음 실행에서 이어감")
                    return
                batch = names[start:start + 50]
                found = wiki_pages_for_titles(batch)
                for name in batch:
                    page = found.get(name)
                    for org in name_to_orgs[name]:
                        rec = st.setdefault(org["id"], {})
                        if page and page.get("title"):
                            rec["wiki"] = page["title"]
                        rec["wiki_search"] = self.today
                if start % 500 == 0:
                    self.save()
                time.sleep(0.03)
            self.save()

        # (c) 문서 제목 → pageprops(QID)
        pending = [o for o in orgs if st[o["id"]].get("wiki") and not st[o["id"]].get("qid_checked")]
        if pending:
            title_owner: dict[str, list[str]] = {}
            for org in pending:
                title_owner.setdefault(st[org["id"]]["wiki"], []).append(org["id"])
            titles = list(title_owner)
            for start in range(0, len(titles), 50):
                if not self.due():
                    self.save()
                    print("위키 QID 단계에서 시간 예산 도달 — 다음 실행에서 이어감")
                    return
                batch = titles[start:start + 50]
                props = wiki_pages_for_titles(batch)
                for src in batch:
                    page = props.get(src) or {}
                    qid = (page.get("pageprops") or {}).get("wikibase_item") or ""
                    for oid in title_owner[src]:
                        rec = st[oid]
                        rec["qid_checked"] = self.today
                        if qid.startswith("Q"):
                            rec["qid"] = qid
                        if page.get("title"):
                            rec["wiki"] = page["title"]
                self.save()
                time.sleep(0.03)

        # (d) 위키데이터 항목 — 로고 파일·공식 홈페이지·조직 여부
        pending = [o for o in orgs if st[o["id"]].get("qid") and not st[o["id"]].get("wd_checked")]
        if pending:
            qid_owner: dict[str, list[dict]] = {}
            for org in pending:
                qid_owner.setdefault(st[org["id"]]["qid"], []).append(org)
            qids = list(qid_owner)
            for start in range(0, len(qids), 50):
                if not self.due():
                    self.save()
                    print("위키데이터 단계에서 시간 예산 도달 — 다음 실행에서 이어감")
                    return
                batch = qids[start:start + 50]
                entities = wikidata_entities(batch)
                for qid in batch:
                    entity = entities.get(qid) or {}
                    for org in qid_owner[qid]:
                        oid = org["id"]
                        rec = st.setdefault(oid, {})
                        rec["wd_checked"] = self.today
                        if not entity:
                            continue
                        valid = oid in pages or org_like(entity)
                        if not valid:
                            continue
                        rec["org_valid"] = True
                        for prop in ("P154", "P8972", "P2910", "P158"):
                            files = [v for v in claims_of(entity, prop)
                                     if isinstance(v, str) and v.lower().endswith(ALLOWED_EXT)]
                            if files:
                                rec["wd_logo"] = [files[0], "wikidata:" + prop]
                                break
                        sites = [v for v in claims_of(entity, "P856") if isinstance(v, str) and host_of(v)]
                        if sites:
                            rec["wd_site"] = sites[0]
                self.save()
                time.sleep(0.03)

        # (e) 문서 본문 — 정보상자 로고 파일·웹사이트
        pending = [o for o in orgs if st[o["id"]].get("wiki") and st[o["id"]].get("org_valid")
                   and not st[o["id"]].get("wiki_text_checked")]
        if pending:
            by_title: dict[str, list[str]] = {}
            for org in pending:
                by_title.setdefault(st[org["id"]]["wiki"], []).append(org["id"])
            titles = list(by_title)
            for start in range(0, len(titles), 40):
                if not self.due():
                    self.save()
                    print("위키 본문 단계에서 시간 예산 도달 — 다음 실행에서 이어감")
                    return
                batch = titles[start:start + 40]
                texts = fetch_wikitext(batch)
                for title in batch:
                    text = texts.get(title)
                    for oid in by_title[title]:
                        rec = st.setdefault(oid, {})
                        rec["wiki_text_checked"] = self.today
                        if not text:
                            continue
                        logo_file, site = smart_trim(text)
                        if logo_file:
                            rec["wiki_logo"] = logo_file
                        if site and not rec.get("site"):
                            rec["wiki_site"] = site
                self.save()
                time.sleep(0.03)

        # (e2) 문서가 없는 조직은 위키데이터에서 같은 이름(labels)을 검색해 항목을 찾는다.
        #      소속 인물이 2명 이상인 조직(또는 --only 지정)을 먼저 본다.
        min_count = 0 if self.only else int(os.environ.get("PEOPLE_LOGO_WD_MIN_COUNT", "2"))
        allow_types = {t for t in os.environ.get("PEOPLE_LOGO_WD_TYPES", "").split(",") if t}
        pending = [o for o in orgs if not st[o["id"]].get("wiki") and not st[o["id"]].get("wd_search_checked")
                   and (int(o.get("count") or 0) >= min_count)
                   and (not allow_types or o.get("type") in allow_types)]
        if pending:
            matched_qid: dict[str, list[str]] = {}
            for idx, org in enumerate(pending):
                if not self.due():
                    self.save()
                    print("위키데이터 검색 단계에서 시간 예산 도달 — 다음 실행에서 이어감")
                    return
                rec = st.setdefault(org["id"], {})
                rec["wd_search_checked"] = self.today
                name = org["name"]
                try:
                    found = api(WD, {"action": "wbsearchentities", "search": name, "language": "ko",
                                     "uselang": "ko", "type": "item", "limit": "10"})
                    hits = [h.get("id") for h in (found.get("search") or [])
                            if h.get("id") and (h.get("label") or "").strip() == name.strip()]
                except Exception:
                    hits = []
                if hits:
                    rec["qid"] = hits[0]
                    matched_qid[org["id"]] = hits[:2]
                if idx % 40 == 39:
                    self.save()
                time.sleep(0.02)
            # 찾은 항목의 특성(로고·홈페이지·조직 여부)을 한 번에 읽는다
            all_qids = sorted({q for qs in matched_qid.values() for q in qs})
            entities = {}
            for start in range(0, len(all_qids), 50):
                if not self.due():
                    self.save()
                    return
                entities.update(wikidata_entities(all_qids[start:start + 50]))
                time.sleep(0.03)
            for oid, qids in matched_qid.items():
                rec = st[oid]
                for qid in qids:
                    entity = entities.get(qid) or {}
                    if not entity or not org_like(entity):
                        continue
                    rec["org_valid"] = True
                    rec["qid"] = qid
                    for prop in ("P154", "P8972", "P2910", "P158"):
                        files = [v for v in claims_of(entity, prop)
                                 if isinstance(v, str) and v.lower().endswith(ALLOWED_EXT)]
                        if files:
                            rec["wd_logo"] = [files[0], "wikidata:" + prop]
                            break
                    sites = [v for v in claims_of(entity, "P856") if isinstance(v, str) and host_of(v)]
                    if sites:
                        rec["wd_site"] = sites[0]
                    break
            self.save()

        # (f) 로고 파일 → 위키미디어 썸네일·라이선스 → 내려받아 작은 WebP 로 저장
        pending = [o for o in orgs if not self.logos["orgs"].get(o["id"]) and not self.only_has_logo(o)
                   and (st[o["id"]].get("wiki_logo") or st[o["id"]].get("wd_logo"))
                   and st[o["id"]].get("wiki_logo_checked", "") < cutoff]
        if pending:
            # 40개 파일 단위로 처리하고 이어서 저장한다.
            by_file: dict[str, list[tuple[str, str, int]]] = {}
            for org in pending:
                rec = st[org["id"]]
                if rec.get("wiki_logo"):
                    by_file.setdefault(rec["wiki_logo"], []).append((org["id"], "wikipedia", 0))
                if rec.get("wd_logo"):
                    fname, label = rec["wd_logo"][0], rec["wd_logo"][1]
                    by_file.setdefault(fname, []).append((org["id"], label, 1))
            files = list(by_file)
            for start in range(0, len(files), 40):
                if not self.due():
                    self.save()
                    print("로고 내려받기 단계에서 시간 예산 도달 — 다음 실행에서 이어감")
                    return
                chunk = files[start:start + 40]
                info = imageinfo_batch(COMMONS, chunk)
                missing = [name for name in chunk if name not in info]
                if missing:
                    for name, row in imageinfo_batch(WIKI, missing).items():
                        info[name] = row
                jobs, touched_orgs = [], set()
                for fname in chunk:
                    targets = by_file[fname]
                    touched_orgs.update(oid for oid, _, _ in targets)
                    row = info.get(fname)
                    if not row:
                        continue
                    url = row.get("thumburl") or row.get("url")
                    if not url:
                        continue
                    license_text = meta_value(row, "LicenseShortName") or "위키미디어"
                    artist = meta_value(row, "Artist")
                    page_url = row.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/File:" + quote(fname))
                    for oid, kind, priority in targets:
                        jobs.append((priority, oid, fname, url, kind, license_text, artist, page_url))
                jobs.sort(key=lambda job: job[0])

                def download(job):
                    priority, oid, fname, url, kind, license_text, artist, page_url = job
                    try:
                        raw, _ctype, _ = http_get(url, timeout=20, limit=MAX_DOWNLOAD)
                    except Exception:
                        return oid, None
                    result = normalize_image(raw, svg_ok=False)
                    if not result:
                        return oid, None
                    data, ext, aspect = result
                    name = hashlib.sha1(data).hexdigest()[:12] + "." + ext
                    IMG_DIR.mkdir(parents=True, exist_ok=True)
                    path = IMG_DIR / name
                    if not path.exists():
                        path.write_bytes(data)
                    return oid, {"priority": priority, "file": "assets/org-logos/" + name,
                                 "kind": kind.split(":")[0], "source": page_url, "license": license_text,
                                 "artist": artist, "fetched": self.today, "name": fname, "aspect": aspect}

                picked: dict[str, dict] = {}
                with ThreadPoolExecutor(max_workers=4) as pool:
                    futures = [pool.submit(download, job) for job in jobs]
                    for fut in as_completed(futures):
                        try:
                            oid, record = fut.result()
                        except Exception:
                            continue
                        if not record:
                            continue
                        prev = picked.get(oid)
                        if prev is None or record["priority"] < prev["priority"]:
                            picked[oid] = record
                for oid, record in picked.items():
                    if self.logos["orgs"].get(oid):
                        continue
                    record.pop("priority", None)
                    self.logos["orgs"][oid] = record
                    self.touched += 1
                    st.setdefault(oid, {})["logo"] = record["kind"]
                for oid in touched_orgs:
                    st.setdefault(oid, {})["wiki_logo_checked"] = self.today
                self.save()
                time.sleep(0.05)

        # (g) 공식 홈페이지 주소 후보를 상태에 적어 둔다(사이트 단계에서 사용)
        org_sites = site_overrides()
        dart_sites = dart_sites_by_name()
        for org in orgs:
            rec = st.setdefault(org["id"], {})
            if rec.get("site"):
                continue
            site = org_sites.get(org["id"]) or org_sites.get(org["name"])
            if not site:
                host = dart_sites.get(org["name"])
                if host:
                    site = site_url_from_host(host)
            if not site:
                page = pages.get(org["id"]) or {}
                site = extract_site_url((page.get("info") or {}).get("website") or "")
            if not site:
                site = rec.get("wiki_site") or rec.get("wd_site") or ""
            site = usable_site(site)
            if site:
                rec["site"] = site
        self.save()
        print(f"위키 단계: 문서 {sum(1 for r in st.values() if r.get('wiki'))} · QID {sum(1 for r in st.values() if r.get('qid'))} · "
              f"로고 {len(self.logos['orgs'])} · 홈페이지 후보 {sum(1 for r in st.values() if r.get('site'))}")

    def only_has_logo(self, org: dict) -> bool:
        return bool(self.logos["orgs"].get(org["id"]))

    # ── 2단계: 공식 홈페이지 아이콘 ──
    def web_phase(self) -> None:
        orgs = self.selected()
        st = self.state["orgs"]
        cutoff = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
        todo = []
        for org in orgs:
            rec = st.get(org["id"]) or {}
            site = rec.get("site")
            if not site or not host_of(site) or blocked_host(host_of(site)):
                continue
            site = usable_site(site)
            if not site:
                continue
            if self.logos["orgs"].get(org["id"]):
                continue                     # 이미 로고가 있으면 건너뛴다
            if rec.get("web_checked", "") >= cutoff:
                continue
            todo.append((org, site))
        # 소속 인물이 많은 조직부터
        todo.sort(key=lambda row: (-int(row[0].get("count") or 0)))
        print(f"홈페이지 단계: 시도할 조직 {len(todo)}곳")

        def run(org, site):
            result = fetch_site_logo(site)
            return org, site, result

        done = 0
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            batch_size = self.workers * 2
            for start in range(0, len(todo), batch_size):
                if not self.due():
                    break
                batch = todo[start:start + batch_size]
                futures = [pool.submit(run, org, site) for org, site in batch]
                for fut in as_completed(futures):
                    try:
                        org, site, result = fut.result()
                    except Exception:
                        continue
                    rec = st.setdefault(org["id"], {})
                    rec["web_checked"] = self.today
                    done += 1
                    if result and org["id"] not in self.logos["orgs"]:
                        data, ext, aspect, hint, image_url, page_url = result
                        name = hashlib.sha1(data).hexdigest()[:12] + "." + ext
                        IMG_DIR.mkdir(parents=True, exist_ok=True)
                        path = IMG_DIR / name
                        if not path.exists():
                            path.write_bytes(data)
                        self.logos["orgs"][org["id"]] = {
                            "file": "assets/org-logos/" + name, "kind": "website", "source": image_url,
                            "license": "공식 홈페이지 아이콘", "site": page_url, "fetched": self.today,
                            "aspect": aspect,
                        }
                        rec["logo"] = "website"
                        self.touched += 1
                self.save()
        print(f"홈페이지 단계: 확인 {done}곳 · 새 로고 {sum(1 for o in orgs if self.logos['orgs'].get(o['id'], {}).get('kind') == 'website')}곳")

    def run(self) -> None:
        self.wiki_phase()
        if self.due():
            self.web_phase()
        self.save()
        total = sum(1 for o in self.orgs if self.logos["orgs"].get(o["id"]))
        print(f"완료: 조직 {len(self.orgs)}곳 중 로고 보유 {total}곳 (이번 실행 +{self.touched})")


def raw_is_svg(data: bytes) -> bool:
    head = data[:600].lstrip().lower()
    return head.startswith(b"<?xml") or head.startswith(b"<svg") or b"<svg" in head[:400]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=8.0, help="시간 예산(분)")
    ap.add_argument("--only", action="append", default=[], help="조직 ID 또는 이름 (여러 번 가능)")
    ap.add_argument("--workers", type=int, default=10)
    args = ap.parse_args(argv)
    only = {v for v in args.only if v}
    Collector(minutes=args.minutes, only=only or None, workers=args.workers).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
