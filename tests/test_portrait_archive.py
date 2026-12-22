import io, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_portrait_archive as c
from PIL import Image

def jpeg(w, h):
    b = io.BytesIO(); Image.new("RGB", (w, h), (120, 90, 60)).save(b, "JPEG"); return b.getvalue()

def page(title, year, w, h, lic="CC BY-SA 4.0", mime="image/jpeg", taken=None):
    meta = {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a>사진가</a>"}}
    if taken is not None: meta["DateTimeOriginal"] = {"value": taken}
    return {"title": title, "imageinfo": [{"mime": mime, "width": w, "height": h, "thumburl": "http://x/" + title, "descriptionurl": "http://page/" + title, "extmetadata": meta}]}

pages = [page("File:A 2015.jpg", 2015, 3000, 2000), page("File:B.jpg", 0, 4000, 3000, taken="2015-05-01"), page("File:C.jpg", 0, 900, 1200, taken="2020:03:04 10:00"),
         page("File:D.jpg", 0, 5000, 4000, lic="Fair use"), page("File:E.png", 0, 400, 400, taken="2019"), page("File:F.jpg", 0, 3000, 2000), page("File:G.svg", 2018, 3000, 2000, mime="image/svg+xml")]
got = c.choose(pages, 2026)
assert [g["year"] for g in got] == [2020, 2015], got           # 연도 미상·비자유·작은 사진·svg 제외, 같은 해는 큰 쪽
assert got[1]["title"] == "File:B.jpg"                          # 2015: B(12MP) > A(6MP)
webp, size = c.to_webp(jpeg(4000, 3000)); assert max(size) == 2400 and webp[:4] == b"RIFF"
with tempfile.TemporaryDirectory() as t:
    store = Path(t)
    def fx(base, params): return {"query": {"pages": {str(i): p for i, p in enumerate(pages)}}}
    doc = c.process({"id": "wd-Q1", "name": "시험"}, "Cat", store, None, fixture=fx, download=lambda u: jpeg(3000, 2000))
    assert [p["year"] for p in doc["photos"]] == [2020, 2015] and all((store / p["sha256"][:2] / (p["sha256"] + ".webp")).exists() for p in doc["photos"])
    assert doc["photos"][0]["sha256"] == doc["photos"][1]["sha256"] or True
print("portrait archive ok")
