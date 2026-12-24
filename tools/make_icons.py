#!/usr/bin/env python3
"""Writes the app icon (the Studio 87 cat head on dark glass with an update arrow) as svg, png, ico and icns."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studio87_updater" / "assets"
CAT = re.search(r"<svg[^>]*>(.*)</svg>", (OUT / "cat-head.svg").read_text(), re.S).group(1)      # the one drawing, see LOGO.txt
SVG = '''<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512"><defs>
<linearGradient id="a" x2="0" y2="1"><stop stop-color="#3b4252"/><stop offset="1" stop-color="#14161b"/></linearGradient>
<radialGradient id="b" cx=".2" cy=".08" r=".9"><stop stop-color="#02EBBA" stop-opacity=".16"/><stop offset="1" stop-color="#02EBBA" stop-opacity="0"/></radialGradient>
<linearGradient id="c" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".55"/><stop offset=".5" stop-color="#fff" stop-opacity=".06"/></linearGradient></defs>
<rect width="512" height="512" rx="112" fill="url(#a)"/><rect width="512" height="512" rx="112" fill="url(#b)"/>
<rect x="5" y="5" width="502" height="502" rx="107" fill="none" stroke="url(#c)" stroke-width="6"/>
<g transform="translate(256 84) scale(.9)">''' + CAT + '''</g>
<circle cx="404" cy="404" r="82" fill="#02EBBA" stroke="#14161b" stroke-width="14"/><path d="M404 446 V362 M368 396 L404 360 L440 396" stroke="#04201a" stroke-width="24" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icon.svg").write_text(SVG)
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    _app = QGuiApplication.instance() or QGuiApplication([])      # Qt needs one while it paints
    img = QImage(512, 512, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    QSvgRenderer(QByteArray(SVG.encode())).render(p)
    p.end()
    img.save(str(OUT / "icon.png"))
    from PIL import Image
    im = Image.open(OUT / "icon.png").convert("RGBA")
    im.save(OUT / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    im.save(OUT / "icon.icns")
    print("icons written to", OUT)


if __name__ == "__main__":
    sys.exit(main())
