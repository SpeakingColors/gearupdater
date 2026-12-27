"""The Qt window, ported from the approved mockup (docs/mockup/updater-v17.html): design size 1047 x 1150, scaled to the window.
row.py paints one product, panels.py holds everything that opens on top, widgets.py the glass, theme.py the colours."""
import math
import sys
import time

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon, QImage, QKeySequence, QLinearGradient, QPainter, QPalette, QShortcut, QTransform
from PySide6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView, QLineEdit, QMainWindow, QScrollArea, QWidget

from .. import APP_NAME, __version__
from .. import batch as BA
from .. import link as LK
from .. import model as MD
from .. import search as SR
from .. import selfupdate as SU
from ..service import Service
from .menus import Menus
from .panels import SIGNIN, Panels
from .row import ROW_GAP, ROW_H, RowWidget, make_thumb
from .theme import THEME
from .widgets import ASSETS, MONO, VC, W600, W700, BubbleManager, Btn, backdrop, elide, font, glass, paint_cat, paint_wood, rounded

DW, DH = 1047, 1150
MINW, MINH, MAXW, MAXH = 960, 760, 1500, 1500
S_MIN, S_MAX = 0.3, 2.0
JUMP = 150
CHEEK, X0 = 34, 46            # wood width; left edge of everything between the wood sides
TABS_Y, LIST_Y, BAR_H = 152, 196, 48      # each notice bar (update the updater, offline) moves the tabs and the list down by BAR_H
TAB_TIPS = {"updates": "Products that have a newer version than the one installed.", "all": "Every public Studio 87 product. Updates come first.",
            "fx": "VST3 effects, analysers, editors and tools.", "synth": "Synths and instruments.",
            "controller": "Plugins that control a hardware synth or effect unit.", "apps": "Standalone apps and logue units (minilogue xd, drumlogue).",
            "installed": "Products found on this computer.", "notinstalled": "Products not installed yet. Pick Install on a row."}


def load_fonts():
    for f in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


class Bridge(QObject):
    progress = Signal(int, int)
    checked = Signal(object, str)
    shot = Signal(str, object)
    refreshed = Signal(str, object)
    inst_progress = Signal(str, str, int, int)
    inst_done = Signal(str, bool, str, object)
    queue_done = Signal(object)
    signin = Signal(str, str, str)
    selfupd = Signal(str, object)


class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.fn()
        except Exception as e:      # never let a worker die silently
            print("worker error:", e, file=sys.stderr)


class Fade(QWidget):
    """The list melts into the bottom of the window instead of being cut off."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, e):
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0, THEME.c("bg1", 0))
        g.setColorAt(1, THEME.c("bg1"))
        QPainter(self).fillRect(self.rect(), g)


class StudioRoot(Panels, QWidget):
    """The whole window content, laid out for the current design size W x H (default 1047 x 1150) and scaled by the window."""
    CHEEK = CHEEK

    def __init__(self, svc, window=None):
        super().__init__()
        self.svc, self.win = svc, window
        self.W, self.H = DW, DH
        self.resize(DW, DH)
        self.rows, self.view_rows, self.tab = [], [], "updates"      # always opens on Updates
        self.found, self.home_tab = [], None                          # search hits, and the tab the search started from
        self.selected, self.installing, self.checking = set(), False, False
        self.thumbs, self.noshot = {}, set()
        self.status, self.notice = "", ""       # the line under the headline; a problem worth its own colour
        self.offline_line = ""                  # "Offline, showing saved list from ..." (bar above the tabs)
        self.self_rel, self.self_busy = None, ""     # newer gearupdater release, when there is one ("A newer Gear Updater is ready")
        self.focus_repo, self.pending_link = None, None     # product opened by a studio87:// link
        self.last_results, self.queue, self.busy_text = [], [], {}
        self.finished = 0                       # products of this batch that are done
        self.messages = {}                      # repo -> (what happened last, ok), shown on its row
        self.cancel_flag = self.signin_cancel = self.quit_after = self.self_after = False
        self.overlay = self._backdrop = None
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(3)
        self.install_pool = QThreadPool()
        self.install_pool.setMaxThreadCount(1)
        self.br = Bridge()
        for sig, fn in ((self.br.progress, self.on_progress), (self.br.checked, self.on_checked), (self.br.refreshed, self.on_refreshed),
                        (self.br.shot, self.on_shot), (self.br.inst_progress, self.on_inst_progress), (self.br.inst_done, self.on_inst_done),
                        (self.br.queue_done, self.on_queue_done), (self.br.signin, self.on_signin), (self.br.selfupd, self.on_selfupd)):
            sig.connect(fn)
        self.bubbles = BubbleManager(self, lambda: bool(self.svc.settings["bubbles"]))
        self._build()
        self.apply_look()

    # ---- construction ---------------------------------------------------
    def _build(self):
        self.b_zoom_out = Btn("\u2212", self, "flat", 18)
        self.b_zoom_fit = Btn("100%", self, "flat", 13, MONO)
        self.b_zoom_in = Btn("+", self, "flat", 18)
        self.b_check = Btn("Check for updates", self)
        self.b_set = Btn("Settings", self)
        self.b_about = Btn("About", self)
        self.b_menu = Btn("Menu", self)          # only where the desktop has no menu bar of its own
        self.b_menu.hide()
        self.tabs = {}
        for key, label in MD.TABS:
            b = self.tabs[key] = Btn(label, self, "tab", 16)
            b.count = 0
            b.clicked.connect(lambda _=False, k=key: self.set_tab(k))
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Search products")
        self.search.setAccessibleName("Search products")
        self.search.textChanged.connect(self.on_search)
        self.b_clear = Btn("\u00d7", self, "flat", 20)
        self.b_clear.setAccessibleName("Clear search")
        self.b_all = Btn("Update all", self, "primary")
        self.b_sel = Btn("Update selected", self)
        self.b_stop = Btn("Stop after this one", self)
        self.b_browse = Btn("Browse all products", self, "primary", 19)     # the empty screen: the way out of it
        self.b_unsearch = Btn("Clear the search", self, "normal", 19)
        self.b_self = Btn("Update the updater", self, "primary", 16)
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)   # no scrollbars: wheel, touchpad or keys
        self.scroll.setStyleSheet("QScrollArea{background:transparent;}")
        self.scroll.verticalScrollBar().setSingleStep(60)
        self.inner = QWidget()
        self.inner.setStyleSheet("background:transparent;")
        self.scroll.setWidget(self.inner)
        self.fade = Fade(self)
        self.allrows = []
        for b in (self.b_clear, self.b_sel, self.b_stop, self.b_browse, self.b_unsearch, self.b_self):
            b.hide()
        for b, fn in ((self.b_check, self.start_check), (self.b_set, self.show_settings), (self.b_about, self.show_about), (self.b_menu, self.open_menu), (self.b_stop, self.stop_queue),
                      (self.b_self, self.start_self_update), (self.b_clear, self.search.clear), (self.b_browse, self.leave_empty), (self.b_unsearch, self.search.clear),
                      (self.b_all, lambda: self.update_rows(MD.all_targets(self.view_rows))),
                      (self.b_sel, lambda: self.update_rows([r for r in self.rows if r.product.repo in self.selected and r.can_install])),
                      (self.b_zoom_out, lambda: self.win and self.win.zoom(-0.1)), (self.b_zoom_in, lambda: self.win and self.win.zoom(0.1)),
                      (self.b_zoom_fit, lambda: self.win and self.win.reset_100())):
            b.clicked.connect(lambda _=False, f=fn: f())
        B = self.bubbles.attach
        B(self.b_check, lambda: "Ask GitHub about every product now. It only reads public release data; nothing is sent about you or this computer. " +
          self.svc.catalog_text()[0].capitalize())
        B(self.b_set, "Look, text size, hover bubbles, install mode and the optional GitHub sign in.")
        B(self.b_menu, "File, Edit, View, Product and Help.")
        B(self.b_about, "What this is, what it collects (nothing), and how to remove it.")
        B(self.search, "Search every product, whatever tab is open: by name, maker (korg), type of sound (reverb) or status (update). Small typos are fine.")
        B(self.b_clear, "Clear the search and go back to the tab you came from. Escape does the same.")
        B(self.b_unsearch, "Clear the search and go back to the tab you came from. Escape does the same.")
        B(self.b_all, lambda: "Install every product shown that is not installed yet." if self.b_all.text().startswith("Install") else
          "Update every product that has a newer version. Products with an unknown installed version are left alone.")
        B(self.b_sel, "Update or install the products you ticked, one after another.")
        B(self.b_stop, "Finish the current product, then stop the rest.")
        B(self.b_browse, lambda: {"near": "Search for this product instead.", "wider": "Show the matches from every tab."}.get(
            self.way_out()[1], "Show every public Studio 87 product (the All tab)."))
        B(self.b_self, lambda: "Offline. The update needs the internet to download." if self.svc.offline else
          "Download the newer Studio 87 Gear Updater, check its SHA256, then hand over to its installer. Nothing is replaced until the check passes; the old version keeps working if anything fails.")
        B(self.b_zoom_out, "Smaller. Drag a corner to scale everything; drag a side to change only the width or the height.")
        B(self.b_zoom_in, "Bigger.")
        B(self.b_zoom_fit, "Back to the normal size for this screen. Double click on either wood side does the same.")
        for k, b in self.tabs.items():
            B(b, TAB_TIPS[k])

    def relayout(self, W, H):
        """Place everything for a W x H design size. Pictures keep their size; text wraps again; the list shows more or fewer rows."""
        self.W, self.H = W, H
        self.resize(W, H)
        cw, right, x = W - 2 * X0, W - X0, W - X0
        for b in ([self.b_menu] if self.b_menu.isVisibleTo(self) else []) + [self.b_about, self.b_set, self.b_check]:
            b.setGeometry(x - b.natural(), 14, b.natural(), 36)
            x -= b.width() + 8
        self.zoom_box = QRect(x - 4 - 116, 14, 116, 36)
        for b, dx, bw in ((self.b_zoom_out, 0, 32), (self.b_zoom_fit, 32, 52), (self.b_zoom_in, 84, 32)):
            b.setGeometry(self.zoom_box.x() + dx, 14, bw, 36)
        x = right - 12
        for b in (self.b_all, self.b_stop if self.installing else self.b_sel):
            if b is self.b_all or b.isVisibleTo(self):
                b.setGeometry(x - b.natural(), 88, b.natural(), 40)
                x -= b.width() + 8
        self.search.setGeometry(x - 196, 88, 196, 40)
        self.b_clear.setGeometry(x - 36, 93, 30, 30)
        self.head_w = x - 196 - 12 - (X0 + 18)
        dy = BAR_H * len(self.bars())
        self.b_self.setGeometry(right - 6 - self.b_self.natural(), 154, self.b_self.natural(), 28)
        self.tray = QRect(X0, TABS_Y + dy, cw, 36)
        nat = [b.natural(6) for b in self.tabs.values()]
        extra, x = (cw - 6 - sum(nat)) / len(nat), X0 + 3.0
        for b, n in zip(self.tabs.values(), nat):
            b.setGeometry(round(x), self.tray.y() + 3, round(x + n + extra) - round(x), 30)
            x += n + extra
        ly = self.list_y()
        self.scroll.setGeometry(X0, ly, cw, max(100, H - ly))
        self.fade.setGeometry(CHEEK, H - 34, W - 2 * CHEEK, 34)
        self.fade.raise_()
        self.b_browse.raise_()          # these sit where the list is, so they must be above it to get the click
        self.b_unsearch.raise_()
        for i, rw in enumerate(self.allrows):
            rw.set_width(cw)
            rw.move(0, i * (ROW_H + ROW_GAP))
        self.inner.resize(cw, max(1, len(self.view_rows)) * (ROW_H + ROW_GAP) + 6)
        ways = [b for b in (self.b_browse, self.b_unsearch) if b.isVisibleTo(self)]
        x = (W - sum(b.natural(24) for b in ways) - 12 * (len(ways) - 1)) // 2
        for b in ways:
            b.setGeometry(x, ly + 360, b.natural(24), 42)
            x += b.width() + 12
        if self.overlay is not None:
            self.overlay.relayout()
        self.update()

    def bars(self):
        """Notices between the summary and the tabs: 'A newer Gear Updater is ready' and offline."""
        return [k for k, on in (("self", self.self_rel is not None), ("offline", bool(self.offline_line))) if on]

    def list_y(self):
        return LIST_Y + BAR_H * len(self.bars())

    def apply_look(self):
        THEME.set(self.svc.settings["theme"])
        THEME.up = 2 if self.svc.settings["large_text"] else 0
        self._backdrop = None
        self.search.setFont(font(17))
        self.search.setStyleSheet("QLineEdit{background:rgba(0,0,0,82);color:%s;border:1px solid %s;border-radius:10px;padding:0 34px 0 10px;}QLineEdit:focus{border-color:%s;}" % (
            THEME.css("text"), THEME.css("tint", .16), THEME.css("info")))
        pal = self.search.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, THEME.c("dim"))
        self.search.setPalette(pal)
        self.update()
        for w in self.findChildren(QWidget):
            w.update()

    # ---- painting -------------------------------------------------------
    def headline(self):
        """(big line, colour, small line, colour) of the summary."""
        n = sum(1 for r in self.rows if r.status == MD.UPDATE)
        if self.installing:
            now = next((r for r in self.rows if r.product.repo in self.busy_text and not self.busy_text[r.product.repo][0].startswith("Waiting")), None)
            verb = "Installing" if self.queue and all(r.status in (MD.NOT_INSTALLED, MD.UNKNOWN_INSTALL) for r in self.queue) else "Updating"
            return "%s %d of %d" % (verb, min(self.finished + 1, len(self.queue)), len(self.queue)), "text", (
                now.product.name + ". " if now else "") + ("Closing when this one is finished." if self.quit_after else "You can keep browsing."), "dim"
        small, col = (self.notice, "bad") if self.notice else (self.status, "dim")
        if self.checking or not self.rows:
            return "Checking GitHub..." if self.checking else "Nothing to show yet", "text", small, col
        if not any(MD.in_tab(r, "installed") for r in self.rows):
            return "Nothing installed yet", "text", small, col
        return ("%d update%s ready" % (n, "" if n == 1 else "s"), "accent", small, col) if n else ("Everything is up to date", "text", small, col)

    def paintEvent(self, e):
        T, W, H = THEME, self.W, self.H
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if self._backdrop is None or (self._backdrop.width(), self._backdrop.height()) != (W, H):
            self._backdrop = backdrop(W, H)
        p.drawPixmap(0, 0, self._backdrop)
        # header
        glass(p, QRect(CHEEK - 4, -20, W - 2 * CHEEK + 8, 84), 0, rim=0)
        paint_cat(p, QRect(X0, 10, 46, 44))
        p.setPen(T.c("text"))
        p.setFont(font(30, W700, italic=True))
        p.drawText(QRect(X0 + 60, 7, 260, 32), VC, "Gear Updater")
        p.setPen(T.c("dim"))
        p.setFont(font(11, family=MONO, spacing=2.6))
        p.drawText(QRect(X0 + 60, 40, 200, 14), VC, "STUDIO 87")
        glass(p, self.zoom_box, 10)
        # summary
        box = QRect(X0, 76, W - 2 * X0, 64)
        glass(p, box, 14)
        big, col, small, scol = self.headline()
        f = font(26, W700)
        p.setFont(f)
        p.setPen(T.c(col))
        p.drawText(QRect(X0 + 18, 84, self.head_w, 28), VC, elide(big, f, self.head_w))
        f = font(15 + T.up)
        p.setFont(f)
        p.setPen(T.c(scol))
        p.drawText(QRect(X0 + 18, 113, self.head_w, 20), VC, elide(small, f, self.head_w))
        if self.installing and self.queue:
            p.save()
            p.setClipPath(rounded(box, 14))
            p.fillRect(QRectF(X0, 136, box.width() * self.finished / len(self.queue), 4), T.c("good"))
            p.restore()
        # notice bars
        for i, kind in enumerate(self.bars()):
            bar, own = QRect(X0, 148 + i * BAR_H, box.width(), 40), kind == "self"
            glass(p, bar, 12, edge=T.c("accent") if own else None)
            msg = self.offline_line if not own else self.self_busy or "A newer Gear Updater is ready: %s (you have %s)." % (
                self.self_rel.version or self.self_rel.tag, __version__)
            f = font(17, W600)
            p.setFont(f)
            p.setPen(T.c("accent" if own else "bad"))
            w = bar.width() - 36 - (self.b_self.width() if own else 0)
            p.drawText(QRect(bar.x() + 18, bar.y(), w, 40), VC, elide(msg, f, w))
        glass(p, self.tray, 12)
        if not self.view_rows:
            y = self.list_y() + 150
            p.setOpacity(.92)
            paint_cat(p, QRect(W // 2 - 66, y, 132, 125))
            p.setOpacity(1)
            p.setPen(T.c("soft"))
            p.setFont(font(26, W600))
            p.drawText(QRect(CHEEK, y + 145, W - 2 * CHEEK, 40), Qt.AlignmentFlag.AlignCenter, self.empty_text())
        paint_wood(p, QRect(0, 0, CHEEK, H), True)
        paint_wood(p, QRect(W - CHEEK, 0, CHEEK, H), False)
        p.end()

    def empty_text(self):
        if not self.rows:
            return "Checking GitHub..." if self.checking else "Nothing to show yet. Click Check for updates."
        if self.query():
            return "No match in %s." % dict(MD.TABS)[self.tab] if self.found else "Nothing matches \u201c%s\u201d." % elide(self.query(), font(26, W600), 420)
        none_yet = not any(MD.in_tab(r, "installed") for r in self.rows)
        return {"updates": "Nothing is installed yet. Pick something nice." if none_yet else "Everything is up to date.", "installed": "Nothing is installed yet.",
                "notinstalled": "Everything is installed."}.get(self.tab, "Nothing here.")

    def mouseDoubleClickEvent(self, e):
        x = e.position().x()
        if (x < CHEEK or x > self.W - CHEEK) and self.win:
            self.win.reset_100()

    # ---- keys -----------------------------------------------------------
    def key(self, name):
        """Escape, Ctrl+F and the scrolling keys (the window has no scrollbars)."""
        if name == "find":
            self.close_overlay()
            self.search.setFocus()
            self.search.selectAll()
        elif name == "escape":
            if self.overlay is not None:
                self.cancel_signin() if self.overlay.title == SIGNIN else self.close_overlay()
            else:
                self.search.clear()
        else:
            box = self.overlay.browser if self.overlay is not None else self.scroll
            if box is not None:
                bar, page = box.verticalScrollBar(), box.viewport().height() - 60
                bar.setValue({"home": 0, "end": bar.maximum(), "pgup": bar.value() - page, "pgdn": bar.value() + page}[name])

    def on_focus(self, _old, new):
        """Tab moves through the rows: keep the focused button in view."""
        if new is not None and self.inner.isAncestorOf(new):
            self.scroll.ensureWidgetVisible(new, 0, 80)

    # ---- list -----------------------------------------------------------
    def set_tab(self, key):
        self.tab, self.focus_repo = key, None
        self.refresh_list()
        self.scroll.verticalScrollBar().setValue(0)

    def query(self):
        return " ".join(self.search.text().split())

    def on_search(self, _text):
        """A search looks through every product, so it opens the All tab; without one you are back where you started."""
        self.focus_repo = None
        if self.query() and self.home_tab is None:
            self.home_tab, self.tab = self.tab, "all"
        elif not self.query() and self.home_tab is not None:
            self.tab, self.home_tab = self.home_tab, None
        self.refresh_list()
        self.scroll.verticalScrollBar().setValue(0)

    def way_out(self):
        """(button text, what it does) for an empty list: matches in other tabs, the closest name, or all products."""
        if not self.rows or self.view_rows:
            return "", ""
        if self.found:
            return ("Show the match" if len(self.found) == 1 else "Show all %d matches" % len(self.found)), "wider"
        if self.query():
            near = SR.closest(self.rows, self.query())
            return ("Did you mean %s?" % near, "near") if near else ("", "")
        return ("Browse all products", "browse") if self.tab == "updates" else ("", "")

    def leave_empty(self):
        if self.way_out()[1] == "near":
            self.search.setText(SR.closest(self.rows, self.query()))
        else:
            self.set_tab("all")

    def refresh_list(self):
        self.bubbles.hide()
        seen = {rw.row.product.repo: (rw.message, rw.ok) for rw in self.allrows if rw.row is not None and rw.message}
        self.messages.update(seen)
        self.found = SR.search(self.rows, self.query())          # empty without a query
        pool = self.found if self.query() else self.rows
        self.view_rows = MD.filter_rows(pool, self.tab)
        while len(self.allrows) < len(self.view_rows):
            self.allrows.append(RowWidget(self, self.inner))
        for i, rw in enumerate(self.allrows):
            if i < len(self.view_rows):
                row = self.view_rows[i]
                rw.bind(row, self.messages.get(row.product.repo, ("", True)))
                if row.product.repo in self.busy_text:
                    rw.set_busy(*self.busy_text[row.product.repo])
                rw.show()
            else:
                rw.row, rw.message = None, ""
                rw.hide()
        for k, b in self.tabs.items():
            b.count = len(MD.filter_rows(pool, k))              # while searching: the matches in that tab
            b.setChecked(k == self.tab)
        targets = [] if self.offline_line else MD.all_targets(self.view_rows)
        self.b_all.setText(MD.all_label(targets) if targets else MD.all_label([]))
        self.b_all.setEnabled(bool(targets) and not self.installing and not self.checking)
        ticked = [r for r in self.rows if r.product.repo in self.selected and r.can_install]
        self.b_sel.setText(MD.selected_label(ticked))
        self.b_sel.setVisible(bool(ticked) and not self.installing)
        self.b_stop.setVisible(self.installing)
        self.b_check.setEnabled(not self.checking and not self.installing)
        self.b_clear.setVisible(bool(self.search.text()))
        self.b_self.setVisible(self.self_rel is not None)
        self.b_self.setEnabled(not self.self_busy and not self.installing and not self.svc.offline)
        way = self.way_out()[0]
        self.b_browse.setText(way)
        self.b_browse.setVisible(bool(way))
        self.b_unsearch.setVisible(bool(self.rows and self.query()) and not self.view_rows)
        self.relayout(self.W, self.H)
        self.load_visible_thumbs()
        if self.win is not None and getattr(self.win, "menus", None):
            self.win.menus.sync()

    def blocked(self, row):
        """Why this product cannot be installed right now (offline without a downloaded zip), or ''."""
        return self.svc.install_disabled_reason(row)

    def toggle_select(self, row, on):
        if row is not None:
            (self.selected.add if on else self.selected.discard)(row.product.repo)
            self.refresh_list()

    def select_all(self):
        self.selected.update(r.product.repo for r in self.view_rows if r.can_install)
        self.refresh_list()

    def select_none(self):
        self.selected.clear()
        self.refresh_list()

    def open_kept(self):
        self.open_url(QUrl.fromLocalFile(str(self.svc.kept_folder())).toString())

    def open_menu(self):
        if self.win is not None:
            at = self.win.view.mapToGlobal(self.win.view.mapFromScene(self.b_menu.geometry().bottomLeft()))
            self.win.menus.popup(at)

    # ---- pictures -------------------------------------------------------
    @staticmethod
    def _make_thumb(data):
        img = QImage()
        return make_thumb(img) if data and img.loadFromData(bytes(data)) else None

    def load_visible_thumbs(self):
        for r in self.view_rows:
            repo = r.product.repo
            if repo not in self.thumbs and self.svc.has_picture(r):
                pics = self._make_thumb(self.svc.screenshot(r.product, use_network=False))
                if pics is not None:
                    self.thumbs[repo] = pics

    def on_shot(self, repo, data):
        pics = self._make_thumb(data)
        if pics is not None:
            self.thumbs[repo] = pics
            self.noshot.discard(repo)
        else:
            self.noshot.add(repo)
        rw = self._row_widget(repo)
        if rw is not None:
            rw.update()

    def clear_cache(self):
        freed = self.svc.caches.clear()
        self.thumbs.clear()
        self.status = "Cleared the saved list and screenshots (%s). The next check downloads them again." % MD.human_size(freed)

    def clear_backups(self):
        freed = self.svc.backups.clear()
        self.status = "Cleared the kept previous versions (%s). Roll back is gone for them." % MD.human_size(freed)
        self.refresh_list()

    def open_url(self, url):
        QDesktopServices.openUrl(QUrl(url))

    def set_look(self, k):
        self.svc.settings.set("theme", k)
        self.apply_look()

    # ---- checking -------------------------------------------------------
    def start_open_check(self):
        """On open: show the saved list at once, then check GitHub (the only automatic check)."""
        try:
            self.rows = self.svc.cached_rows()
        except Exception as e:                  # a damaged saved list must not keep the window from opening
            print("saved list not used:", e, file=sys.stderr)
        self.refresh_list()
        self.start_check()

    def start_check(self):
        if self.checking or self.installing:
            return
        self.checking = True
        self.notice, self.status = "", ""
        self.messages.clear()
        for rw in self.allrows:
            rw.message = ""
        self.refresh_list()
        svc, br = self.svc, self.br

        def work():
            try:
                rows, notice = svc.check(lambda i, n, row: br.progress.emit(i, n))
            except Exception as e:              # never stay on "Checking GitHub..."
                rows, notice = None, "The check failed: %s" % (e or e.__class__.__name__)
            br.checked.emit(rows, notice)
        self.pool.start(Job(work))

    def on_progress(self, i, n):
        self.status = "%d of %d products" % (i, n)
        self.update()

    def on_checked(self, rows, notice):
        self.checking = False
        if rows is None:                        # the check itself broke: keep what is on the screen and say so
            self.notice = notice
            self.refresh_list()
            return
        self.rows = rows
        # keep selection only for rows that still exist
        self.selected &= {r.product.repo for r in rows}
        here = sum(1 for r in rows if MD.in_tab(r, "installed"))
        when = time.strftime("%H:%M", time.localtime(self.svc.last_checked)) if self.svc.last_checked else "never"
        self.offline_line = self.svc.offline_text()
        self.self_rel = self.svc.self_update_release(rows)
        self.notice = "" if notice == "offline" else notice
        built, stale = self.svc.catalog_text()
        self.status = "%s %s. %d products, %d installed.%s" % ("Last checked" if notice == "offline" else "Checked at", when, len(rows), here,
                                                              " " + built.capitalize() + "." if stale else "")
        if notice != "offline" and self.svc.newest_text():
            self.status += " " + self.svc.newest_text()
        self.refresh_list()
        if self.pending_link is not None:
            link, self.pending_link = self.pending_link, None
            self.handle_link(link)
        if notice != "offline":
            todo = [r.product for r in rows if self.svc.has_picture(r)]
            svc, br = self.svc, self.br

            def shots():
                for p in todo:
                    data = svc.screenshot(p, use_network=True)
                    br.shot.emit(p.repo, data)
            self.pool.start(Job(shots))

    def refresh_one(self, row):
        """Ask the GitHub API about this one product now (uses 1 of the 60 hourly requests)."""
        if self.checking or self.installing:
            return
        self.close_overlay()
        self.status = "Asking GitHub about %s..." % row.product.name
        self.update()
        svc, br = self.svc, self.br

        def work():
            try:
                br.refreshed.emit(row.product.repo, svc.refresh_one(row.product))
            except Exception as e:
                br.refreshed.emit(row.product.repo, str(e) or "could not reach GitHub")
        self.pool.start(Job(work))

    def on_refreshed(self, repo, res):
        if isinstance(res, str) or res is None:
            self.status = "Could not refresh %s: %s" % (repo, res or "GitHub no longer lists it")
        else:
            self.rows = [res if r.product.repo == repo else r for r in self.rows]
            self.rows.sort(key=MD.sort_key)
            self.status = "Refreshed %s directly from GitHub." % res.product.name
        self.refresh_list()

    # ---- installing -----------------------------------------------------
    def update_rows(self, rows):
        rows = [r for r in rows if r is not None and r.can_install]
        if len(rows) == 1 and rows[0].product.repo == SU.SELF_REPO:
            return self.start_self_update()
        skipped = [r for r in rows if self.blocked(r)]
        rows = [r for r in rows if not self.blocked(r)]
        if skipped and not rows:
            self.status = "Nothing was started: %s" % self.blocked(skipped[0])
            self.update()
            return
        if not rows or self.installing or self.self_busy:
            return
        if len(rows) == 1:
            self.run_queue(rows)
        else:
            self.show_confirm(rows)

    def run_queue(self, rows):
        """Install these one after another. The updater itself always goes last: it closes to replace itself."""
        self.close_overlay()
        if self.installing or self.self_busy:       # the updater is about to replace itself: start nothing new
            return
        self.self_after = self.self_rel is not None and any(r.product.repo == SU.SELF_REPO for r in rows)
        rows = [r for r in rows if r.product.repo != SU.SELF_REPO]
        if not rows:
            return self.start_self_update()
        self.installing, self.cancel_flag = True, False
        self.queue, self.finished = list(rows), 0
        self.busy_text = {r.product.repo: ("Waiting...", None) for r in rows}
        self.notice = ""
        self.refresh_list()
        svc, br = self.svc, self.br
        queue = list(rows)

        def progress_for(repo):
            last = [0.0]

            def prog(stage, d, t):
                now = time.time()
                if stage != "download" or now - last[0] > 0.1 or (t and d >= t):
                    last[0] = now
                    br.inst_progress.emit(repo, stage, d, t)
            return prog

        def on_item(r):
            if r.staged:
                return          # verified, waiting for the one administrator step; the final result comes after it
            pr = next((p for p in svc.products if p.repo == r.repo), None)
            if r.ok:
                svc.refresh_local()
            br.inst_done.emit(r.repo, r.ok, r.message, svc.installed_for(pr) if (r.ok and pr) else None)

        def work():
            inst = svc.installer()          # one installer for the whole batch, so staged installers share ONE elevated helper
            try:
                results = BA.run_batch(inst, queue, ext_installed=svc.ext_installed, progress_for=progress_for,
                                       cancel=lambda: self.cancel_flag, on_item=on_item)
            except Exception as e:          # never leave the window stuck in "installing"
                results = [BA.ItemResult(r.product.repo, r.product.name, False, "Refused: %s" % e) for r in queue]
            br.queue_done.emit(results)
        self.install_pool.start(Job(work))

    def stop_queue(self):
        self.cancel_flag = True
        self.b_stop.setEnabled(False)

    def _row_widget(self, repo):
        return next((rw for rw in self.allrows if rw.row is not None and rw.row.product.repo == repo), None)

    def on_inst_progress(self, repo, stage, d, t):
        # stage text follows the wording of the action: Installing for new products, Updating for updates
        if stage == "download":
            text, frac = ("Downloading %d%%" % (100 * d // t), d / t) if t else ("Downloading", None)
        elif stage == "verify":
            text, frac = "Verifying SHA256", None
        else:
            row = next((r for r in self.rows if r.product.repo == repo), None)
            text, frac = (MD.progress_word(row) if row is not None else "Installing"), None
        self.busy_text[repo] = (text, frac)
        rw = self._row_widget(repo)
        if rw:
            rw.set_busy(text, frac)
        self.update(0, 76, self.W, 64)          # the summary names the product being worked on

    def on_inst_done(self, repo, ok, message, info):
        self.busy_text.pop(repo, None)
        row = next((r for r in self.rows if r.product.repo == repo), None)
        if row is not None:
            if ok and info is not None:
                row.installed = info
                row.status = MD.compute_status(row.product, row.releases, info)
        self.finished += 1
        self.messages[repo] = (message, ok)
        rw = self._row_widget(repo)
        if rw:
            rw.busy = None
            rw.message, rw.ok = message, ok
            rw.refresh_buttons()
            rw.update()
        self.selected.discard(repo)
        self.status = message
        self.update()

    def on_queue_done(self, results):
        self.installing = False
        self.b_stop.setEnabled(True)
        if self.quit_after and self.win is not None:
            QTimer.singleShot(0, self.win.close)
        self.last_results = list(results or [])
        by = {r.repo: r for r in self.last_results}
        for repo, r in by.items():
            if r.staged is False and r.ok is not None:
                self.busy_text.pop(repo, None)
        self.svc.refresh_local()
        for row in self.rows:                       # rows that went through the administrator step get their new state now
            r = by.get(row.product.repo)
            if r is not None and r.ok and row.status != MD.CURRENT:
                info = self.svc.installed_for(row.product)
                row.installed = info
                row.status = MD.compute_status(row.product, row.releases, info)
        self.rows.sort(key=MD.sort_key)
        for rw in self.allrows:
            rw.message = ""
        self.messages.update({r.repo: (r.message, r.ok) for r in self.last_results})
        self.refresh_list()
        self.status = BA.summary(self.last_results) if self.last_results else self.status
        if self.self_after and not self.cancel_flag and not BA.retryable(self.last_results):
            self.start_self_update()
        elif len(self.last_results) > 1 or BA.retryable(self.last_results):
            self.show_results()

    def retry_failed(self):
        ids = {r.repo for r in BA.retryable(self.last_results)}
        rows = [r for r in self.rows if r.product.repo in ids and r.can_install]
        if rows:
            self.run_queue(rows)

    def roll_back(self, row):
        """One click: put the previous version of this plugin back."""
        if row is None or self.installing or self.self_busy:
            return
        ok = True
        try:
            msg = self.svc.installer().rollback(row.product.repo)
        except Exception as e:
            msg, ok = "Could not roll back: %s" % e, False
        else:
            self.svc.refresh_local()
            info = self.svc.installed_for(row.product)
            row.installed = info
            row.status = MD.compute_status(row.product, row.releases, info)
            self.rows.sort(key=MD.sort_key)
        self.status = msg
        rw = self._row_widget(row.product.repo)
        if rw:
            rw.message = ""
        self.messages[row.product.repo] = (msg, ok)
        self.refresh_list()

    # ---- update the updater itself --------------------------------------
    def start_self_update(self):
        rel = self.self_rel
        if rel is None or self.installing or self.self_busy or self.svc.offline:
            return
        self.self_busy = "Updating the updater: downloading..."
        self.refresh_list()
        svc, br, system = self.svc, self.br, self.svc.system

        def work():
            try:
                def prog(stage, d, t):
                    if stage == "download":
                        br.selfupd.emit("progress", "Updating the updater: downloading %d%%" % (100 * d // t if t else 0))
                    else:
                        br.selfupd.emit("progress", "Updating the updater: checking SHA256...")
                plan = SU.prepare(svc.client, rel, system, svc.self_update_folder(), progress=prog)
                if plan.action == "instruct":
                    br.selfupd.emit("progress", "Updating the updater: installing...")
                    plan = SU.install_flatpak(plan)
                br.selfupd.emit("ready", plan)
            except Exception as e:
                br.selfupd.emit("error", str(e) or e.__class__.__name__)
        self.pool.start(Job(work))

    def on_selfupd(self, kind, payload):
        if kind == "progress":
            self.self_busy = payload
            self.update()
            return
        self.self_busy = ""
        if kind == "error":
            self.status = "The updater could not be updated: %s. The current version keeps working." % payload
            self.refresh_list()
            return
        plan = payload
        self.refresh_list()
        if plan.action == "instruct":
            self.show_self_update(plan)
            return
        try:
            exit_now = SU.launch(plan, self.svc.system)
        except Exception as e:
            self.status = "Could not start the new installer: %s. It is saved in %s" % (e, plan.file.parent)
            self.update()
            return
        self.status = plan.text
        self.update()
        if exit_now and self.win is not None:
            QTimer.singleShot(300, QApplication.quit)

    # ---- studio87:// links and the single instance -----------------------
    def handle_link(self, text):
        """A link from a plugin's About page (or `focus`): bring the window up and show that product. Never executes anything."""
        if self.win is not None:
            self.win.setWindowState(self.win.windowState() & ~Qt.WindowState.WindowMinimized)       # not showNormal: it may be maximized
            self.win.show()
            self.win.raise_()
            self.win.activateWindow()
        if not text or text == "focus":
            return
        act = LK.parse(text, [p.repo for p in self.svc.products])
        if act is None or act.product is None:
            return
        if not self.rows:
            self.pending_link = text          # the list is still loading: show the product as soon as it is there
            return
        self.close_overlay()
        self.search.blockSignals(True)
        self.search.setText("")
        self.search.blockSignals(False)
        self.tab, self.home_tab = "all", None
        self.focus_repo = act.product
        self.refresh_list()
        for i, r in enumerate(self.view_rows):
            if r.product.repo == act.product:
                self.scroll.verticalScrollBar().setValue(i * (ROW_H + ROW_GAP))
                break
        self.update()

    # ---- optional GitHub sign in (OAuth device flow) -------------------------
    def start_signin(self):
        au = self.svc.auth
        self.signin_cancel = False
        self.show_signin(["Asking GitHub for a code..."])
        br = self.br

        def work():
            try:
                dev = au.start()
                br.signin.emit("code", dev.get("user_code", ""), dev.get("verification_uri", "https://github.com/login/device"))
                au.poll(dev, lambda: self.signin_cancel)
                br.signin.emit("ok", "", "")
            except Exception as e:
                br.signin.emit("error", str(e)[:200], "")
        self.pool.start(Job(work))

    def cancel_signin(self):
        self.signin_cancel = True
        self.close_overlay()

    def on_signin(self, kind, a, b):
        if self.overlay is None or self.overlay.title != SIGNIN:
            if kind == "ok":
                self.status = "Signed in to GitHub."
                self.update()
            return
        if kind == "code":
            self.show_signin_code(a, b)
        elif kind == "ok":
            self.close_overlay()
            self.status = "Signed in to GitHub. %s. The hourly limit is now 5000 requests." % self.svc.auth.status_line().replace("Signed in, t", "T")
        else:
            self.show_signin(["Sign in did not finish: %s" % a], button="Close")

    def sign_out(self):
        self.svc.auth.sign_out()
        self.status = "Signed out of GitHub."
        self.show_settings()


class FitView(QGraphicsView):
    """Fills the window exactly. (QGraphicsView.fitInView keeps a 2 pixel margin, which blurs the text at 100%.)"""

    def fill(self):
        r = self.sceneRect()
        if r.width() and r.height():
            self.setTransform(QTransform.fromScale(self.viewport().width() / r.width(), self.viewport().height() / r.height()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fill()


class MainWindow(QMainWindow):
    """Design size LW x LH (default 1047 x 1150, 960..1500 by 760..1500) shown at scale s. Dragging a corner scales
    everything (same shape); dragging a side changes only the width or only the height and the layout adapts."""

    def __init__(self, svc, screen_size=None):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        icon = ASSETS / "icon.png"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.scene = QGraphicsScene(0, 0, DW, DH)
        self.root = StudioRoot(svc, self)
        self.proxy = self.scene.addWidget(self.root)
        self.view = FitView(self.scene, self)
        self.view.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.view.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
        self.view.setBackgroundBrush(THEME.c("bg1"))
        self.setCentralWidget(self.view)
        for keys, name in (("Escape", "escape"), ("PgUp", "pgup"), ("PgDown", "pgdn"), ("Ctrl+Home", "home"), ("Ctrl+End", "end")):
            QShortcut(QKeySequence(keys), self, activated=lambda n=name: self.root.key(n))
        QApplication.instance().focusChanged.connect(self.root.on_focus)
        self._fixing = False
        self.LW, self.LH = DW, DH
        self.s_fit = fit_scale(screen_size or screen_available())
        self.s = self.s_fit
        self.setMinimumSize(1, 1)
        self._settle = QTimer(self)                  # a size the desktop gave is the normal one, unless it turns out to be maximized
        self._settle.setSingleShot(True)
        self._settle.setInterval(250)
        self._settle.timeout.connect(self._keep_given)
        self._remember = QTimer(self)                # one write after the last change of size, not one per step
        self._remember.setSingleShot(True)
        self._remember.setInterval(600)
        self._remember.timeout.connect(self.save_size)
        self.apply(*(self.last_size(screen_size or screen_available()) or (DW, DH, self.s_fit)))
        self._sized = True
        self.menus = Menus(self)
        self.root.b_menu.setVisible(not self.menus.native)
        self.root.relayout(self.LW, self.LH)

    def last_size(self, avail):
        """The size it had when it was closed, as (width, height, scale), made to fit this screen; None the first time."""
        w = self.root.svc.settings["window"]
        try:
            lw, lh, s = (float(x) for x in w)
        except (TypeError, ValueError):
            return None
        if not all(math.isfinite(x) and x > 0 for x in (lw, lh, s)):
            return None
        lw, lh = max(MINW, min(MAXW, lw)), max(MINH, min(MAXH, lh))
        s = max(S_MIN, min(s, S_MAX))
        room_w, room_h = avail[0], avail[1] - 36        # the title bar
        lw, lh = max(MINW, min(lw, room_w / s)), max(MINH, min(lh, room_h / s))      # first a smaller layout, only then smaller text
        return lw, lh, max(S_MIN, min(s, room_w / lw, room_h / lh))

    def save_size(self):
        """The normal size and whether it fills the screen are two things: leaving the full size brings the normal one back."""
        lw, lh, s = self._normal
        for key, now in (("window", [lw, lh, round(s, 4)]), ("maximized", self.big())):
            if self.root.svc.settings[key] != now:
                try:
                    self.root.svc.settings.set(key, now)
                except OSError:
                    pass

    def _keep_given(self):
        if not self.big():
            if self.LW > MAXW + 1 or self.LH > MAXH + 1:
                return self.apply(self.LW, self.LH, self.s)
            self._normal = (self.LW, self.LH, self.s)

    def big(self):
        return bool(self.windowState() & (Qt.WindowState.WindowMaximized | Qt.WindowState.WindowFullScreen))

    def open(self):
        self.showMaximized() if self.root.svc.settings["maximized"] is True else self.show()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange and getattr(self, "_sized", False) and not self.isMinimized():
            if self.big():
                self.fill_screen()
            else:
                self.apply(*self._normal)

    def fill_screen(self, s=None):
        """Maximized or full screen: the desktop decides the size, so only the layout and the scale adapt to it."""
        w, h = self.width(), self.height()
        low, high = max(w / MAXW, h / MAXH), min(w / MINW, h / MINH)
        self.s = high if low > high else max(low, min(high, s or self._normal[2]))
        self.LW, self.LH = round(w / self.s), round(h / self.s)
        self._last = self.size()
        self._lay_out()
        self._remember.start()

    def closeEvent(self, e):
        """Closing in the middle of an install waits until the product that is running is finished."""
        if self.root.installing:
            self.root.quit_after = True
            self.root.stop_queue()
            self.root.update()
            e.ignore()
        else:
            self.save_size()
            super().closeEvent(e)

    def apply(self, lw, lh, s):
        """Set design size and scale; the window becomes exactly lw*s by lh*s."""
        if self.big() and getattr(self, "_sized", False):
            return self.fill_screen(s)
        self.LW, self.LH = max(MINW, min(MAXW, round(lw))), max(MINH, min(MAXH, round(lh)))
        self.s = max(S_MIN, min(S_MAX, s))
        self._normal = (self.LW, self.LH, self.s)
        self._fixing = True
        self.resize(round(self.LW * self.s), round(self.LH * self.s))
        self._fixing = False
        self._last = self.size()
        self._lay_out()
        if getattr(self, "_sized", False):
            self._remember.start()

    def _lay_out(self):
        self.scene.setSceneRect(0, 0, self.LW, self.LH)
        self.root.b_zoom_fit.setText("%d%%" % round(self.s * 100))
        self.root.relayout(self.LW, self.LH)
        self.view.setSceneRect(0, 0, self.LW, self.LH)
        self.view.fill()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fixing or not hasattr(self, "_last"):
            return
        if self.big():
            return self.fill_screen()
        w, h = self.width(), self.height()
        ow, oh = self._last.width(), self._last.height()
        if abs(w - ow) > JUMP or abs(h - oh) > JUMP:      # no hand moves that far in one step: the desktop maximized or tiled it, and may only say so afterwards
            self.fill_screen(self.s)
            self._settle.start()
            return
        lw, lh, s = self.LW, self.LH, self.s
        if w != ow and h != oh:                      # corner: same shape, everything scales
            fw, fh = w / ow, h / oh
            s = s * (fw if abs(fw - 1) >= abs(fh - 1) else fh)
        elif w != ow:                                # side: only the width changes
            lw = w / s
        elif h != oh:                                # top or bottom: only the height changes
            lh = h / s
        self.apply(lw, lh, s)

    def reset_100(self):
        """Normal size for this screen (also: double click on a wood side)."""
        if self.big():
            self._normal = (DW, DH, self.s_fit)
            return self.showNormal()
        self.apply(DW, DH, self.s_fit)

    def zoom(self, step):
        self.apply(self.LW, self.LH, self.s + step)


def screen_available():
    scr = QApplication.primaryScreen()
    if scr is None:
        return (DW, DH)
    g = scr.availableGeometry()
    return (g.width(), g.height())


def fit_scale(avail):
    """Scale so the default window fits the screen (room for the title bar and frame); never larger than 1."""
    return max(S_MIN, min(1.0, (avail[0] - 24) / DW, (avail[1] - 70) / DH))


class LinkFilter(QObject):
    """macOS hands a clicked studio87:// link over as a QFileOpenEvent, not as a command line argument."""

    def __init__(self, cb):
        super().__init__()
        self.cb = cb

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.FileOpen:
            url = ev.url().toString() if ev.url().isValid() else ""
            if url:
                self.cb(url)
            return True
        return False


def run(argv=None, service=None, single_instance=True):
    argv = list(argv or [])
    app = QApplication.instance() or QApplication([sys.argv[0]] + argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Studio 87")
    link = LK.find_in_argv(argv)
    receiver = None
    if single_instance:
        from . import single
        if single.send(link or "focus"):        # a window is already open: it takes the link, this process ends
            return 0
        receiver = single.Receiver()
    load_fonts()
    svc = service or Service()
    win = MainWindow(svc)
    win.open()
    if receiver is not None:
        receiver.got.connect(win.root.handle_link)
    app._studio87 = (receiver, LinkFilter(win.root.handle_link))
    app.installEventFilter(app._studio87[1])
    if link:
        win.root.pending_link = link
    QTimer.singleShot(0, win.root.start_open_check)
    QTimer.singleShot(400, win.root.show_first_run)
    return app.exec()
