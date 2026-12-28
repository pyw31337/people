"""가족 이름 조각·이벤트 행·같은 사람 중복을 전수 집계한다 (읽기 전용).

원인 패턴: 인포박스 배우자 칸 '김유진 (2016년 결혼, 2018년 이혼)'을 괄호를
제거하기 전에 쉼표로 나누면 '김유진 (2016년 결혼'과 '2018년 이혼)' 두 행이 된다.
이 스크립트는 그 패턴이 원본 데이터 어디에 몇 건 있는지 센다.
"""
from __future__ import annotations

import collections
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EVENT_ONLY = re.compile(r"^\(?\s*\d{4}\s*년?\s*(결혼|이혼|재혼|사별|별거)?\s*\)?$")
EVENT_WORD = re.compile(r"^\(?\s*\d{4}\s*년\s*(결혼|이혼|재혼|사별|별거)")


def clean(v):
    return " ".join(v.split()) if isinstance(v, str) else ""


def kind_of(name):
    name = clean(name)
    if not name:
        return "empty"
    if EVENT_ONLY.match(name) or EVENT_WORD.match(name):
        return "event_only"
    if name.count("(") != name.count(")"):
        return "unbalanced_fragment"
    return ""


def base_name(name):
    text = re.sub(r"\s*\([^)]*\)", "", clean(name))
    text = re.sub(r"\s*\([^)]*$", "", text).strip(" ,;/)")
    return "" if kind_of(text) else text


def old_split(spouse):
    return [clean(re.sub(r"\s*\([^)]*\)", "", p))[:40] for p in re.split(r"[,;/]", spouse)]


def load(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    counts = collections.Counter()
    examples = collections.defaultdict(list)

    def note(key, example):
        counts[key] += 1
        if len(examples[key]) < 12:
            examples[key].append(example)

    # 1) 위키백과 인포박스 배우자 원문: 옛 분리 방식이 조각을 만드는가
    for path in sorted((DATA / "wikipedia").glob("[0-9a-f][0-9a-f].json")):
        for pid, rec in (load(path).get("people") or {}).items():
            spouse = ((rec or {}).get("i") or {}).get("spouse") or ""
            if not spouse:
                continue
            counts["wikipedia_spouse_people"] += 1
            bad = [n for n in old_split(spouse) if 1 < len(n) <= 40 and kind_of(n)]
            if bad:
                note("wikipedia_spouse_fragment_people", f"{pid} {spouse!r} -> {old_split(spouse)}")
                counts["wikipedia_spouse_fragment_rows"] += len(bad)

    # 2) 프로필 샤드 family/relatives
    def walk_profiles(node):
        if isinstance(node, dict):
            fam = node.get("family")
            rels = node.get("relatives")
            if isinstance(fam, dict) or isinstance(rels, list):
                names = []
                if isinstance(fam, dict):
                    for key, vals in fam.items():
                        if isinstance(vals, list):
                            names += [(key, v) for v in vals if isinstance(v, str)]
                if isinstance(rels, list):
                    names += [(str(r.get("kind")), r.get("name")) for r in rels if isinstance(r, dict)]
                if names:
                    counts["profile_family_people"] += 1
                    seen = collections.Counter(base_name(n) for _, n in names if base_name(n))
                    for key, name in names:
                        k = kind_of(name)
                        if k:
                            note(f"profile_{k}_rows", f"{node.get('id')} {node.get('name')} {key}={name!r}")
                    for base, c in seen.items():
                        if c > 1:
                            note("profile_duplicate_people", f"{node.get('id')} {node.get('name')} {base} x{c} {[n for _, n in names]}")
                            counts["profile_duplicate_extra_rows"] += c - 1
            for v in node.values():
                walk_profiles(v)
        elif isinstance(node, list):
            for v in node:
                walk_profiles(v)

    for path in sorted((DATA / "profiles").glob("[0-9a-f][0-9a-f].json")):
        walk_profiles(load(path))

    # 3) 뉴스 번들(data/nbp/x/*.json.gz) 가족 rel/L 행
    def walk_bundle(node):
        if isinstance(node, dict):
            rel, labels = node.get("rel"), node.get("L")
            if isinstance(rel, list) and isinstance(labels, dict):
                fam_rows = [r for r in rel if isinstance(r, list) and len(r) > 2 and str(r[1]).startswith("family")]
                if fam_rows:
                    counts["bundle_family_people"] += 1
                    seen = collections.Counter()
                    for r in fam_rows:
                        name = (labels.get(r[0]) or [""])[0]
                        k = kind_of(name)
                        if k:
                            note(f"bundle_{k}_rows", f"{node.get('id') or node.get('name')} {r[2]}={name!r}")
                        if base_name(name):
                            seen[base_name(name)] += 1
                    for base, c in seen.items():
                        if c > 1:
                            note("bundle_duplicate_people", f"{node.get('id') or node.get('name')} {base} x{c}")
                            counts["bundle_duplicate_extra_rows"] += c - 1
            for v in node.values():
                walk_bundle(v)
        elif isinstance(node, list):
            for v in node:
                walk_bundle(v)

    bundle_dir = DATA / "nbp" / "x"
    if bundle_dir.is_dir():
        for path in sorted(bundle_dir.glob("*.json.gz")):
            walk_bundle(load(path))

    for key in sorted(counts):
        print(f"{key}: {counts[key]}")
        for ex in examples.get(key, []):
            print(f"  예) {ex}")


if __name__ == "__main__":
    main()
