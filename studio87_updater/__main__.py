"""python3 -m studio87_updater                      opens the window
   python3 -m studio87_updater --list              prints the list in the terminal (same checks, no GUI)
   python3 -m studio87_updater studio87://open     opens the window (see docs/plugin-link.md); the same link form is what the
                                                   operating system hands over when a plugin's About page opens the updater
   --elevated-run <job> <sha256>                     internal: the one administrator helper of a batch (see elevation.py)"""
import sys

from . import APP_NAME, __version__
from . import link as LK
from .model import STATUS_TEXT
from .service import Service


def cli_list():
    svc = Service()
    rows, notice = svc.check()
    for r in rows:
        inst = r.installed.version if r.installed and r.installed.version else (r.installed.state if r.installed else "?")
        print("%-28s %-18s installed=%-14s latest=%-8s %s" % (r.product.name, r.product.kind_label, inst,
              (r.latest.version if r.latest else "-"), STATUS_TEXT[r.status]))
    if notice:
        print("\n" + ("Offline: showing the saved list." if notice == "offline" else notice))
    elif svc.newest_text():
        print("\n" + svc.newest_text())
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    link = LK.find_in_argv(argv)
    if link:                    # Windows pastes the link text into the command line, so a quote in a link could add options: ignore them all
        argv = [link]
    if "--version" in argv:
        print("%s %s" % (APP_NAME, __version__))
        return 0
    if "--list" in argv:
        return cli_list()
    if "--elevated-run" in argv:
        from . import elevation
        return elevation.helper_main(argv)
    from .gui.app import run
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
