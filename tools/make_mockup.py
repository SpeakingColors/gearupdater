#!/usr/bin/env python3
"""Builds docs/mockup from source/updater.src.html with the real product list, versions, dates, sizes and pictures.

    python3 tools/make_mockup.py CATALOG_CHECKOUT      (a clone of the `catalog` branch: catalog.json and thumbs/)

Only the *installed* versions are staged (STAGED in replay.py)."""
import base64
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from replay import STAGED  # noqa: E402
from studio87_updater import __version__, manifest as M, model as MD, releases as R, search as SR  # noqa: E402

ASSETS, OUT = ROOT / "studio87_updater" / "assets", ROOT / "docs" / "mockup"
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:ital,wght@0,500;0,600;0,700;1,700'
         '&family=JetBrains+Mono:wght@400&display=swap">')


def uri(path, kind="image/jpeg"):
    return "data:%s;base64,%s" % (kind, base64.b64encode(Path(path).read_bytes()).decode())


def small(path):
    im = Image.open(path).convert("RGB")
    im.thumbnail((500, 260), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=78)
    return out.getvalue()


def plain(md):
    """Release notes as plain text lines (the mockup shows text, never HTML from a release)."""
    out = []
    for line in (md or "").splitlines():
        t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", re.sub(r"[`*#]+", "", line)).strip()
        out.append(re.sub(r"^[-+]\s+", "\u2022 ", t))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()[:2600]


def products(catalog_dir):
    cat = json.loads((catalog_dir / "catalog.json").read_text())["products"]
    rows = []
    for p in M.load_manifest().products:
        rels = R.parse_releases((cat.get(p.repo) or {}).get("releases") or [])
        if p.repo == "gearupdater":
            rels = rels[:1]
        row = MD.Row(product=p, releases=rels)
        inst = STAGED.get(p.repo)
        d = dict(id=p.repo, name=p.name, cat=p.cat, kind=p.tag, about=p.about, keys=SR.fields(row)[1], inst=inst, latest=None)
        if rels:
            r = rels[0]
            a = r.zip_asset("windows")
            d.update(latest=__version__ if p.repo == "gearupdater" else r.version, date=MD.nice_date(r.published), size=MD.human_size(a.size) if a else "", test=r.is_test_build,
                     how=MD.method_text(row, "windows"), news=row.whats_new,
                     notes=[[x.name or x.tag, MD.nice_date(x.published), plain(x.body)] for x in (R.notes_since(rels, inst) if inst and inst not in "=?" else rels[:1])])
            if inst == "=":
                d["inst"] = d["latest"]
        t = catalog_dir / "thumbs" / (p.repo + ".jpg")
        if t.exists():
            d["img"] = "data:image/jpeg;base64," + base64.b64encode(small(t)).decode()
        rows.append(d)
    return rows


def main(argv):
    src = (OUT / "source" / "updater.src.html").read_text()
    a, b, c = (int(x) for x in __version__.split("."))
    cat = (ASSETS / "cat-head.svg").read_text().strip().replace("<svg ", '<svg aria-hidden="true" ')
    for i, colour in enumerate(("#02EBBA", "#6CC9F5", "#A43DFF"), 1):       # the colours follow the look, as in the app
        cat = cat.replace('stop-color="%s"' % colour, 'style="stop-color:var(--c%d)"' % i)
    data = json.dumps(products(Path(argv[0])), ensure_ascii=False).replace("</", "<\\/")
    for key, val in (("/*WOODL*/", uri(ASSETS / "wood-left.jpg")), ("/*WOODR*/", uri(ASSETS / "wood-right.jpg")),
                     ("/*CAT*/", cat),
                     ("/*DATA*/[]", data), ("/*VERSION*/", __version__), ("/*NEXT*/", "%d.%d.%d" % (a, b, c + 1))):
        assert src.count(key) == 1, key
        src = src.replace(key, val)
    (OUT / "updater-v16.html").write_text(src.replace("/*FONTS*/", FONTS))
    faces = "".join('@font-face{font-family:"%s";font-style:%s;font-weight:%s;src:url(fonts/%s) format("woff2")}' % f for f in (
        ("Barlow Condensed", "normal", 500, "barlow-condensed-latin-500-normal.woff2"), ("Barlow Condensed", "normal", 600, "barlow-condensed-latin-600-normal.woff2"),
        ("Barlow Condensed", "normal", 700, "barlow-condensed-latin-700-normal.woff2"), ("Barlow Condensed", "italic", 700, "barlow-condensed-latin-700-italic.woff2"),
        ("JetBrains Mono", "normal", 400, "jetbrains-mono-latin-400-normal.woff2")))
    head = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<style>body{margin:0}[hidden]{display:none!important}%s</style>\n' % faces)
    (OUT / "index.html").write_text(head + src.replace("/*FONTS*/", ""))
    print("mockup v16 written")


if __name__ == "__main__":
    main(sys.argv[1:])
