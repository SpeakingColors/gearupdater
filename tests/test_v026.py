"""v0.2.6: the window size comes back, the menus, Keep installers, and helper programs that belong to a product."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_gui_v012 import HAVE_QT, GuiV012

from studio87_updater import install as INS
from studio87_updater import paths as P


class Done:
    def __init__(self, code=0, out="done"):
        self.returncode, self.stdout, self.stderr = code, out, ""


class Core(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.t, True)

    def test_helper_only_when_needed(self):
        (self.t / "linux").mkdir()
        f = self.t / "linux" / "UltraNova-USB-Helper"
        f.write_bytes(b"x")
        repo = "linux-ultranova-controller"
        self.assertEqual(INS.helper_for(repo, "linux", self.t, "7.3.9-ogc1.1.fc45.x86_64")[0], f)
        self.assertIsNone(INS.helper_for(repo, "linux", self.t, "7.4.0"))
        self.assertIsNone(INS.helper_for(repo, "linux", self.t, "8.0.1"))
        self.assertIsNone(INS.helper_for(repo, "windows", self.t, "7.3.9"))
        self.assertIsNone(INS.helper_for("hairball", "linux", self.t, "7.3.9"))
        f.unlink()
        self.assertIsNone(INS.helper_for(repo, "linux", self.t, "7.3.9"))

    def test_helper_result(self):
        f = self.t / "h"
        f.write_bytes(b"x")
        seen = []
        ok = INS.run_helper((f, "USB helper"), lambda cmd, **k: seen.append(cmd) or Done())
        self.assertEqual(seen[0][-2:], [str(f), "--install"])
        self.assertIn("installed too", ok)
        self.assertIn("not ready yet: enter your password", INS.run_helper((f, "USB helper"), lambda cmd, **k: Done(1, "failed: enter your password")))

        def broken(cmd, **k):
            raise subprocess.TimeoutExpired(cmd, 1)
        self.assertIn("not ready yet", INS.run_helper((f, "USB helper"), broken))

    def test_downloads_folder(self):
        self.assertEqual(P.downloads_dir("linux", {}, self.t), self.t / "Downloads")
        (self.t / ".config").mkdir()
        (self.t / ".config" / "user-dirs.dirs").write_text('# x\nXDG_DOWNLOAD_DIR="$HOME/T\u00e9l\u00e9chargements"\n', encoding="utf-8")
        self.assertEqual(P.downloads_dir("linux", {}, self.t), self.t / "T\u00e9l\u00e9chargements")
        self.assertEqual(P.downloads_dir("windows", {}, self.t), self.t / "Downloads")

    def test_zip_deleted_or_kept(self):
        for keep in (None, self.t / "kept"):
            inst = INS.Installer(None, None, "linux", self.t / "w", self.t / "v", self.t / "g", keep_dir=keep)
            z = self.t / "zips" / "a-v1" / "A.zip"
            z.parent.mkdir(parents=True)
            z.write_bytes(b"zip")
            inst._drop_zip(z)
            self.assertFalse(z.parent.exists())
            self.assertEqual((self.t / "kept" / "A.zip").exists(), keep is not None)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class Window(GuiV012):
    def again(self):
        win = self.A.MainWindow(self.svc, (3000, 2400))
        self.addCleanup(win.close)
        return win

    def test_size_comes_back(self):
        self.make()
        a = self.again()
        a.apply(1200, 900, .8)
        a.close()
        b = self.again()
        self.assertEqual((b.LW, b.LH, round(b.s, 3), b.width(), b.height()), (1200, 900, .8, 960, 720))
        small = self.A.MainWindow(self.svc, (800, 600))          # a smaller screen: the same shape, made to fit
        self.assertLessEqual(small.width(), 800)
        self.assertLessEqual(small.height(), 600)
        self.svc.settings.data["window"] = [1200, 1000, 1.0]      # almost as tall as the screen: nothing to shrink
        tall = self.A.MainWindow(self.svc, (1920, 1040))
        self.assertEqual((tall.width(), tall.height()), (1200, 1000))

    def test_maximized_stays_on_the_screen_and_comes_back(self):
        from PySide6.QtCore import Qt
        self.make()
        a = self.again()
        a.apply(1200, 900, .8)
        a.show()
        a.resize(1400, 836)                    # Wayland gives the size first and says "maximized" afterwards
        self.assertEqual((a.width(), a.height()), (1400, 836))
        a.big = lambda: True                   # resize() in a test takes the maximized flag away, a desktop does not
        for w, h in ((1400, 836), (2076, 1100), (3840, 2100), (3440, 1300), (900, 1700)):
            a.resize(w, h)
            self.assertEqual((a.width(), a.height()), (w, h), "the window never grows past the size the desktop gave it")
            self.assertAlmostEqual(a.LW * a.s, w, delta=2)
            self.assertAlmostEqual(a.LH * a.s, h, delta=2)
        a.zoom(.1)
        self.assertEqual((a.width(), a.height()), (900, 1700))
        del a.big
        a.setWindowState(Qt.WindowState.WindowMaximized)
        a.close()
        self.assertEqual(self.svc.settings["window"], [1200, 900, .8])
        self.assertTrue(self.svc.settings["maximized"])
        b = self.again()
        b.open()
        self.assertTrue(b.isMaximized())
        b.setWindowState(Qt.WindowState.WindowNoState)
        self.assertEqual((b.LW, b.LH, b.width(), b.height()), (1200, 900, 960, 720))
        b.close()
        self.assertFalse(self.svc.settings["maximized"])

    def test_damaged_size_is_ignored(self):
        self.make()
        for bad in (None, 5, "x", [1], ["a", 1, 1], [0, 0, 0], [float("nan"), 900, 1]):
            self.svc.settings.data["window"] = bad
            w = self.again()
            self.assertEqual((w.LW, w.LH), (self.A.DW, self.A.DH), bad)

    def test_menus(self):
        win = self.make()
        root, m = self.open_and_check(), win.menus
        self.assertFalse(m.native)
        self.assertTrue(root.b_menu.isVisibleTo(root))
        self.assertEqual([t.title() for t in m.top], ["File", "Edit", "View", "Product", "Help"])
        m.tabs["all"].trigger()
        self.assertEqual(root.tab, "all")
        self.assertFalse(m.one[0].isEnabled())
        m.sel_all.trigger()
        self.assertGreater(len(root.selected), 1)
        m.sel_none.trigger()
        self.assertFalse(root.selected)
        r = next(r for r in root.rows if r.can_install)
        root.toggle_select(r, True)
        self.assertTrue(m.one[0].isEnabled())
        self.assertIn(r.product.name, m.one[0].text())
        m.one[0].trigger()
        self.assertIsNotNone(root.overlay)
        self.assertFalse(root.installing)                        # the menu asks first, like the button
        root.close_overlay()
        before = bool(self.svc.settings["large_text"])
        m.large.trigger()
        self.assertEqual(self.svc.settings["large_text"], not before)
        self.assertEqual(m.large.isChecked(), not before)
        keys = [a.shortcut().toString() for a in m.all if not a.shortcut().isEmpty()]
        self.assertEqual(len(keys), len(set(keys)))


for name in [n for n in dir(GuiV012) if n.startswith("test")]:   # only its helpers are wanted here
    setattr(Window, name, None) if name not in Window.__dict__ else None

if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    unittest.main()
