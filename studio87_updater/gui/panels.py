"""Everything that opens on top of the list: Settings, About, Changelog, confirm, Results, sign in, the welcome note."""
from html import escape

from PySide6.QtCore import QRect, QRectF, Qt, QUrl
from PySide6.QtGui import QPainter, QPen, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QLineEdit, QTextBrowser, QWidget

from .. import __version__
from .. import batch as BA
from .. import mode as MODE
from .. import model as MD
from .menus import KEYS
from .theme import LOOKS, THEME
from .widgets import MONO, VC, W500, W600, W700, Btn, Seg, Switch, blurred, font, glass, rounded, wrap_lines

KOFI = "https://ko-fi.com/studio87"
SIGNIN = "Sign in with GitHub"
PAD, SET_H, FOOT_H = 24, 58, 72


def air_out(doc):
    """Release notes come out cramped: more room between lines and paragraphs, smaller indents."""
    doc.setIndentWidth(18)
    cur = QTextCursor(doc)
    block = doc.begin()
    while block.isValid():
        f = block.blockFormat()
        f.setLineHeight(118, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        f.setBottomMargin(4 if block.textList() else 9)
        cur.setPosition(block.position())
        cur.setBlockFormat(f)
        block = block.next()


class NotesView(QTextBrowser):
    """Shows text from releases. Pictures in it are never loaded, not from the network and not from this computer."""

    def loadResource(self, kind, url):
        return None


class CodeBox(QLineEdit):
    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if not self.hasSelectedText():          # a plain click; dragging over a part of it still works
            self.selectAll()


class Panel(QWidget):
    """A sheet of glass in the middle of the window; the window behind it goes out of focus.
    Text (sub, lines) and settings rows are stacked from the top, buttons sit at the bottom."""

    def __init__(self, root, title, w=720):
        super().__init__(root)
        self.root, self.title, self.w = root, title, w
        self.sub, self.lines, self.sets = "", [], []      # lines: text or (text, style); sets: (title, note, control)
        self.browser, self.browser_h = None, 0
        self.code = None
        self.behind = blurred(root.grab(), root.width(), root.height())
        self.holder = QWidget(self)
        self.holder.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.left, self.right = [], []

    # ---- content --------------------------------------------------------
    def button(self, text, fn, tip="", kind="normal", left=False):
        b = Btn(text, self.holder, kind)
        b.clicked.connect(lambda _=False: fn())
        if tip:
            self.root.bubbles.attach(b, tip)
        (self.left if left else self.right).append(b)
        return b

    def done(self, text="Done"):
        return self.button(text, self.root.close_overlay, "Close this panel. Escape or a click beside it does the same.", "primary")

    def setting(self, title, note, control, tip=""):
        control.setParent(self.holder)
        for w in getattr(control, "buttons", {"": control}).values():
            w.setAccessibleName("%s: %s" % (title, w.text()) if w.text() else title)
            if tip:
                self.root.bubbles.attach(w, tip[w.text()] if isinstance(tip, dict) else tip)
        self.sets.append((title, note, control))

    def log(self, h):
        """The scrolling text box (release notes, results). Links are never opened and nothing is loaded from the network."""
        tb = NotesView(self.holder)
        tb.setOpenLinks(False)
        tb.setFrameShape(QTextBrowser.Shape.NoFrame)
        tb.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tb.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tb.setStyleSheet("QTextBrowser{background:rgba(0,0,0,87);color:%s;border:1px solid %s;border-radius:12px;padding:10px 14px;}" % (
            THEME.css("soft"), THEME.css("tint", .1)))
        tb.setFont(font(17 + THEME.up))
        self.browser, self.browser_h = tb, h
        return tb

    def code_box(self, code):
        """A code to type somewhere else: large, one click selects all of it, Ctrl+C copies it."""
        e = self.code = CodeBox(code, self.holder)
        e.setReadOnly(True)
        e.setAccessibleName("Code to type on GitHub")
        e.setFont(font(34, W500, MONO, spacing=3))
        e.setAlignment(Qt.AlignmentFlag.AlignCenter)
        e.setStyleSheet("QLineEdit{background:rgba(0,0,0,87);color:%s;border:1px solid %s;border-radius:12px;selection-background-color:%s;selection-color:%s;}" % (
            THEME.css("text"), THEME.css("tint", .16), THEME.css("primary"), THEME.css("primary_text")))
        self.root.bubbles.attach(e, "Click to select the whole code, then copy it with Ctrl+C (Cmd+C on a Mac), or use the Copy code button.")

    # ---- layout ---------------------------------------------------------
    def styled(self):
        """[(text line, font, colour, line height, gap above)] for sub and lines."""
        up, out = THEME.up, []
        w = self.w - 2 * PAD
        for text, style in [(self.sub, "sub")] + [ln if isinstance(ln, tuple) else (ln, "") for ln in self.lines]:
            f, col, lh, gap = {"sub": (font(16 + up), "dim", 21, 0), "": (font(17 + up), "soft", 23 + up, 12), "strong": (font(17 + up), "text", 23 + up, 12),
                               "warn": (font(17 + up), "accent", 23 + up, 12), "code": (font(14, family=MONO), "text", 21, 12)}[style]
            p = QPainter(self.behind)           # metrics that match the paint device
            p.setFont(f)
            fm = p.fontMetrics()
            p.end()
            for i, line in enumerate(wrap_lines(text, fm, w)):
                out.append((line, f, col, lh, gap if i == 0 else 0))
        return out

    def relayout(self):
        W, H = self.root.W, self.root.H
        self.setGeometry(0, 0, W, H)
        self.text = self.styled()
        y = 20 + 34 + sum(t[3] + t[4] for t in self.text)
        if self.code is not None:
            self.code.setGeometry(PAD, y + 14, self.w - 2 * PAD, 62)
            y += 76
        self.sets_y = y + 8
        if self.sets:
            y = self.sets_y + SET_H * len(self.sets)
        if self.browser is not None:
            self.browser.setGeometry(PAD, y + 12, self.w - 2 * PAD, self.browser_h)
            y += 12 + self.browser_h
        self.h = y + (FOOT_H if self.left or self.right else PAD) + (0 if self.sets else 2)
        self.card = QRect((W - self.w) // 2, (H - self.h) // 2, self.w, self.h)
        self.holder.setGeometry(self.card)
        for i, (_, _, c) in enumerate(self.sets):
            c.move(self.w - PAD - c.width(), self.sets_y + i * SET_H + (SET_H - c.height()) // 2)
        x = PAD
        for b in self.left:
            b.setGeometry(x, self.h - 54, max(104, b.natural()), 36)
            x += b.width() + 8
        x = self.w - PAD
        for b in reversed(self.right):
            bw = max(104, b.natural())
            b.setGeometry(x - bw, self.h - 54, bw, 36)
            x -= bw + 8
        self.update()

    def open(self):
        self.relayout()
        self.show()
        self.raise_()
        return self

    def mousePressEvent(self, e):
        """A click beside the sheet closes it, like the Done button."""
        if not self.card.contains(e.position().toPoint()):
            self.root.close_overlay()
        e.accept()

    def wheelEvent(self, e):
        e.accept()                  # the list behind stays where it is

    def paintEvent(self, e):
        T, c = THEME, self.card
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        inner = QRect(self.root.CHEEK, 0, self.width() - 2 * self.root.CHEEK, self.height())
        p.setClipRect(inner)
        p.drawPixmap(self.rect(), self.behind)
        p.fillRect(inner, T.shade(.5))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(14):                                 # soft shadow
            p.setBrush(T.shade(.028))
            p.drawRoundedRect(QRectF(c).adjusted(-26 + 2 * i, -12 + 2 * i, 26 - 2 * i, 40 - 2 * i), 30, 30)
        p.fillPath(rounded(c, 18), T.c("solid", .84))
        glass(p, c, 18, .15, .07, .2, .28)
        p.translate(c.topLeft())
        p.setFont(font(28, W700))
        p.setPen(T.c("text"))
        p.drawText(QRect(PAD, 20, self.w - 2 * PAD, 34), VC, self.title)
        y = 54
        for line, f, col, lh, gap in self.text:
            p.setFont(f)
            p.setPen(T.c(col))
            p.drawText(QRect(PAD, y + gap, self.w - 2 * PAD, lh), VC, line)
            y += gap + lh
        for i, (title, note, ctl) in enumerate(self.sets):
            y = self.sets_y + i * SET_H
            if i:
                p.setPen(QPen(T.c("tint", .1), 1))
                p.drawLine(PAD, y, self.w - PAD, y)
            p.setFont(font(18, W600))
            p.setPen(T.c("text"))
            p.drawText(QRect(PAD, y + 8, 400, 22), VC, title)
            p.setFont(font(15 + T.up))
            p.setPen(T.c("dim"))
            p.drawText(QRect(PAD, y + 30, self.w - 3 * PAD - ctl.width(), 19), VC, note)
        p.end()


class Panels:
    """The show_... half of the window (StudioRoot inherits it)."""

    def close_overlay(self):
        if self.overlay is not None:
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay = None
            self.bubbles.hide()

    def _panel(self, title, w=720):
        self.close_overlay()
        self.overlay = Panel(self, title, w)
        return self.overlay

    def show_results(self):
        """One line per product, and Retry failed for the ones that did not finish."""
        res = self.last_results
        if not res:
            return
        ov = self._panel("Results")
        ov.sub = BA.summary(res)
        html = []
        for r in res:
            mark = "Done" if r.ok else "Stopped" if r.cancelled else "Failed"
            html.append('<p style="margin:0 0 12px"><b style="color:%s">%s</b>&nbsp; <b style="color:%s">%s</b><br>%s</p>' % (
                THEME.t["good" if r.ok else "bad"], mark, THEME.t["text"], escape(r.name), escape(r.message)))
        ov.log(min(480, 34 + 56 * len(res))).setHtml("".join(html))
        todo = BA.retryable(res)
        if todo:
            b = ov.button("Retry failed (%d)" % len(todo), self.retry_failed,
                          "Run only the products that did not finish again. A download that was cut off continues where it stopped.")
            b.setEnabled(not self.svc.offline_text())
        ov.done()
        ov.open()

    def show_self_update(self, plan):
        ov = self._panel("Update the updater")
        ov.sub = "Studio 87 Gear Updater %s is verified and saved." % plan.version
        ov.lines = [plan.text, (plan.command, "code"), "Saved in: %s" % plan.file.parent]
        ov.button("Copy command", lambda: QApplication.clipboard().setText(plan.command), "Copy the line above, to paste in a terminal.", left=True)
        ov.button("Open folder", lambda: self.open_url(QUrl.fromLocalFile(str(plan.file.parent)).toString()), "Show the downloaded file.", left=True)
        ov.done()
        ov.open()

    def show_changelog(self, row):
        if row is None or not row.releases:
            return
        ov = self._panel("%s changelog" % row.product.name)
        inst = row.installed.version if row.installed else None
        ov.sub = "%s, latest %s" % ("Installed %s" % inst if inst else MD.installed_text(row).capitalize(), row.latest.version or row.latest.tag)
        md = ["## %s  (%s)\n\n%s\n" % (r.name or r.tag, MD.nice_date(r.published), r.body or "No release notes.") for r in row.notes() or row.releases[:1]]
        tb = ov.log(440)
        tb.setMarkdown("\n---\n".join(md))
        air_out(tb.document())
        bar = tb.verticalScrollBar()

        def page(d):
            bar.setValue(bar.value() + d * (tb.viewport().height() - 24))
        ov.button("Page up", lambda: page(-1), "Show the previous page of the release notes.", left=True)
        ov.button("Page down", lambda: page(1), "Show the next page of the release notes.", left=True)
        ov.button("Refresh now", lambda: self.refresh_one(row), "Ask GitHub directly about this product, for the newest answer right now. Uses 1 of the 60 free requests per hour.")
        ov.button("Open on GitHub", lambda: self.open_url(row.latest.html_url or row.product.github_url), "Open this release in your browser.")
        ov.done()
        ov.open()

    def show_confirm(self, rows):
        ov = self._panel(MD.confirm_title(rows))
        ov.sub = "Each one is downloaded, checked, then installed. A failed check stops only that product."
        shown = ["%s %s" % (r.product.name, r.latest.version or r.latest.tag) for r in rows[:12]]
        ov.lines = [(", ".join(shown) + (" and %d more" % (len(rows) - 12) if len(rows) > 12 else ""), "strong"),
                    ("The installers are not code-signed, so Windows or macOS may show an \"unknown publisher\" warning. The code is open on GitHub "
                     "and the checksum is verified here. Your presets are never touched.", "warn")]
        ov.button("Cancel", self.close_overlay, "Go back. Nothing is downloaded or installed.")
        ov.button(MD.confirm_button(rows), lambda: self.run_queue(rows),
                  "Start now: each product is downloaded, its SHA256 checked, then installed, one after another. One failure does not stop the others.", "primary")
        ov.open()

    def show_first_run(self):
        """One time only: say how installing works on this system (admin once, or none)."""
        s = self.svc.settings
        if s["mode_seen"] or self.overlay is not None:
            return
        s.set("mode_seen", True)
        ov = self._panel("Welcome", 600)
        ov.sub = "Two things to know before the first update."
        ov.lines = [MODE.EXPLAIN[self.svc.system], "Nothing is installed without your click, and every download is checked against its SHA256."]
        ov.button("Open Settings", self.show_settings, "Change the install mode, the look and the text size.")
        ov.done("Got it")
        ov.open()

    def show_settings(self):
        s, svc, au = self.svc.settings, self.svc, self.svc.auth
        ov = self._panel("Settings")
        ov.sub = "Saved on this computer only."

        def again(fn):
            """Change something, then show the panel again with the new state."""
            def run(*a):
                fn(*a)
                self.show_settings()
            return run

        def choice(title, note, key, options, tips, fn=None):
            seg = Seg(options, s[key] if key != "install_mode" else svc.mode)
            seg.picked.connect(again(fn or (lambda k: s.set(key, k))))
            ov.setting(title, note, seg, tips)

        def switch(title, note, key, tip):
            sw = Switch(bool(s[key]))
            sw.toggled.connect(again(lambda on: (s.set(key, on), self.apply_look())))
            ov.setting(title, note, sw, tip)

        def action(title, note, text, fn, tip):
            b = Btn(text)
            b.resize(b.natural(), 36)
            b.clicked.connect(again(lambda *_: fn()))
            ov.setting(title, note, b, tip)
            return b

        choice("Look", "Changes every colour at once.", "theme", [(k, v["label"]) for k, v in LOOKS.items()],
               "Switch the whole window to this look now.", self.set_look)
        switch("Large text", "Bigger descriptions and notes.", "large_text", "Makes the reading text bigger. The window keeps its size.")
        switch("Hover bubbles", "Short help after a second on a button.", "bubbles", "Switch the info bubbles on or off.")
        if svc.system == "linux":
            choice("Linux plugins go to", {"auto": "Flatpak extension if one is installed, otherwise ~/.vst3.", "native": "Always ~/.vst3, for DAWs that are not Flatpaks.",
                                           "flatpak": "Always the Flatpak extension, for Flatpak DAWs."}[s["linux_target"]],
                   "linux_target", [("auto", "Automatic"), ("native", "VST3 folder"), ("flatpak", "Flatpak DAW")],
                   "Linux never needs administrator rights. A Flatpak DAW must use the same Freedesktop runtime as the extension.")
        else:
            choice("Install for", "One administrator prompt per batch, never one per plugin." if svc.mode == "all-users" else
                   "Your own plugin folder when possible, else one prompt per batch.", "install_mode", [("all-users", "All users"), ("just-me", "Just for me")],
                   {"All users": "Use each product's own installer, for every user of this computer. The app itself starts without a prompt.",
                    "Just for me": "Put plugins in your own VST3 folder, without a prompt, when the release allows it. A release that holds only an installer needs administrator rights: Windows asks once for the whole batch."})
        note = au.status_line() if au.signed_in or "expired" in au.status_line() else "Optional. Raises the hourly limit from 60 to 5000 requests."
        b = Btn("Sign out" if au.signed_in else "Sign in")
        b.resize(b.natural(), 36)
        b.clicked.connect(lambda: self.sign_out() if au.signed_in else self.start_signin())
        ov.setting("GitHub account", note, b, "No permissions are requested. The list works without it.")

        def keep(k):
            s.set("token_storage", k)
            au.store.session_only = k == "session"
        choice("Keep sign in", "In the system keychain, or a file only you can read." if s["token_storage"] == "auto" else "In memory only, gone when the app closes.",
               "token_storage", [("auto", "On this computer"), ("session", "This session only")],
               {"On this computer": "The token goes into the system keychain; if there is none (Flatpak) into an encrypted file in the app data folder that only you can read (casual protection only).",
                "This session only": "The token is kept in memory only and is gone when you close the app."}, keep)
        action("Saved list", "For offline use: list and pictures, at most %s." % MD.human_size(svc.caches.cap), "Clear %s" % MD.human_size(svc.caches.size()), self.clear_cache,
               "Plugins and settings are not touched. The next check downloads the list again.")
        action("Previous versions", "Kept for Roll back, at most %s." % MD.human_size(svc.backups.cap), "Clear %s" % MD.human_size(svc.backups.total_size()), self.clear_backups,
               "Installed plugins are not touched. Roll back is gone until the next update.")
        switch("Keep installers", "Kept in %s." % svc.short_path(svc.kept_folder()) if s["keep_installers"] else "Off: each download is deleted right after it is installed.",
               "keep_installers", "On: the zip with the installers of every system goes to your Downloads folder after the install. Nothing in that folder is ever deleted by this app.")
        ov.done()
        ov.open()

    def show_keys(self):
        ov = self._panel("Keyboard shortcuts", 560)
        ov.sub = "On a Mac use Cmd in place of Ctrl."
        ov.lines = KEYS.split("\n")
        ov.done()
        ov.open()

    def show_about(self):
        ov = self._panel("Studio 87 Gear Updater")
        ov.sub = "Version %s, free and open source (AGPL-3.0-or-later)" % __version__
        remove = {"linux": "flatpak uninstall --user io.github.speakingcolors.Studio87GearUpdater", "windows": "use Settings, Apps, Studio 87 Gear Updater",
                  "macos": "use the Uninstall app in Applications"}[self.svc.system]
        ov.lines = [
            "Shows every Studio 87 plugin and app, tells you which have a newer version on GitHub, and updates one, several or all of them.",
            "It collects nothing: no telemetry, no account, no background checks. It reads public release data when you open it or click Check for updates, "
            "and downloads a release only when you ask.",
            "Every download is checked against its SHA256 before it is used, and refused if it does not match. The last version of each plugin is kept, so Roll back works.",
            "The installers are not code-signed: Windows may say \"unknown publisher\", macOS may need Privacy and Security, Open Anyway. Your presets are never touched.",
            "Its settings are in %s. To remove it: %s" % (self.svc.short_path(self.svc.data_dir), remove)]
        ov.button("Ko-fi (optional tip)", lambda: self.open_url(KOFI), "Opens the Studio 87 Ko-fi page in your browser. Nothing is locked behind it.", left=True)
        ov.button("GitHub", lambda: self.open_url("https://github.com/SpeakingColors/gearupdater"), "Open the source code and the releases of this updater.", left=True)
        ov.done()
        ov.open()

    def show_signin(self, lines, sub="Optional. No permissions are requested.", button="Cancel"):
        ov = self._panel(SIGNIN, 600)
        ov.sub, ov.lines = sub, lines
        ov.button(button, self.cancel_signin, "Stop signing in. Nothing is stored.")
        ov.open()

    def show_signin_code(self, code, url):
        """The one-time code. The browser opens on a click, so the code is never hidden behind it before it is copied."""
        ov = self._panel(SIGNIN, 600)
        ov.sub = "Optional. No permissions are requested."
        ov.lines = ["Copy this code, then paste it on %s. This window waits until you approve it there." % url.replace("https://", "")]
        ov.code_box(code)

        def copy():
            QApplication.clipboard().setText(code)
            b_copy.setText("Copied")

        def copy_and_open():
            copy()
            self.open_url(url)
        ov.button("Cancel", self.cancel_signin, "Stop signing in. Nothing is stored.", left=True)
        b_copy = ov.button("Copy code", copy, "Put the code on the clipboard, to paste it with Ctrl+V.")
        ov.button("Copy and open GitHub", copy_and_open, "Copy the code and open the GitHub page in your browser. Paste it there with Ctrl+V.", "primary")
        ov.open()
