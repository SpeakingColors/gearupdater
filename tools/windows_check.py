#!/usr/bin/env python3
"""Runs on a real Windows machine (CI): installs two real plugins the way the window does, in both install modes.

It counts how often the administrator helper is started (must be once per batch), and starts it without the UAC prompt,
because nobody can click there. Everything after that click is the real thing: job file, protected copy, SHA256, Setup.exe."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from studio87_updater import batch as BA, elevation as EL, installed as I, model as MD  # noqa: E402
from studio87_updater.service import Service  # noqa: E402

WANT = ("PunchPaw", "FatCat")


def main():
    starts = []

    def launcher(exe, params):
        starts.append(params)
        r = subprocess.run('"%s" %s' % (exe, params), cwd=ROOT)
        print("helper finished with code", r.returncode)
        return True
    folder = Path(os.environ["CommonProgramFiles"]) / "VST3"
    for mode in ("all-users", "just-me"):
        starts.clear()
        home = Path(tempfile.mkdtemp())
        svc = Service(env={**os.environ, "APPDATA": str(home / "r"), "LOCALAPPDATA": str(home / "l")}, home=home)
        svc.settings.set("install_mode", mode)
        rows, notice = svc.check()
        rows = [r for r in rows if r.product.repo in WANT]
        assert len(rows) == 2, notice
        inst = svc.installer()
        inst.backend = EL.WindowsBackend(launcher=launcher, admin=lambda: False)
        res = BA.run_batch(inst, rows)
        for r in res:
            print(mode, r.name, r.ok, r.message)
        assert all(r.ok for r in res) and len(starts) == 1, starts
        for r in rows:
            assert list(folder.glob("%s*.vst3" % r.product.detect.get("vst3", r.product.name))), sorted(p.name for p in folder.iterdir())
        found = I.read_inno_uninstall()
        svc.refresh_local()
        print({r.product.name: (svc.installed_for(r.product).version, r.latest.version) for r in rows}, len(found), "entries in Windows")
        assert all(MD.compute_status(r.product, r.releases, svc.installed_for(r.product)) == MD.CURRENT for r in rows)
    left = [p for p in (Path(os.environ["SystemRoot"]) / "Temp").glob("studio87-*")]
    assert not left, left
    print("Windows check passed: one helper start per batch, nothing left behind")


if __name__ == "__main__":
    main()
