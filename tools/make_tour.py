#!/usr/bin/env python3
"""Builds the manual's interface tour FROM THE REAL WINDOW (v0.1.2 and later).

It renders the app offscreen with recorded GitHub data, reads every control's position, label and hover-bubble text
from the widget tree (nothing about a control is typed here), draws numbered pink badges on controls and lettered teal
badges on displays, and writes docs/tour/*.png plus docs/tour/tour.json. Explanations of displays and the flow text live
in docs/tour/extra.json; the 'Under the hood' facts are computed here from the code's own constants.

Scenes: main (full window), working (Stop after this one), bars (offline bar, update-the-updater bar), and one card per
pop-up: changelog, confirm, results, settings, signin, about, firstrun.
Run: CATALOG_DIR=../catalog-branch python3 tools/make_tour.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication, QTextBrowser  # noqa: E402

from replay import STAGED, ReplayTransport, stage  # noqa: E402
from studio87_updater import backup as BK  # noqa: E402
from studio87_updater import cache as CA  # noqa: E402
from studio87_updater import paths as P  # noqa: E402
from studio87_updater import auth as AU  # noqa: E402
from studio87_updater import mode as MODE  # noqa: E402
from studio87_updater import github as GH  # noqa: E402
from studio87_updater.batch import ItemResult  # noqa: E402
from studio87_updater.gui import app as A  # noqa: E402
from studio87_updater.gui.theme import LOOKS  # noqa: E402
from studio87_updater.gui.row import ROW_H, THUMB  # noqa: E402
from studio87_updater.gui.widgets import Btn, Seg, Switch  # noqa: E402
from studio87_updater.releases import Release  # noqa: E402
from studio87_updater.service import DEFAULT_SETTINGS, Service  # noqa: E402

OUT = ROOT / "docs" / "tour"
EXTRA = json.loads((OUT / "extra.json").read_text(encoding="utf-8"))
SCALE = 1.5
PINK, TEAL = (255, 123, 177, 255), (2, 235, 186, 255)


def pump(app, n=15):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def tip_of(w):
    t = w.property("tip")
    t = t() if callable(t) else t
    return t or ""


def draw_badge(d, f, s, x, y, label, fill):
    r = int(11 * s)
    x, y = int(x * s), int(y * s)
    d.ellipse([x - r, y - r, x + r, y + r], fill=fill, outline=(0, 0, 0, 255), width=2)
    d.text((x, y), label, font=f, fill=(0, 0, 0, 255), anchor="mm")


def font_for(s):
    return ImageFont.truetype(str(A.ASSETS / "BarlowCondensed-Bold.ttf"), int(15 * s))


def build_service():
    home = Path(tempfile.mkdtemp())
    vst3 = home / "vst3"
    svc = Service(system="linux", env={"XDG_DATA_HOME": str(home / ".local" / "share"), "XDG_CACHE_HOME": str(home / ".cache")}, home=home,
                  transport=ReplayTransport(), vst3_dirs=[vst3], flatpak_probe=lambda: ("absent", set()))
    stage(vst3, svc.products)
    # one kept previous version, so the Roll back button shows on a row (an example: the same way a real update leaves one)
    old = home / "old-bundle"
    (old / "Contents").mkdir(parents=True)
    (old / "Contents" / "x.txt").write_text("example")
    svc.backups.put("catcrusher-vst", old, STAGED["catcrusher-vst"], "v" + STAGED["catcrusher-vst"], "tarball", vst3 / "Cat Crusher.vst3")
    return svc


def meta_for(scene, name):
    """Range and default for a control, from extra.json (the explanations) with code-derived values filled in."""
    return EXTRA["controls"].get(scene + "|" + name) or EXTRA["controls"].get(name) or {"range": "Click", "default": "-"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    svc = build_service()
    app = QApplication.instance() or QApplication([])
    A.load_fonts()
    win = A.MainWindow(svc)
    win.apply(1047, 1150, SCALE)
    win.show()
    root = win.root
    root.open_url = lambda u: None
    root.start_open_check()
    t0 = time.time()
    while time.time() - t0 < 20 and not (not root.checking and root.rows and root.pool.activeThreadCount() == 0):
        app.processEvents()
        time.sleep(0.03)
    pump(app)
    root.tab = "updates"
    first = next(r for r in root.rows if r.product.repo == "catcrusher-vst")
    root.toggle_select(first, True)          # shows Update selected
    root.search.setText(" ")                 # shows the clear button, filters nothing
    root.refresh_list()
    pump(app)
    S = SCALE
    f = font_for(S)
    scenes = {}

    def grab():
        pump(app, 6)
        shot = OUT / "_grab.png"
        win.grab().save(str(shot))
        return Image.open(shot).convert("RGBA")

    def box(w):
        p = w.mapTo(root, QPoint(0, 0))
        return [p.x(), p.y(), w.width(), w.height()]

    # ---------------- main window ----------------
    img = grab()
    img.convert("RGB").save(OUT / "window.png")
    row = next(rw for rw in root.allrows if rw.row is not None and rw.row.product.repo == "catcrusher-vst")
    assert row.b_roll.isVisible(), "the staged Roll back button is not showing"
    controls = []

    def add(name, w):
        controls.append({"name": name, "box": box(w), "tip": tip_of(w)})
    add("Smaller window", root.b_zoom_out)
    add("Zoom percent", root.b_zoom_fit)
    add("Larger window", root.b_zoom_in)
    add("Check for updates", root.b_check)
    add("Settings", root.b_set)
    add("About", root.b_about)
    add("Search box", root.search)
    add("Clear search", root.b_clear)
    add("Update / Install selected", root.b_sel)
    add("Update all / Install all", root.b_all)
    for k, label in (("updates", "Updates tab"), ("all", "All tab"), ("fx", "VST and FX tab"), ("synth", "Synths tab"), ("controller", "Controllers tab"),
                     ("apps", "Apps and logue tab"), ("installed", "Installed tab"), ("notinstalled", "Not installed tab")):
        add(label, root.tabs[k])
    add("Menu button", root.b_menu)
    add("Row tick box", row.check)
    add("Update / Install button", row.b_main)
    add("Changelog button", row.b_log)
    add("GitHub button", row.b_git)
    add("Roll back button", row.b_roll)
    rb = box(row)
    row2 = next(rw for rw in root.allrows if rw.row is not None and rw.row.product.repo == "KickKitten")      # this one has a New line
    r2, X, H = box(row2), rb[0] + 374, root.H
    disp_defs = EXTRA["displays"]["main"]

    def at(r, y, h, w=420):
        return [X, r[1] + y, w, h], (X - 10, r[1] + y + h // 2)
    boxes = {
        "Summary": ([46, 76, 420, 64], (46, 108)),
        "Screenshot": ([rb[0] + THUMB.x(), rb[1] + THUMB.y(), THUMB.width(), THUMB.height()], (rb[0] + THUMB.right() - 12, rb[1] + 22)),
        "Name and kind": at(rb, 9, 30), "What it is": at(rb, 43, 42), "Status and versions": at(rb, 92, 22),
        "New": at(r2, 119, 20), "Date, size and install route": at(r2, 145, 18),
        "The list": ([46, root.list_y(), root.W - 92, H - root.list_y()], (rb[0] + rb[2] // 2 + 40, H - 14)),
        "Wood sides": ([0, 0, 34, H], (17, 330)),
    }
    displays = []
    for i, d in enumerate(disp_defs):
        b, anchor = boxes[d["name"]]
        displays.append({"name": d["name"], "box": b, "text": d["text"], "letter": chr(65 + i), "anchor": list(anchor)})
    im = img.copy()
    dr = ImageDraw.Draw(im)
    for i, c in enumerate(controls, 1):
        x, y, w, h = c["box"]
        bx, by = (x + w / 2, y - 2) if w < 60 else (x + 4, y + 2)
        draw_badge(dr, f, S, bx, by, str(i), PINK)
        c["n"] = i
    for d in displays:
        draw_badge(dr, f, S, d["anchor"][0], d["anchor"][1], d["letter"], TEAL)
    im.convert("RGB").save(OUT / "window-badges.png")
    scenes["main"] = {"image": "window-badges.png", "controls": controls, "displays": displays}
    # one row crop with its own badges (the row page)
    rcrop = [int(rb[0] * S) - 4, int(rb[1] * S) - 4, int((rb[0] + row.width()) * S) + 4, int((rb[1] + ROW_H) * S) + 4]
    Image.open(OUT / "window.png").convert("RGB").crop(rcrop).save(OUT / "row.png")

    # ---------------- working (Stop after this one) ----------------
    root.search.setText("")
    root.toggle_select(first, False)
    root.installing, root.queue, root.finished = True, [r for r in root.view_rows], 1
    root.busy_text = {r.product.repo: ("Waiting...", None) for r in root.queue}
    root.busy_text["catcrusher-vst"] = ("Downloading 42%", 0.42)
    root.refresh_list()
    img = grab()
    c = [int(CHEEK_X * S) for CHEEK_X in (34,)][0]
    crop = (c, int(70 * S), int((root.W - 34) * S), int((rb[1] + 180) * S))
    sub = img.crop(crop)
    d2 = ImageDraw.Draw(sub)
    ctr = []

    def sub_add(name, w, label, off=(6, 4)):
        p = box(w)
        ctr.append({"name": name, "box": p, "tip": tip_of(w), "n": len(ctr) + 1})
        draw_badge(d2, f, S, p[0] + off[0] - 34, p[1] + off[1] - 70, str(len(ctr)), PINK)
    sub_add("Stop after this one", root.b_stop, "")
    sub_add("Update all / Install all (waiting)", root.b_all, "")
    sub_add("Row progress (status area of the row)", row, "", (364, 103))
    ctr[-1]["tip"] = EXTRA["notes"]["row_progress"]
    sub.convert("RGB").save(OUT / "working.png")
    scenes["working"] = {"image": "working.png", "controls": ctr, "displays": []}
    root.installing, root.queue, root.busy_text = False, [], {}

    # ---------------- bars: update the updater + offline ----------------
    root.self_rel = Release(tag="v9.9.9", name="Studio 87 Gear Updater v9.9.9 (example)", body="", published="2026-12-01T00:00:00Z", prerelease=True, html_url="")
    root.offline_line = "Offline, showing saved list from 2026-12-23 14:05"
    root.refresh_list()
    img = grab()
    crop = (int(34 * S), 0, int((root.W - 34) * S), int((root.list_y() + 190) * S))
    sub = img.crop(crop)
    d2 = ImageDraw.Draw(sub)
    ctr = []
    p = box(root.b_self)
    ctr.append({"name": "Update the updater", "box": p, "tip": tip_of(root.b_self), "n": 1})
    draw_badge(d2, f, S, p[0] + 6 - 34, p[1] + 4, "1", PINK)
    p = box(root.b_check)
    ctr.append({"name": "Check for updates (leaves offline mode)", "box": p, "tip": tip_of(root.b_check), "n": 2})
    draw_badge(d2, f, S, p[0] + 6 - 34, p[1] + 4, "2", PINK)
    dsp = [{"name": "New Gear Updater bar", "letter": "A", "text": EXTRA["notes"]["bar_self"], "box": [46, 148, 900, 40], "anchor": [26, 168]},
           {"name": "Offline bar", "letter": "B", "text": EXTRA["notes"]["bar_offline"], "box": [46, 196, 900, 40], "anchor": [26, 216]}]
    for dd in dsp:
        draw_badge(d2, f, S, 12, dd["anchor"][1], dd["letter"], TEAL)
    sub.convert("RGB").save(OUT / "bars.png")
    scenes["bars"] = {"image": "bars.png", "controls": ctr, "displays": dsp}
    root.self_rel = None
    root.offline_line = ""
    root.refresh_list()

    # ---------------- pop-up cards ----------------
    def card_scene(key, opener, dkeys=()):
        opener()
        pump(app, 10)
        ov = root.overlay
        img = grab()
        cx, cy = ov.card.x(), ov.card.y()
        crop = (int(cx * S) - 6, int(cy * S) - 6, int((cx + ov.card.width()) * S) + 6, int((cy + ov.card.height()) * S) + 6)
        sub = img.crop(crop)
        d3 = ImageDraw.Draw(sub)
        def spot(b):
            p = b.mapTo(ov.holder, QPoint(0, 0))
            return p.x(), p.y()
        btns = sorted([b for b in ov.holder.findChildren(Btn) + ov.holder.findChildren(Switch) if b.isVisible()], key=lambda b: (spot(b)[1] // 20, spot(b)[0]))
        ctr = []
        for b in btns:
            title = next((t for t, _, c in ov.sets if c is b or (isinstance(c, Seg) and b in c.buttons.values())), "")
            name = "%s: %s" % (title, b.text()) if title and getattr(b, "kind", "") == "seg" else title or ("Retry failed" if b.text().startswith("Retry") else b.text())
            bx, by = spot(b)
            ctr.append({"name": name, "box": [bx, by, b.width(), b.height()], "tip": tip_of(b), "n": len(ctr) + 1, "checked": b.isChecked()})
            draw_badge(d3, f, S, bx + 4 + 6 / S, by + 2 + 6 / S, str(len(ctr)), PINK)
        dsp = []
        for spec in EXTRA["displays"].get(key, []):
            kind = spec["find"]
            if kind == "browser":
                tb = ov.holder.findChildren(QTextBrowser)[0]
                bx = [tb.x(), tb.y(), tb.width(), tb.height()]
            elif kind == "sub":
                bx = [24, 54, ov.w - 48, 21]
            elif kind == "code":
                bx = [ov.code.x(), ov.code.y(), ov.code.width(), ov.code.height()]
            elif kind == "lines":
                bx = [24, 87, ov.w - 48, ov.h - 87 - 72]
            else:
                bx = [24, 20, ov.w - 48, 34]
            dsp.append({"name": spec["name"], "letter": chr(65 + len(dsp)), "text": spec["text"], "box": bx})
            draw_badge(d3, f, S, 12, bx[1] + 12, dsp[-1]["letter"], TEAL)
        sub.convert("RGB").save(OUT / (key + ".png"))
        scenes[key] = {"image": key + ".png", "controls": ctr, "displays": dsp}
        root.close_overlay()
        pump(app, 5)

    hb = next(r for r in root.rows if r.product.repo == "Meowdulator")
    card_scene("changelog", lambda: root.show_changelog(hb))
    card_scene("confirm", lambda: root.show_confirm([r for r in root.rows if r.status == "update"][:3]))
    root.last_results = [ItemResult("catcrusher-vst", "Cat Crusher", True, "Installed Cat Crusher 0.2.4. Checksums verified. The version you had is kept for Roll back.", "0.2.4"),
                         ItemResult("catspacer", "Cat Spacer", False, "Refused: the download failed (HTTP 502). The part that was downloaded is kept."),
                         ItemResult("hairball", "Hairball", False, "Skipped (stopped).", cancelled=True)]
    card_scene("results", root.show_results)
    card_scene("settings", root.show_settings)
    # sign in: a stub GitHub answer, so nothing leaves this computer
    au = svc.auth
    au.post = lambda url, data, **kw: ({"device_code": "x", "user_code": "WDJB-MJHT", "verification_uri": "https://github.com/login/device", "interval": 5, "expires_in": 900}
                                       if "device/code" in url else {"error": "authorization_pending"})
    au.sleep = lambda s_: time.sleep(0.05)

    def signin():
        root.start_signin()
        t = time.time()
        while time.time() - t < 3 and not (root.overlay is not None and root.overlay.lines and root.overlay.code is not None):
            app.processEvents()
            time.sleep(0.02)
    card_scene("signin", signin)
    root.signin_cancel = True
    card_scene("about", root.show_about)
    svc.settings.set("mode_seen", False)
    card_scene("firstrun", root.show_first_run)
    for k, sc in scenes.items():
        for c in sc["controls"]:
            m = meta_for(k, c["name"])
            c["range"], c["default"] = m["range"], m["default"]
    # settings and sign in values that come from the code itself
    st = scenes["settings"]
    for c in st["controls"]:
        if c["name"].startswith("Look: "):
            c["range"] = "One of three looks"
            c["default"] = "yes" if c["name"].endswith(LOOKS[DEFAULT_SETTINGS["theme"]]["label"]) else "no"
    # ---------------- under the hood (computed from the code) ----------------
    hood = build_hood()
    (OUT / "tour.json").write_text(json.dumps({"scenes": scenes, "hood": hood, "design": [1047, 1150], "version": __import__("studio87_updater").__version__}, indent=1))
    (OUT / "key.txt").write_text("tour v2 built from the real window by tools/make_tour.py\n")
    os.remove(OUT / "_grab.png")
    print("tour written:", {k: (len(v["controls"]), len(v["displays"])) for k, v in scenes.items()})
    win.close()


def build_hood():
    home = Path("~")
    paths = {}
    for sysname, env in (("linux", {}), ("windows", {"APPDATA": "%APPDATA%", "LOCALAPPDATA": "%LOCALAPPDATA%"}), ("macos", {})):
        paths[sysname] = (str(P.data_dir(sysname, env, home)).replace("\\", "/") if sysname != "windows" else r"%APPDATA%\Studio 87\Gear Updater",
                          str(P.cache_dir(sysname, env, home)).replace("\\", "/") if sysname != "windows" else r"%LOCALAPPDATA%\Studio 87\Gear Updater")
    mb = lambda n: "%d MB" % (n // 1048576)
    return {
        "paths": paths,
        "caps": {"saved_list": mb(CA.DEFAULT_CAP), "backups": mb(BK.DEFAULT_CAP), "zips": "%d GB" % (CA.ZIP_CAP // 2 ** 30), "zip_days": CA.ZIP_MAX_AGE // 86400},
        "downloads": {"retries": 4, "pauses": [GH_PAUSE * 2 ** i for i, GH_PAUSE in enumerate([1.5] * 4)], "timeout": GH.UrlLibTransport().timeout},
        "token": {"service": AU.SERVICE, "account": AU.ACCOUNT, "kinds": AU.KIND_TEXT},
        "status_lines": {"signed_in": ["Signed in, token stored in: %s" % v for v in AU.KIND_TEXT.values()],
                         "expired": "Your GitHub sign in expired. Please sign in again (the list works without it).",
                         "out": "Not signed in (optional). A new sign in would be kept in: <where it would go>"},
        "modes": {"labels": MODE.MODE_LABEL, "default": {s: MODE.default_mode(s) for s in ("windows", "macos", "linux")}},
        "defaults": {k: v for k, v in DEFAULT_SETTINGS.items() if k in ("theme", "bubbles", "large_text", "linux_target", "token_storage")},
    }


if __name__ == "__main__":
    main()
