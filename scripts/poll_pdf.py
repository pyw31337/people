"""PDF crosstab parsing for poll result reports (pdftotext -bbox-layout from poppler-utils).

Reports filed at NESDC are free-form PDFs; each pollster lays out its crosstabs differently. This parser
handles the common '조사완료 사례수 → 값들 → 가중값 적용 사례수' table: it finds a section by title, reads the
'전체' row to learn the value columns, reconstructs the (often vertical) column headers by x-position and then
reads every segment row. Anything it cannot read confidently is returned as None — never guessed.
"""
from __future__ import annotations

import html
import re
import subprocess
from pathlib import Path

NUM = re.compile(r"^-?\d+(?:\.\d+)?$")
PAREN = re.compile(r"^\((\d[\d,]*)\)$")
WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
PAGE = re.compile(r"<page [^>]*>(.*?)</page>", re.S)


def pdf_pages(path: Path) -> list[list[dict]]:
    """Every page as a list of words {x0,y0,x1,y1,t}."""
    out = subprocess.run(["pdftotext", "-bbox-layout", str(path), "-"], capture_output=True, timeout=120)
    text = out.stdout.decode("utf-8", "replace")
    pages = []
    for body in PAGE.findall(text):
        pages.append([{"x0": float(a), "y0": float(b), "x1": float(c), "y1": float(d), "t": html.unescape(t)}
                      for a, b, c, d, t in WORD.findall(body)])
    return pages


def pdf_text(path: Path) -> str:
    out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=120)
    return out.stdout.decode("utf-8", "replace")


def _lines(words: list[dict], tol: float = 2.5) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for w in sorted(words, key=lambda w: ((w["y0"] + w["y1"]) / 2, w["x0"])):
        cy = (w["y0"] + w["y1"]) / 2
        if rows and abs(((rows[-1][0]["y0"] + rows[-1][0]["y1"]) / 2) - cy) <= tol:
            rows[-1].append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w["x0"]) for r in rows]


def _cx(w: dict) -> float:
    return (w["x0"] + w["x1"]) / 2


def find_table(pages: list[list[dict]], title: re.Pattern) -> dict | None:
    """Locate the crosstab whose section title matches and return {columns, rows:[{label,n,wn,values}]}."""
    for words in pages:
        lines = _lines(words)
        joined = ["".join(w["t"] for w in line) for line in lines]
        starts = [i for i, s in enumerate(joined) if title.search(s) and not re.search(r"[·.]{6,}", s)]
        for start in starts:
            total_i = next((i for i in range(start + 1, min(start + 40, len(lines)))
                            if "전체" in joined[i] and any(PAREN.match(w["t"]) for w in lines[i])), None)
            if total_i is None:
                continue
            table = _read(lines, joined, start, total_i)
            if table:
                return table
    return None


def _split_row(line: list[dict]):
    parens = [i for i, w in enumerate(line) if PAREN.match(w["t"])]
    if not parens:
        return None
    first = parens[0]
    last = parens[-1] if len(parens) > 1 else None
    vals = line[first + 1:last] if last else line[first + 1:]
    return line[:first], line[first], vals, (line[last] if last else None)


def _read(lines, joined, start, total_i):
    split = _split_row(lines[total_i])
    if not split:
        return None
    left, n_word, vals, wn_word = split
    cols = [w for w in vals if NUM.match(w["t"]) or w["t"] == "-"]
    if len(cols) < 2 or len(cols) != len(vals):
        return None
    centers = [_cx(w) for w in cols]
    gaps = [b - a for a, b in zip(centers, centers[1:])]
    half = max(6.0, min(gaps) / 2 if gaps else 10.0)
    label_x = min((w["x0"] for w in left if "▣" in w["t"] or "전체" in w["t"]), default=left[0]["x0"] if left else 0) - 4
    # headers: words between title and total row, right of the label zone
    head: list[list[str]] = [[] for _ in cols]
    for line in lines[start + 1:total_i]:
        for w in line:
            if w["x1"] <= n_word["x1"] + 1 or (wn_word and w["x0"] >= wn_word["x0"] - 1):
                continue
            dist = [abs(_cx(w) - c) for c in centers]
            k = min(range(len(cols)), key=dist.__getitem__)
            if dist[k] <= max(half * 1.6, (w["x1"] - w["x0"]) / 2 + 4):
                head[k].append(w["t"])
    columns = ["".join(parts) for parts in head]
    rows = []
    for line in lines[total_i:total_i + 90]:
        text = "".join(w["t"] for w in line)
        if re.match(r"^\s*\d+\.\s", " ".join(w["t"] for w in line)) or "page" in text.lower():
            break
        s = _split_row(line)
        if not s:
            continue
        lw, nw, vw, wnw = s
        label = " ".join(w["t"] for w in lw if w["x0"] >= label_x).replace("▣", "").strip()
        if not label:
            continue
        values: list[float | None] = [None] * len(cols)
        ok = True
        for w in vw:
            if not (NUM.match(w["t"]) or w["t"] == "-"):
                ok = False
                break
            k = min(range(len(cols)), key=lambda i: abs(_cx(w) - centers[i]))
            values[k] = None if w["t"] == "-" else float(w["t"])
        if not ok:
            continue
        rows.append({"label": label, "n": int(PAREN.match(nw["t"]).group(1).replace(",", "")),
                     "wn": int(PAREN.match(wnw["t"]).group(1).replace(",", "")) if wnw else None, "values": values})
    if not rows or rows[0]["label"] != "전체":
        return None
    return {"columns": columns, "rows": rows}


REG = re.compile(r"^1?\d{4,5}$")
WNUM = re.compile(r"^-?\d+(?:\.\d*)?$")


def _moe_index(texts: list[str]):
    """Index of the sampling-error cell: '±3.1', or (older sheets) the third number after the sample size."""
    k = next((i for i, t in enumerate(texts) if t.startswith("±")), None)
    if k is not None:
        return k
    for i in range(1, len(texts) - 4):
        if re.fullmatch(r"\d{3,5}", texts[i].replace(",", "")) and int(texts[i].replace(",", "")) >= 200 \
                and all(NUM.match(texts[i + j]) for j in (1, 2, 3)) and float(texts[i + 3]) < 10:
            return i + 3
    return None


def _join_pm(line: list[dict]) -> list[dict]:
    """'±' 와 숫자가 따로 떨어진 오래된 주간 PDF: '± 3.1' → '±3.1' 한 단어로."""
    out: list[dict] = []
    for w in line:
        if out and out[-1]["t"] == "±" and NUM.match(w["t"]):
            out[-1] = {**out[-1], "x1": w["x1"], "t": "±" + w["t"]}
        else:
            out.append(w)
    return out


def read_weekly(pages: list[list[dict]]) -> dict | None:
    """'선거여론조사결과 주요 데이터' (NESDC weekly summary): one row per registered national poll with the
    party-support columns. Returns {parties:[...], rows:[{reg,n,contact,response,moe,values,raw}]} or None."""
    out_rows, parties = [], None
    for words in pages:
        lines = [_join_pm(line) for line in _lines(words, tol=3.0)]
        data_idx = []
        for i, line in enumerate(lines):
            texts = [w["t"] for w in line]
            moe = _moe_index(texts)
            if moe is None or not REG.match(texts[0]):
                continue
            data_idx.append((i, moe))
        if not data_idx:
            continue
        # 기준 행: 값 칸이 모두 숫자인 행 가운데 칸이 가장 많은 행(맨 끝 값이 '0.'처럼 잘린 행도 숫자로 본다)
        good = [(i, m) for i, m in data_idx if lines[i][m + 1:] and all(WNUM.match(w["t"]) for w in lines[i][m + 1:])]
        if not good:
            continue
        first_i, first_moe = max(good, key=lambda im: (len(lines[im[0]]) - im[1], -im[0]))
        ref = lines[first_i][first_moe + 1:]
        first_i = data_idx[0][0]
        centers = [_cx(w) for w in ref]
        gaps = [b - a for a, b in zip(centers, centers[1:])]
        half = max(5.0, min(gaps) / 2 if gaps else 8.0)
        top = next((i for i, line in enumerate(lines) if any("정당지지" in w["t"] for w in line)), None)
        if parties is None and top is not None:
            head = [[] for _ in ref]
            for line in lines[top + 1:first_i]:
                for w in line:
                    if w["x1"] < ref[0]["x0"] - half * 1.5:
                        continue
                    d = [abs(_cx(w) - c) for c in centers]
                    k = min(range(len(ref)), key=d.__getitem__)
                    if d[k] <= half * 1.8:
                        head[k].append(w["t"])
            parties = ["".join(h) for h in head]
        for i, moe in data_idx:
            line = lines[i]
            texts = [w["t"] for w in line]
            try:
                n, contact, response = int(texts[moe - 3].replace(",", "")), float(texts[moe - 2]), float(texts[moe - 1])
                moe_v = float(texts[moe].lstrip("±"))
            except (ValueError, IndexError):
                continue
            vals: list[float | None] = [None] * len(ref)
            for w in line[moe + 1:]:
                if not WNUM.match(w["t"]):
                    continue
                k = min(range(len(ref)), key=lambda j: abs(_cx(w) - centers[j]))
                vals[k] = float(w["t"])
            out_rows.append({"reg": int(texts[0]), "n": n, "contact": contact, "response": response, "moe": moe_v,
                             "values": vals, "raw": " ".join(texts[1:moe - 3])})
    if not out_rows or not parties:
        return None
    return {"parties": parties, "rows": out_rows}


# ── 기관 공통 교차표 읽기(여러 조사기관 결과분석 PDF) ─────────────────────────────
# 기관마다 표 모양이 다르다: 사례수가 (1,000)·1,003·[1000] 등이고, 값은 소수/정수/퍼센트(35%)다.
# 공통점만 쓴다 — 질문 제목 줄 아래 45줄 안에 '전체' 행이 있고, 그 행에서 사례수 다음 숫자들이 값이다.
# 열 이름은 제목과 전체 행 사이 단어를 x 중심이 가장 가까운 값 열에 붙여 만든다.
COUNT = re.compile(r"^(?:\((\d{1,3}(?:,\d{3})+|\d+)\)|\[(\d{1,3}(?:,\d{3})+|\d+)\]|(\d{1,3}(?:,\d{3})+|\d+))$")
VAL = re.compile(r"^[+-]?\d+(?:\.\d+)?%?$")
TOTAL_LABEL = re.compile(r"^[■▣▩●◆\s]*전\s*체[■▣▩●◆\s]*$|^합\s*계$|^계$")
NEXT_TABLE = re.compile(r"^\s*(【\s*표|\[\s*표|<\s*표|표\s*\d+[\.\-)]|\[?문\s*\d+\]|Q\s?\d+[\.\-]|문\d+\.|교차표|\d+\.\s*\S)")


def _is_count(w: dict) -> bool:
    t = w["t"]
    m = COUNT.match(t)
    if not m:
        return False
    if (t[0] in "([" and t[-1] in ")]") or "," in t:
        return True
    return t.isdigit() and int(t) > 100


def _row_split(line: list[dict], count_x: list[float] | None = None):
    """(label words, count words, value words) — 사례수는 괄호/쉼표/100 초과 정수, 또는 전체 행의 사례수 x 위치."""
    i = 0
    while i < len(line) and not (VAL.match(line[i]["t"]) or COUNT.match(line[i]["t"]) or line[i]["t"] == "-"):
        i += 1
    label, rest = line[:i], line[i:]
    counts = []
    while rest and (_is_count(rest[0]) or (count_x and COUNT.match(rest[0]["t"]) and
                                            min(abs(_cx(rest[0]) - x) for x in count_x) < 12)):
        counts.append(rest.pop(0))
        if len(counts) == 2:
            break
    vals = []
    for w in rest:
        if VAL.match(w["t"]) or w["t"] == "-":
            vals.append(w)
        else:
            break
    return label, counts, vals


def _num(t: str):
    if t == "-":
        return None
    return float(t.rstrip("%"))


def find_tables(pages: list[list[dict]], title: re.Pattern, skip: re.Pattern | None = None, limit: int = 6) -> list[dict]:
    """제목이 맞는 교차표를 기관 형식과 무관하게 찾는다. [{title, columns, rows:[{label,n,values}]}]."""
    out = []
    for pno, words in enumerate(pages):
        lines = _lines(words)
        joined = ["".join(w["t"] for w in line) for line in lines]
        for start, text in enumerate(joined):
            if not title.search(text) or re.search(r"[·.]{6,}", text) or (skip and skip.search(text)):
                continue
            if sum(1 for w in lines[start] if VAL.match(w["t"])) >= 3:
                continue  # 숫자가 든 줄은 제목이 아니라 표의 행(예: '정당 지지도 진보당 (17) …')
            total_i = None
            for i in range(start + 1, min(start + 45, len(lines))):
                if i > start + 1 and NEXT_TABLE.match(" ".join(w["t"] for w in lines[i])) and not title.search(joined[i]):
                    break
                lab, cnt, vals = _row_split(lines[i])
                if lab and TOTAL_LABEL.match(" ".join(w["t"] for w in lab)) and cnt and len(vals) >= 2:
                    total_i = i
                    break
            if total_i is None:
                continue
            table = _read_generic(lines, start, total_i)
            if table:
                table["title"] = text
                table["page"] = pno + 1
                out.append(table)
                if len(out) >= limit:
                    return out
    return out


def _read_generic(lines, start, total_i):
    lab, cnt, vals = _row_split(lines[total_i])
    centers = [_cx(w) for w in vals]
    count_x = [_cx(w) for w in cnt]
    gaps = [b - a for a, b in zip(centers, centers[1:])]
    if not gaps or min(gaps) <= 0:
        return None
    half = max(6.0, min(gaps) / 2)
    left_edge = vals[0]["x0"] - half * 1.2
    right_edge = vals[-1]["x1"] + half * 1.2
    head: list[list[tuple[float, str]]] = [[] for _ in vals]
    for line in lines[start + 1:total_i]:
        for w in line:
            if w["x1"] < left_edge or w["x0"] > right_edge:
                continue
            dist = [abs(_cx(w) - c) for c in centers]
            k = min(range(len(vals)), key=dist.__getitem__)
            if dist[k] <= max(half * 1.4, (w["x1"] - w["x0"]) / 2 + 3):
                head[k].append((w["y0"], w["x0"], w["t"]))
    columns = ["".join(t for _, _, t in sorted(parts)) for parts in head]
    label_x = lab[0]["x0"] - 40
    rows = []
    group = ""
    for line in lines[total_i:total_i + 80]:
        text = " ".join(w["t"] for w in line)
        if rows and (NEXT_TABLE.match(text) or "page" in text.lower()):
            break
        l2, c2, v2 = _row_split(line, count_x)
        if not v2 or (not c2 and rows and len(v2) < len(vals) - 1):
            continue
        words = [w for w in l2 if w["x1"] >= label_x]
        label = " ".join(w["t"] for w in words).replace("▣", "").replace("■", "").strip()
        label = re.sub(r"^전\s+체$", "전체", label)
        if not label:
            continue
        values = [None] * len(vals)
        for w in v2:
            k = min(range(len(vals)), key=lambda i: abs(_cx(w) - centers[i]))
            if abs(_cx(w) - centers[k]) <= half * 1.6:
                values[k] = _num(w["t"])
        n = int(re.sub(r"\D", "", c2[0]["t"])) if c2 else None
        rows.append({"label": "전체" if not rows else label, "n": n, "values": values})
    if not rows:
        return None
    return {"columns": columns, "rows": rows}

