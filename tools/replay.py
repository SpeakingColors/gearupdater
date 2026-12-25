"""Stub transport that replays recorded public GitHub data (tools/screenshot_data). Used by the screenshot
tool and the GUI smoke test, so neither needs the network."""
import io
import json
import os
from pathlib import Path

from studio87_updater.catalog import parse_catalog
from studio87_updater.github import Response

DATA = Path(__file__).resolve().parent / "screenshot_data"
# A checkout of the `catalog` branch (catalog.json, thumbs/). With it the pictures show today's real products.
CATALOG = Path(os.environ["CATALOG_DIR"]) if os.environ.get("CATALOG_DIR") else None
# The only invented part of the pictures and of the mockup: what is installed. "=" is the newest version, "?" one that cannot be read.
STAGED = {"catcrusher-vst": "0.2.2", "KickKitten": "0.2.0", "Meowdulator": "0.5.0", "Pawltec": "0.1.0", "SupurrrSaw-VST": "0.3.3",
          "linux-ultranova-controller": "0.8.1", "Meowpoly": "?", "FatCat": "=", "catspacer": "=", "PurrOne": "=", "BlackCat": "=", "whiskerscope": "=",
          "meowbass": "=", "gearupdater": "="}


def stage(folder, products):
    """Puts empty plugin bundles with these versions in a folder; the app's own detection reads them."""
    cat = parse_catalog((CATALOG / "catalog.json").read_bytes()) if CATALOG else None
    for p in products:
        ver = STAGED.get(p.repo)
        if ver is None or p.kind == "app":
            continue
        if ver == "=":
            rels = cat.releases(p.repo) if cat else None
            ver = rels[0].version if isinstance(rels, list) and rels else "0.2.4"
        res = Path(folder) / (p.detect.get("vst3", p.name) + ".vst3") / "Contents" / "Resources"
        res.mkdir(parents=True)
        (res / "moduleinfo.json").write_text(json.dumps({"Name": p.name} if ver == "?" else {"Name": p.name, "Version": ver}))


class ReplayTransport:
    def __init__(self, files=None):
        self.files = files or {}       # url -> bytes, for downloads
        self.log = []

    def request(self, url, headers=None):
        self.log.append(url)
        if "/releases?per_page" in url:
            repo = url.split("/repos/SpeakingColors/")[1].split("/")[0]
            f = DATA / "releases" / (repo + ".json")
            if f.exists():
                return Response(200, {"etag": '"%s"' % repo, "x-ratelimit-remaining": "55"}, f.read_bytes())
            return Response(500, {}, b"{}")
        if CATALOG and "/users/SpeakingColors/repos" in url:
            return Response(200, {}, b"[]")            # nothing changed since the catalog
        if url.startswith("https://raw.githubusercontent.com/"):
            repo = url.split("/")[4]
            if CATALOG and "/catalog/" in url:
                f = CATALOG / url.split("/catalog/", 1)[1]
                return Response(200, {"etag": '"c"'}, f.read_bytes()) if f.is_file() else Response(404, {}, b"")
            f = DATA / "shots" / (repo + ".jpg")
            return Response(200, {"etag": '"s"'}, f.read_bytes()) if f.exists() else Response(404, {}, b"")
        if url in self.files:
            return Response(200, {}, self.files[url])
        return Response(404, {}, b"")

    def open_stream(self, url, headers=None):
        self.log.append(url)
        if url in self.files:
            b = self.files[url]
            return 200, {"content-length": str(len(b))}, io.BytesIO(b)
        return 404, {}, None
