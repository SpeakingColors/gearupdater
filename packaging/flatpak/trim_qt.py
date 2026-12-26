"""Copies only the parts of Qt this app uses from the unpacked PySide6 wheels: trim_qt.py FROM TO.

Qt is bundled (not taken from a shared runtime) so an update of somebody else's package can never stop the app from starting."""
import shutil
import sys
from pathlib import Path

MODULES = ("Core", "Gui", "Widgets", "Network", "Svg", "DBus")
LIBS = MODULES + ("XcbQpa", "WaylandClient", "WlShellIntegration", "OpenGL", "WaylandEglClientHwIntegration")
PLUGINS = ("platforms/libqwayland*", "platforms/libqxcb*", "platforms/libqoffscreen*", "wayland-decoration-client/*", "wayland-graphics-integration-client/*", "wayland-shell-integration/*", "xcbglintegrations/*", "platforminputcontexts/lib[ci]*",
           "platformthemes/libqxdgdesktopportal*", "imageformats/libqjpeg*", "imageformats/libqsvg*", "iconengines/*")


def trim(src, dst):
    src, dst = Path(src), Path(dst)
    q, out = src / "PySide6", dst / "PySide6"
    keep = [*q.glob("*.py"), *q.glob("support/**/*.py"), *q.glob("libpyside6.abi3.so*")]
    for m in MODULES:
        keep.append(q / ("Qt%s.abi3.so" % m))
    for m in LIBS:
        keep += sorted(q.glob("Qt/lib/libQt6%s.so*" % m))
    keep += sorted(q.glob("Qt/lib/libicu*"))
    for p in PLUGINS:
        found = sorted(q.glob("Qt/plugins/" + p))
        if not found:
            print("note: nothing matches", p)
        keep += found
    for f in keep:
        to = out / f.relative_to(q)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)
    shutil.copytree(src / "shiboken6", dst / "shiboken6", dirs_exist_ok=True)
    for info in src.glob("*.dist-info"):                    # the licences travel with it
        shutil.copytree(info, dst / info.name, dirs_exist_ok=True)


if __name__ == "__main__":
    trim(*sys.argv[1:3])
