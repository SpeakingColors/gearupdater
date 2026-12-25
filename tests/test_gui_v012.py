"""Window tests for v0.1.2 (offscreen Qt, stub GitHub): offline bar and disabled installs, results list with Retry failed,
Roll back, studio87:// links, one instance, Settings, and the update-the-updater bar."""
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

from helpers import make_release_zip, make_vst3_tar  # noqa: E402


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class GuiV012(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, files=None, staged=None):
        from replay import ReplayTransport
        from studio87_updater.gui import app as A
        from studio87_updater.service import Service
        home = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, home, True)
        vst3 = home / ".vst3"
        for name, ver in (staged or {}).items():
            r = vst3 / (name + ".vst3") / "Contents" / "Resources"
            r.mkdir(parents=True)
            (r / "moduleinfo.json").write_text(json.dumps({"Version": ver}))
        self.transport = ReplayTransport(files)
        svc = Service(system="linux", env={"XDG_DATA_HOME": str(home / "d"), "XDG_CACHE_HOME": str(home / "c")}, home=home,
                      transport=self.transport, flatpak_probe=lambda: ("absent", set()))
        svc.settings.set("token_storage", "session")
        A.load_fonts()
        win = A.MainWindow(svc)
        self.addCleanup(win.close)
        win.show()
        self.home, self.svc, self.win, self.A = home, svc, win, A
        return win

    def pump(self, cond, secs=15):
        t0 = time.time()
        while time.time() - t0 < secs:
            self.app.processEvents()
            if cond():
                return True
            time.sleep(0.02)
        return False

    def open_and_check(self):
        root = self.win.root
        root.start_open_check()
        self.assertTrue(self.pump(lambda: not root.checking and root.rows and root.pool.activeThreadCount() == 0))
        return root

    def hb_zip(self, tag="v0.1.1"):
        data = json.loads((ROOT / "tools" / "screenshot_data" / "releases" / "hairball.json").read_text())
        name = "Hairball-%s.zip" % tag
        url = next(a["browser_download_url"] for r in data if r["tag_name"] == tag for a in r["assets"] if a["name"] == name)
        z = make_release_zip(top="Hairball-" + tag, files={"linux/Hairball-linux-vst3.tar.gz": make_vst3_tar("Hairball.vst3", b"NEW", tag.lstrip("v")),
                                                           "INSTALL.txt": b"x"})
        return url, z

    # ---- offline ---------------------------------------------------------
    def test_offline_bar_and_install_buttons_disabled_with_a_tooltip(self):
        self.make(staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        self.assertEqual(root.offline_line, "")
        self.assertEqual(root.bars(), [])
        from studio87_updater.github import Offline

        def down(*a, **k):
            raise Offline("no network")
        self.transport.request = down
        self.transport.open_stream = down
        self.svc.client.t = self.transport
        self.svc.catalog = None
        root.start_check()
        self.assertTrue(self.pump(lambda: not root.checking and root.pool.activeThreadCount() == 0))
        self.assertTrue(self.svc.offline)
        self.assertTrue(root.offline_line.startswith("Offline, showing saved list"), root.offline_line)
        self.assertEqual(root.bars(), ["offline"])
        self.assertEqual(root.list_y(), self.A.LIST_Y + self.A.BAR_H)
        root.set_tab("all")
        rw = next(r for r in root.allrows if r.row is not None and r.row.product.name == "Hairball")
        self.assertFalse(rw.b_main.isEnabled(), "Update is disabled while offline")
        self.assertIn("Offline", rw.main_tip())
        self.assertFalse(root.b_all.isEnabled())
        self.assertFalse(self.win.grab().isNull())
        # a finished download of the newest zip makes the button work offline
        row = rw.row
        zp = self.svc.installer().zip_path_for(row.product, row.latest, row.latest.zip_asset())
        zp.parent.mkdir(parents=True)
        zp.write_bytes(b"x" * row.latest.zip_asset().size)
        rw.refresh_buttons()
        self.assertTrue(rw.b_main.isEnabled())

    # ---- results list and retry ------------------------------------------
    def test_update_all_shows_a_result_per_product_and_retry_failed(self):
        url, z = self.hb_zip()
        self.make(files={url: z}, staged={"Hairball": "0.1.0", "Whisker Scope": "0.1.0"})
        root = self.open_and_check()
        root.set_tab("all")
        rows = [r for r in root.rows if r.product.name in ("Hairball", "Whisker Scope") and r.status == "update"]
        self.assertEqual(len(rows), 2)
        hb = next(r for r in rows if r.product.name == "Hairball")
        hb.releases[0].zip_asset().sha256 = hashlib.sha256(z).hexdigest()
        root.run_queue(rows)
        self.assertTrue(self.pump(lambda: not root.installing and root.overlay is not None))
        self.assertEqual(root.overlay.title, "Results")
        res = {r.repo: r for r in root.last_results}
        self.assertEqual(len(res), 2)
        self.assertTrue(res[hb.product.repo].ok, "one failing product did not stop the other")
        other = next(r for r in rows if r is not hb)
        self.assertFalse(res[other.product.repo].ok)
        self.assertIn("1 done, 1 did not finish", root.overlay.sub)
        self.assertFalse(root.overlay.grab().isNull())
        root.close_overlay()
        root.retry_failed()
        self.assertTrue(root.installing, "Retry failed runs only the failed product again")
        self.assertEqual([r.product.repo for r in root.queue], [other.product.repo])
        self.assertTrue(self.pump(lambda: not root.installing))

    # ---- roll back -------------------------------------------------------
    def test_roll_back_button_after_an_update(self):
        url, z = self.hb_zip()
        self.make(files={url: z}, staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        root.set_tab("all")
        hb = lambda: next(rw for rw in root.allrows if rw.row is not None and rw.row.product.name == "Hairball")
        row = hb().row
        row.releases[0].zip_asset().sha256 = hashlib.sha256(z).hexdigest()
        self.assertFalse(hb().b_roll.isVisibleTo(root), "no Roll back before there is something to roll back to")
        hb().b_main.click()
        self.assertTrue(self.pump(lambda: not root.installing and "Installed" in hb().message))
        self.assertIn("Roll back", hb().message)
        self.assertTrue(hb().b_roll.isVisibleTo(root))
        hb().b_roll.click()
        self.app.processEvents()
        info = json.loads((self.home / ".vst3" / "Hairball.vst3" / "Contents" / "Resources" / "moduleinfo.json").read_text())
        self.assertEqual(info["Version"], "0.1.0")
        self.assertEqual(row.status, "update", "back on the old version, the update is offered again")
        self.assertFalse(hb().b_roll.isVisibleTo(root))

    # ---- links -----------------------------------------------------------
    def test_link_jumps_to_the_product_and_ignores_everything_else(self):
        self.make(staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        root.set_tab("fx")
        root.search.setText("zzzz")
        self.app.processEvents()
        root.handle_link("studio87://open?product=hairball")
        self.assertEqual(root.tab, "all")
        self.assertEqual(root.search.text(), "")
        self.assertEqual(root.focus_repo, next(p.repo for p in self.svc.products if p.name == "Hairball"))
        self.assertFalse(self.win.grab().isNull())
        before = (root.tab, root.focus_repo)
        root.set_tab("fx")
        for bad in ("studio87://open?product=NoSuchThing", "studio87://evil", "http://open?product=Hairball", "rm -rf /", "", None):
            root.handle_link(bad)
        self.assertEqual(root.tab, "fx", "an invalid or unknown link changes nothing")
        self.assertIsNone(root.focus_repo)
        root.handle_link("studio87://open")
        self.assertEqual(root.tab, "fx", "plain open only brings the window forward")
        self.assertIsNotNone(before)

    def test_link_that_arrives_before_the_list_is_remembered(self):
        self.make(staged={"Hairball": "0.1.0"})
        root = self.win.root
        self.assertEqual(root.rows, [])
        root.handle_link("studio87://open?product=hairball")
        self.assertEqual(root.pending_link, "studio87://open?product=hairball")
        root.start_open_check()
        self.assertTrue(self.pump(lambda: not root.checking and root.rows and root.pool.activeThreadCount() == 0))
        self.assertIsNone(root.pending_link)
        self.assertIsNotNone(root.focus_repo)

    def test_second_start_hands_its_link_to_the_running_window(self):
        from studio87_updater.gui import single
        name = "studio87-test-%d" % os.getpid()
        got = []
        rec = single.Receiver(name)
        self.assertTrue(rec.ok)
        rec.got.connect(got.append)
        self.assertTrue(single.send("studio87://open?product=PurrOne", name))
        self.assertTrue(self.pump(lambda: bool(got), 5))
        self.assertEqual(got, ["studio87://open?product=PurrOne"])
        self.assertFalse(single.send("focus", "studio87-nobody-home-%d" % os.getpid(), timeout=100), "nothing listening: this process becomes the window")

    # ---- settings and the update-the-updater bar -------------------------
    def test_settings_shows_token_storage_cache_and_backup_controls(self):
        self.make()
        root = self.open_and_check()
        root.show_settings()
        self.app.processEvents()
        from studio87_updater.gui.widgets import Btn
        texts = [b.text() for b in root.overlay.holder.findChildren(Btn)]
        self.assertEqual(sum(1 for t in texts if t.startswith("Clear ")), 2, "one for the saved list, one for kept previous versions")
        self.assertIn("This session only", texts)
        self.assertIn("GitHub account", [t for t, _, _ in root.overlay.sets])
        self.assertFalse(root.overlay.grab().isNull())
        self.svc.backups.base.mkdir(parents=True, exist_ok=True)
        (self.svc.backups.base / "junk").write_bytes(b"x" * 10)
        for i in range(2):                              # both clear buttons work and the panel is shown again
            [b for b in root.overlay.holder.findChildren(Btn) if b.text().startswith("Clear ")][i].click()
            self.app.processEvents()
        self.assertEqual(self.svc.backups.total_size(), 0)
        self.assertEqual(self.svc.caches.size(), 0)

    def test_update_the_updater_bar(self):
        from studio87_updater import releases as R
        from helpers import release_json
        self.make()
        root = self.open_and_check()
        base = root.list_y()
        root.self_rel = R.parse_release(release_json("v9.9.9", [("Studio87-Gear-Updater-v9.9.9.zip", b"z")]))
        root.refresh_list()
        self.assertEqual(root.bars(), ["self"])
        self.assertEqual(root.list_y(), base + self.A.BAR_H)
        self.assertTrue(root.b_self.isVisibleTo(root))
        self.assertTrue(root.b_self.isEnabled())
        self.assertFalse(self.win.grab().isNull())
        from studio87_updater import manifest as M
        from studio87_updater import model as MD
        me = MD.Row(M.Product(repo="gearupdater", name="Studio 87 Gear Updater", kind="app", install={"linux": "flatpak-app"}))
        started = []
        root.start_self_update = lambda: started.append(1)
        root.update_rows([MD.Row(me.product, releases=[root.self_rel], status=MD.UPDATE)])
        self.assertEqual(started, [1], "Update on its own row uses the updater's own way")
        self.assertFalse(root.installing, "the updater never installs itself through the normal queue")

    def test_the_updater_knows_its_own_version_and_goes_last_in_update_all(self):
        from studio87_updater import __version__
        from studio87_updater import manifest as M
        from studio87_updater import model as MD
        from studio87_updater import releases as R
        from helpers import release_json
        url, z = self.hb_zip()
        self.make(files={url: z}, staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        product = next(p for p in M.load_manifest().products if p.repo == "gearupdater")
        self.assertEqual(self.svc.installed_for(product).version, __version__)
        rel = R.parse_release(release_json("v9.9.9", [("Studio87-Gear-Updater-v9.9.9.zip", b"z")]))
        me = MD.Row(product, releases=[rel], installed=self.svc.installed_for(product))
        me.status = MD.compute_status(product, me.releases, me.installed)
        self.assertEqual((me.status, me.can_install), (MD.UPDATE, True))
        root.self_rel, started = rel, []
        root.start_self_update = lambda: started.append(root.installing)
        hb = next(r for r in root.rows if r.product.name == "Hairball")
        for good in (False, True):                      # first the zip does not match: the updater stays open for the result list
            if good:
                hb.releases[0].zip_asset().sha256 = hashlib.sha256(z).hexdigest()
            root.run_queue([me, hb])
            self.assertEqual([r.product.repo for r in root.queue], ["hairball"])
            self.assertTrue(self.pump(lambda: not root.installing))
            self.assertEqual(started, [False] if good else [], [r.message for r in root.last_results])

    def test_self_update_flow_linux_instructs_and_failure_keeps_working(self):
        from studio87_updater import releases as R
        from studio87_updater import selfupdate as SU
        from helpers import release_json
        self.make()
        root = self.open_and_check()
        root.self_rel = R.parse_release(release_json("v9.9.9", [("Studio87-Gear-Updater-v9.9.9.zip", b"z")]))
        root.refresh_list()
        real = SU.prepare
        try:
            def boom(*a, **k):
                raise SU.INS.InstallError("download failed")
            SU.prepare = boom
            root.start_self_update()
            self.assertTrue(self.pump(lambda: "could not be updated" in root.status, 10))
            self.assertIn("keeps working", root.status)
            self.assertFalse(root.self_busy)
            plan = SU.SelfPlan("instruct", self.home / "new.flatpak", "9.9.9", "Run this in a terminal.", "flatpak install --user new.flatpak")
            SU.prepare = lambda *a, **k: plan
            root.start_self_update()
            self.assertTrue(self.pump(lambda: getattr(root, "overlay", None) is not None, 10))
            self.assertIn("9.9.9", root.overlay.sub)
            self.assertIn("flatpak install --user", str(root.overlay.lines))
            self.assertFalse(root.self_busy)
        finally:
            SU.prepare = real

    def test_about_shows_the_version_and_there_is_no_footer(self):
        from studio87_updater import __version__
        self.make()
        root = self.open_and_check()
        root.show_about()
        self.assertIn(__version__, root.overlay.sub)
        self.assertEqual(root.scroll.geometry().bottom() + 1, root.H, "the list runs to the bottom of the window")

    # ---- v0.2.0 ----------------------------------------------------------
    def test_every_panel_fits_the_smallest_window_in_every_look_and_text_size(self):
        self.make(staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        ups = [r for r in root.rows if r.can_install]
        for system in ("linux", "windows", "macos"):
            self.svc.system = system
            for large in (False, True):
                self.svc.settings.set("large_text", large)
                for look in ("navy", "soda", "purr"):
                    root.set_look(look)
                    self.win.apply(960, 760, 1.0)
                    self.svc.settings.set("mode_seen", False)
                    for show in (root.show_settings, root.show_about, lambda: root.show_confirm(ups * 3), lambda: root.show_changelog(ups[0]), lambda: (root.close_overlay(), root.show_first_run())):
                        show()
                        c = root.overlay.card
                        self.assertTrue(c.top() >= 0 and c.bottom() < root.H and c.left() > root.CHEEK, (root.overlay.title, c))
                        for b in root.overlay.left + root.overlay.right:
                            self.assertTrue(0 <= b.x() and b.geometry().right() < root.overlay.w, b.text())
                    root.close_overlay()
        self.svc.system = "linux"

    def test_header_summary_and_tabs_never_overlap(self):
        self.make(staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        root.toggle_select(next(r for r in root.rows if r.can_install), True)
        for w in (960, 1047, 1500):
            self.win.apply(w, 900, 1.0)
            line = [root.b_zoom_out, root.b_zoom_fit, root.b_zoom_in, root.b_check, root.b_set, root.b_about]
            for group in (line, [root.search, root.b_sel, root.b_all], list(root.tabs.values())):
                for a, b in zip(group, group[1:]):
                    self.assertLessEqual(a.geometry().right(), b.x(), (w, b))
                self.assertLessEqual(group[-1].geometry().right(), w - 46)
            self.assertGreater(root.head_w, 200)
            self.assertGreater(root.zoom_box.x(), 46 + 60 + 160, "the title keeps its place")
            for b in root.tabs.values():
                self.assertGreaterEqual(b.width(), b.natural(4), b.text())

    def test_keys_scroll_find_and_close(self):
        self.make()
        root = self.open_and_check()
        root.set_tab("all")
        bar = root.scroll.verticalScrollBar()
        root.key("pgdn")
        self.assertGreater(bar.value(), 400)
        root.key("end")
        self.assertEqual(bar.value(), bar.maximum())
        root.key("home")
        self.assertEqual(bar.value(), 0)
        root.show_settings()
        root.key("pgdn")                                # nothing to scroll in there: no error, the list stays
        self.assertEqual(bar.value(), 0)
        root.key("escape")
        self.assertIsNone(root.overlay)
        root.search.setText("hair")
        self.assertTrue(root.b_clear.isVisibleTo(root))
        root.key("escape")
        self.assertEqual(root.search.text(), "")

    def test_names_and_messages_in_results_are_text_not_html(self):
        from studio87_updater.batch import ItemResult
        self.make()
        root = self.open_and_check()
        root.last_results = [ItemResult("x", "A<b>", False, "Refused: <img src=x> & co")]
        root.show_results()
        self.assertIn("Refused: <img src=x> & co", root.overlay.browser.toPlainText())

    def test_the_sign_in_code_can_be_selected_and_copied(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.make()
        root = self.open_and_check()
        opened = []
        root.open_url = opened.append
        root.show_signin(["Asking GitHub for a code..."])
        root.on_signin("code", "WDJB-MJHT", "https://github.com/login/device")
        ov = root.overlay
        self.app.processEvents()
        self.assertEqual(opened, [], "the browser never covers the code before it is copied")
        self.assertEqual(ov.code.text(), "WDJB-MJHT")
        self.assertTrue(ov.code.isReadOnly())
        QTest.mouseClick(ov.code, Qt.MouseButton.LeftButton, pos=QPoint(300, 30))
        self.assertEqual(ov.code.selectedText(), "WDJB-MJHT")
        clip = QApplication.clipboard()
        ov.code.copy()
        self.assertEqual(clip.text(), "WDJB-MJHT")
        clip.setText("")
        b = {x.text(): x for x in ov.left + ov.right}
        b["Copy code"].click()
        self.assertEqual(clip.text(), "WDJB-MJHT")
        clip.setText("")
        b["Copy and open GitHub"].click()
        self.assertEqual((clip.text(), opened), ("WDJB-MJHT", ["https://github.com/login/device"]))

    def reachable(self, root):
        """Every visible, enabled button must be the thing under the mouse at its own middle, not hidden below something."""
        from studio87_updater.gui.widgets import Btn, Check, Switch
        view = root.scroll.viewport()
        for b in root.findChildren(Btn) + root.findChildren(Check) + root.findChildren(Switch):
            if not (b.isVisibleTo(root) and b.isEnabled()):
                continue
            if root.overlay is not None and not root.overlay.isAncestorOf(b):
                continue
            mid = b.mapTo(root, b.rect().center())
            if view.isAncestorOf(b) and not view.rect().contains(view.mapFrom(root, mid)):
                continue                                # scrolled out of sight
            self.assertIs(root.childAt(mid), b, "%s is covered by something" % (b.text() or b.accessibleName()))

    def test_every_button_can_really_be_clicked(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.make(staged={})
        root = self.open_and_check()
        self.assertEqual(root.view_rows, [])
        self.assertTrue(root.b_browse.isVisibleTo(root))
        self.reachable(root)
        mid = root.b_browse.geometry().center()
        spot = self.win.view.mapFromScene(self.win.proxy.mapToScene(mid))
        QTest.mouseClick(self.win.view.viewport(), Qt.MouseButton.LeftButton, pos=spot)     # through the window, like a person
        self.assertEqual(root.tab, "all")
        self.assertTrue(root.view_rows)
        root.toggle_select(next(r for r in root.rows if r.can_install), True)
        self.reachable(root)
        root.search.setText("hair")
        self.reachable(root)
        for show in (root.show_settings, root.show_about, lambda: root.show_changelog(next(r for r in root.rows if r.releases)),
                     lambda: root.show_signin_code("WDJB-MJHT", "https://github.com/login/device")):
            show()
            self.reachable(root)
        root.close_overlay()

    def test_release_notes_never_load_pictures(self):
        from PySide6.QtCore import QUrl
        self.make(staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        root.show_changelog(next(r for r in root.rows if r.releases))
        self.assertIsNone(root.overlay.browser.loadResource(2, QUrl("file://host/share/a.png")))

    def test_a_check_that_breaks_says_so_and_can_be_repeated(self):
        self.make()
        root = self.open_and_check()
        n = len(root.rows)
        self.svc.check, real = (lambda *a: 1 / 0), self.svc.check
        root.start_check()
        self.assertTrue(self.pump(lambda: not root.checking))
        self.assertIn("The check failed", root.notice)
        self.assertEqual(len(root.rows), n)
        self.assertTrue(root.b_check.isEnabled())
        self.svc.check = real

    def test_closing_during_an_install_waits_for_the_running_product(self):
        self.make()
        root = self.open_and_check()
        root.installing = True
        self.win.close()
        self.assertTrue(self.win.isVisible())
        self.assertTrue(root.cancel_flag)
        root.on_queue_done([])
        self.assertTrue(self.pump(lambda: not self.win.isVisible(), 3))

    def test_nothing_starts_while_the_updater_replaces_itself(self):
        self.make(staged={"Hairball": "0.1.0"})
        root = self.open_and_check()
        root.self_busy = "Updating the updater: downloading..."
        ups = [r for r in root.rows if r.can_install][:1]
        root.run_queue(ups)
        root.update_rows(ups)
        self.assertFalse(root.installing)
        root.self_busy = ""

    def test_large_text_grows_the_description(self):
        self.make()
        root = self.open_and_check()
        from studio87_updater.gui.theme import THEME
        self.svc.settings.set("large_text", True)
        root.apply_look()
        self.assertEqual(THEME.up, 2)
        self.assertFalse(self.win.grab().isNull())
        self.svc.settings.set("large_text", False)
        root.apply_look()
        self.assertEqual(THEME.up, 0)

    def count(self, root):
        return {k: b.count for k, b in root.tabs.items()}

    def test_a_search_looks_everywhere_and_clearing_it_goes_back(self):
        self.make(staged={"Hairball": "9.9.9"})                  # installed and newer than the release: nothing to update
        root = self.open_and_check()
        before = self.count(root)
        self.assertEqual((root.tab, root.view_rows), ("updates", []))
        root.search.setText("h")
        root.search.setText("hairball")
        self.assertEqual([r.product.name for r in root.view_rows], ["Hairball"])
        self.assertTrue(root.tab == "all" and root.tabs["all"].isChecked())
        self.assertEqual(self.count(root), dict(updates=0, all=1, fx=1, synth=0, controller=0, apps=0, installed=1, notinstalled=0))
        root.tabs["updates"].click()                              # narrow it: nothing here, but it says where to look
        self.assertEqual((root.view_rows, root.empty_text(), root.b_browse.text()), ([], "No match in Updates.", "Show the match"))
        self.reachable(root)
        root.b_browse.click()
        self.assertEqual((root.tab, len(root.view_rows)), ("all", 1))
        root.tabs["installed"].click()
        self.assertEqual([r.product.name for r in root.view_rows], ["Hairball"])
        for clear in (root.b_clear.click, lambda: root.key("escape"), lambda: root.search.setText("  ")):
            clear()
            self.assertEqual((root.tab, self.count(root)), ("updates", before))
            root.search.setText("hairball")
            self.assertEqual(root.tab, "all")
        root.search.clear()
        root.set_tab("synth")
        root.search.setText("reverb")
        root.search.clear()
        self.assertEqual(root.tab, "synth")

    def test_an_empty_search_suggests_the_closest_name(self):
        self.make(staged={})
        root = self.open_and_check()
        root.search.setText("pawpoly")
        self.assertEqual((root.view_rows, root.empty_text(), root.b_browse.text()), ([], "Nothing matches \u201cpawpoly\u201d.", "Did you mean MeowPoly?"))
        self.assertTrue(root.b_unsearch.isVisibleTo(root))
        self.reachable(root)
        root.b_browse.click()
        self.assertEqual((root.search.text(), root.view_rows[0].product.name), ("MeowPoly", "MeowPoly"))
        root.search.setText("zzzz")
        self.assertFalse(root.b_browse.isVisibleTo(root))
        self.reachable(root)
        root.b_unsearch.click()
        self.assertEqual((root.search.text(), root.tab), ("", "updates"))
        self.assertFalse(root.b_unsearch.isVisibleTo(root))
        self.assertEqual(root.b_browse.text(), "Browse all products")

    def test_a_long_search_text_stays_inside_the_window(self):
        self.make(staged={})
        root = self.open_and_check()
        root.search.setText("w" * 300)
        self.assertLess(len(root.empty_text()), 80)

    def test_the_wood_and_the_cat_are_the_suite_ones(self):
        gui = "".join(f.read_text() for f in (ROOT / "studio87_updater" / "gui").glob("*.py"))
        for old in ("3d2210", "FF7BB1", "7b4a26"):
            self.assertNotIn(old, gui)
        assets = ROOT / "studio87_updater" / "assets"
        self.assertIn('viewBox="-232 -22 464 440"', (assets / "cat-head.svg").read_text())
        for side in ("left", "right"):
            self.assertGreater((assets / ("wood-%s.jpg" % side)).stat().st_size, 20000)


if __name__ == "__main__":
    unittest.main()
