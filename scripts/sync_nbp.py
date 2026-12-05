#!/usr/bin/env python3
"""Pull the NewsBoard person-page design standard into assets/nbp and re-apply Let's People's hooks.

NewsBoard (assets/nbp) is the design standard. Run:  python3 scripts/sync_nbp.py [--source DIR]
Without --source the files come from github.com/pyw31337/news (main). The hooks below let the page
take its data bundle, site name and extra sections from js/people-nbp.js; an anchor that no longer
matches stops the sync so nothing is silently dropped."""
import argparse
import pathlib
import sys
import urllib.request

FILES = ("tokens.css", "components.css", "icons.js", "lib.js", "person.js")
RAW = "https://raw.githubusercontent.com/pyw31337/news/main/assets/nbp/"
DEST = pathlib.Path(__file__).resolve().parent.parent / "assets" / "nbp"

HOOKS = [
    ("""    if (!id && qs.get('n')) id = (await NB.load(B0 + 'data/p/names.json'))[qs.get('n')];
    if (!id) return fail();
    var B = (await NB.load(`${B0}data/p/x/${String(await shard(id, 256)).padStart(3, '0')}.json`))[id];
""", """    if (window.NB_BUNDLE) { var B = await window.NB_BUNDLE(id, qs); }
    else {
    if (!id && qs.get('n')) id = (await NB.load(B0 + 'data/p/names.json'))[qs.get('n')];
    if (!id) return fail();
    var B = (await NB.load(`${B0}data/p/x/${String(await shard(id, 256)).padStart(3, '0')}.json`))[id];
    }
"""),
    ("document.title = `${nm} · NewsBoard`;", "document.title = `${nm} · ${window.NB_SITE || 'NewsBoard'}`;"),
    ('href="${B0}people">화제 인물 보기', 'href="${window.NB_HOME || B0 + \'people\'}">${window.NB_HOME ? \'인물 찾기\' : \'화제 인물 보기\'}'),
    ("<h1>인물을 찾지 못했어요</h1>", "<h1>${window.NB_FAIL_TEXT || '인물을 찾지 못했어요'}</h1>"),
    ("  app.innerHTML = top + (SEC.length", "  if (window.NB_EXTRA) { for (const x of await window.NB_EXTRA(B, NB)) add(x.id, x.title, x.icon, x.count, x.html); }\n  app.innerHTML = top + (SEC.length"),
]


def fetch(name, source):
    if source:
        return (pathlib.Path(source) / name).read_text(encoding="utf-8")
    with urllib.request.urlopen(RAW + name, timeout=60) as response:
        return response.read().decode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", help="local NewsBoard assets/nbp directory")
    args = parser.parse_args()
    texts = {name: fetch(name, args.source) for name in FILES}
    person = texts["person.js"]
    for old, new in HOOKS:
        if old not in person:
            sys.exit(f"person.js changed upstream; update the hook for: {old[:60]!r}")
        person = person.replace(old, new, 1)
    texts["person.js"] = person
    DEST.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (DEST / name).write_text(text, encoding="utf-8")
    print("synced", ", ".join(FILES))


if __name__ == "__main__":
    main()
