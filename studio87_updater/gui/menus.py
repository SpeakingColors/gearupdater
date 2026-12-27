"""File, Edit, View, Product and Help. KDE Plasma shows them in its top bar and macOS in its menu bar; where there is no such bar
(Windows, other desktops) the same menus open from one small Menu button. Studio 87 apps share the order and the names."""
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QApplication, QMenu

from .. import model as MD
from .theme import LOOKS

REPO = "https://github.com/SpeakingColors/gearupdater"
KEYS = ("Ctrl+F: search\nCtrl+R: check for updates\nCtrl+A: select everything in the list\nCtrl+,: settings\nCtrl+plus, Ctrl+minus: bigger or smaller\n"
        "Ctrl+0: normal size\nPage up, Page down: scroll\nCtrl+Home, Ctrl+End: start or end of the list\nEscape: close a panel or clear the search\nCtrl+Q: quit")


class Menus:
    def __init__(self, win):
        self.win, self.ui = win, win.root
        self.all = []
        ui, svc = self.ui, win.root.svc
        f, e, v, p, h = (self._menu(t) for t in ("File", "Edit", "View", "Product", "Help"))
        self.check = self._add(f, "Check for Updates", ui.b_check.click, "Ctrl+R")
        f.addSeparator()
        self.up_all = self._add(f, "Update All", ui.b_all.click)
        self.up_sel = self._add(f, "Update Selected", ui.b_sel.click)
        f.addSeparator()
        self.kept = self._add(f, "Open Kept Installers", ui.open_kept)
        f.addSeparator()
        q = self._add(f, "Quit", win.close, "Ctrl+Q")
        q.setMenuRole(QAction.MenuRole.QuitRole)

        self._add(e, "Find", lambda: ui.key("find"), "Ctrl+F")
        e.addSeparator()
        self.sel_all = self._add(e, "Select All", ui.select_all, "Ctrl+A")
        self.sel_none = self._add(e, "Clear Selection", ui.select_none)
        e.addSeparator()
        s = self._add(e, "Settings\u2026", ui.show_settings, "Ctrl+,")
        s.setMenuRole(QAction.MenuRole.PreferencesRole)

        self.tabs = {}
        g = QActionGroup(win)
        for key, label in MD.TABS:
            a = self.tabs[key] = self._add(v, label, lambda k=key: ui.set_tab(k), check=True)
            g.addAction(a)
        v.addSeparator()
        looks = v.addMenu("Look")
        lg = QActionGroup(win)
        self.looks = {}
        for k, d in LOOKS.items():
            self.looks[k] = self._add(looks, d["label"], lambda k=k: ui.set_look(k), check=True)
            lg.addAction(self.looks[k])
        self.large = self._add(v, "Large Text", lambda: (svc.settings.set("large_text", not svc.settings["large_text"]), ui.apply_look()), check=True)
        v.addSeparator()
        self._add(v, "Bigger", lambda: win.zoom(.1), "Ctrl++")
        self._add(v, "Smaller", lambda: win.zoom(-.1), "Ctrl+-")
        self._add(v, "Normal Size", win.reset_100, "Ctrl+0")

        self.one = [self._add(p, t, fn) for t, fn in (("Install", self._install), ("Roll Back", lambda: ui.roll_back(self.row())), ("What's New", lambda: ui.show_changelog(self.row())),
                                                    ("Open on GitHub", lambda: ui.open_url(self.row().product.github_url)))]
        self.product = p

        self._add(h, "Manual", lambda: ui.open_url(REPO + "#readme"))
        self._add(h, "Keyboard Shortcuts", ui.show_keys)
        h.addSeparator()
        self._add(h, "Report a Problem", lambda: ui.open_url(REPO + "/issues"))
        self._add(h, "Support on Ko-fi", lambda: ui.open_url("https://ko-fi.com/studio87"))
        h.addSeparator()
        ab = self._add(h, "About Studio 87 Gear Updater", ui.show_about)
        ab.setMenuRole(QAction.MenuRole.AboutRole)

        self.top = [f, e, v, p, h]
        self.bar = win.menuBar()
        self.native = self.bar.isNativeMenuBar() and QApplication.platformName() != "offscreen"
        if self.native:
            for m in self.top:
                self.bar.addMenu(m)
        else:                                   # no shared bar here: no strip inside the window, one button instead
            win.setMenuBar(None)
            self.bar = None
            self.button = QMenu(win)
            for m in self.top:
                self.button.addMenu(m)
            self.button.aboutToShow.connect(self.sync)
        win.addActions(self.all)                # the keys work with either
        for m in self.top:
            m.aboutToShow.connect(self.sync)
        self.sync()

    def _menu(self, title):
        return QMenu(title, self.win)

    def _add(self, menu, text, fn, keys=None, check=False):
        a = QAction(text, self.win)
        if keys:
            a.setShortcut(QKeySequence(keys))
        a.setCheckable(check)
        a.triggered.connect(lambda _=False: (fn(), self.sync()))
        menu.addAction(a)
        self.all.append(a)
        return a

    def row(self):
        """The product the Product menu is about: the one that is ticked."""
        rows = [r for r in self.ui.rows if r.product.repo in self.ui.selected]
        return rows[0] if len(rows) == 1 else None

    def _install(self):
        r = self.row()
        if r is not None and r.can_install and not self.ui.installing and not self.ui.blocked(r):
            self.ui.show_confirm([r])

    def sync(self):
        """Names, ticks and grey items follow the window."""
        ui, st, r = self.ui, self.ui.svc.settings, self.row()
        idle = not ui.installing
        self.check.setEnabled(idle and ui.b_check.isEnabled())
        for a, b in ((self.up_all, ui.b_all), (self.up_sel, ui.b_sel)):
            a.setText(b.text())
            a.setEnabled(idle and b.isEnabled() and b.isVisibleTo(ui))
        self.kept.setEnabled(ui.svc.kept_folder().is_dir())
        self.sel_none.setEnabled(bool(ui.selected))
        self.tabs[ui.tab].setChecked(True)
        self.looks[st["theme"]].setChecked(True)
        self.large.setChecked(bool(st["large_text"]))
        go, back, new, hub = self.one
        for a in self.one:
            a.setEnabled(r is not None)
        name = r.product.name if r else ""
        go.setText((r.action_label + " " + name) if r else "Tick one product in the list first")
        go.setEnabled(bool(r) and idle and r.can_install and not ui.blocked(r))
        back.setEnabled(bool(r) and idle and ui.svc.backups.has(r.product.repo))
        new.setEnabled(bool(r) and bool(r.releases))

    def popup(self, at):
        self.button.popup(at)
