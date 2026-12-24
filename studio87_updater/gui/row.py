"""One product in the list: picture, name, what it is, status, what is new, and its buttons."""
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .. import model as MD
from ..selfupdate import SELF_REPO
from .theme import THEME
from .widgets import MONO, VC, W600, W700, Btn, Check, balanced, blurred, elide, font, glass, rounded, text_w

ROW_H, ROW_GAP = 172, 8
THUMB = QRect(48, 9, 310, 154)
TEXT_X, SIDE_W = 374, 154                     # text starts here; the button column takes SIDE_W on the right
STATUS_COLOR = {MD.UPDATE: "accent", MD.CURRENT: "good", MD.ERROR: "bad", MD.UNKNOWN_INSTALL: "info"}


def make_thumb(img):
    """(picture, blurred copy that fills the space beside it), twice the shown size so it stays sharp when scaled up."""
    w, h = THUMB.width() * 2, THUMB.height() * 2
    front = QPixmap.fromImage(img.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    return front, blurred(front, THUMB.width(), THUMB.height(), 24)


def paint_no_shot(p, rect, kind, confirmed):
    """A simple sketch of the kind of product; says 'no screenshot yet' once we know there is none."""
    p.fillRect(rect, THEME.c("glow1", .10))
    p.setPen(QPen(THEME.c("dim"), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    x, y = rect.center().x(), rect.center().y() - 8
    if kind == "logue":
        for i in range(7):
            p.drawRect(QRect(x - 35 + i * 10, y - 12, 10, 32))
    else:
        p.drawRoundedRect(QRect(x - 36, y - 16, 72, 42), 5, 5)
        if kind == "app":
            p.drawLine(x - 36, y - 5, x + 36, y - 5)
        else:
            for i in range(3):
                p.drawEllipse(QRect(x - 26 + i * 20, y - 2, 12, 12))
    if confirmed:
        p.setFont(font(14))
        p.drawText(QRect(rect.x(), rect.bottom() - 28, rect.width(), 20), Qt.AlignmentFlag.AlignCenter, "no screenshot yet")


class RowWidget(QWidget):
    def __init__(self, ui, parent):
        super().__init__(parent)
        self.ui, self.row = ui, None
        self.busy = None                      # (text, fraction or None) while it is being installed
        self.message, self.ok = "", True      # what happened to it last
        self._hover = self.bare = False
        self.check = Check(self)
        self.check.move(13, 75)
        self.b_main = Btn("Update", self, "primary", 16)
        self.b_log = Btn("Changelog", self, "normal", 16)
        self.b_git = Btn("GitHub", self, "normal", 16)
        self.b_roll = Btn("Roll back", self, "normal", 16)
        self.check.toggled.connect(lambda on: ui.toggle_select(self.row, on))
        self.b_main.clicked.connect(lambda: ui.update_rows([self.row]))
        self.b_log.clicked.connect(lambda: ui.show_changelog(self.row))
        self.b_git.clicked.connect(lambda: ui.open_url(self.row.product.github_url))
        self.b_roll.clicked.connect(lambda: ui.roll_back(self.row))
        B = ui.bubbles.attach
        B(self.check, "Tick to include this product in the batch button above the list.")
        B(self.b_main, self.main_tip)
        B(self.b_log, "Read the release notes for every version newer than the one you have.")
        B(self.b_git, "Open the project page in your browser.")
        B(self.b_roll, lambda: "Put back the version that was installed before the last update: %s. The newer one is removed." %
          (ui.svc.backups.describe(self.row.product.repo) if self.row is not None else "the previous version"))
        self.set_width(900)

    def set_width(self, w):
        self.resize(w, ROW_H)
        self.place_buttons()

    def place_buttons(self):
        """From the top, without a gap for the ones a row does not need."""
        shown = [self.b_git] if self.bare else [self.b_main, self.b_log, self.b_git, self.b_roll]
        for i, b in enumerate(shown):
            b.setGeometry(self.width() - 138, 10 + i * 38, 124, 32)

    def main_tip(self):
        r = self.row
        if r is None:
            return ""
        if r.status == MD.CURRENT:
            return "You have the newest version."
        if not r.can_install:
            return "No download for this one yet, or it is not set up for updates."
        if r.product.repo == SELF_REPO and not self.ui.svc.offline:
            return "Download the newer Gear Updater, check its SHA256, then hand over to its installer. In Update all it goes last."
        return self.ui.blocked(r) or (
            "Download, verify the SHA256 checksums, then install %s. Installers are not code-signed: Windows or macOS may show a warning. "
            "Nothing is installed until you click." % (r.latest.version or r.latest.tag))

    def bind(self, row, message=("", True)):
        self.row, self.busy = row, None
        self.message, self.ok = message
        self.refresh_buttons()
        self.check.blockSignals(True)
        self.check.setChecked(row.product.repo in self.ui.selected)
        self.check.blockSignals(False)
        self.check.setAccessibleName("Select " + row.product.name)
        self.update()

    def refresh_buttons(self):
        r = self.row
        if r is None:
            return
        idle = self.busy is None and not self.ui.installing and not self.ui.self_busy
        self.b_main.setText("Up to date" if r.status == MD.CURRENT else
                            r.action_label if r.status in (MD.UPDATE, MD.NOT_INSTALLED, MD.UNKNOWN_INSTALL) else "Unavailable")
        self.b_main.kind = "primary" if r.status in (MD.UPDATE, MD.NOT_INSTALLED) else "normal"
        ready = r.can_install and r.status != MD.CURRENT and idle and not self.ui.svc.install_disabled_reason(r)
        self.b_main.setEnabled(ready)
        self.check.setEnabled(ready)
        self.b_roll.setVisible(r.status != MD.GITHUB_ONLY and self.ui.svc.backups.has(r.product.repo))
        self.b_roll.setEnabled(idle)
        self.bare = r.status in (MD.GITHUB_ONLY, MD.NO_RELEASE)        # nothing to install yet: the GitHub button only
        for b in (self.b_main, self.b_log, self.check):
            b.setVisible(not self.bare)
        self.place_buttons()
        self.b_log.setEnabled(bool(r.releases))
        self.b_main.update()

    def set_busy(self, text, frac=None):
        self.busy = (text, frac)
        self.refresh_buttons()
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    # ---- painting -------------------------------------------------------
    def paintEvent(self, e):
        r = self.row
        if r is None:
            return
        T, up = THEME, THEME.up
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        focus = r.product.repo == self.ui.focus_repo
        glass(p, self.rect(), 14, line=.26 if self._hover else .13, edge=T.c("accent") if focus else None)
        self.paint_thumb(p, r)
        x, w, y = TEXT_X, self.width() - TEXT_X - SIDE_W, 9

        nf, tf = font(25, W700), font(12, W600, spacing=1)
        chip = text_w(r.product.tag, tf) + 16
        name = elide(r.product.name, nf, w - chip - 12)
        p.setFont(nf)
        p.setPen(T.c("title"))
        p.drawText(QRect(x, y, w, 30), VC, name)
        cr = QRectF(x + text_w(name, nf) + 10.5, y + 7.5, chip, 18)
        p.setPen(QPen(T.c("info"), 1))
        p.setBrush(T.shade(.2))
        p.drawRoundedRect(cr, 9, 9)
        p.setFont(tf)
        p.drawText(cr.adjusted(1, 0, 1, 0), Qt.AlignmentFlag.AlignCenter, r.product.tag)
        y += 34

        f = font(17 + up)
        p.setFont(f)
        p.setPen(T.c("soft"))
        about = r.product.about or "Open the project page to see what it is and how to get it."
        for line in balanced(about, p.fontMetrics(), w):
            p.drawText(QRect(x, y, w, 21 + up), VC, line)
            y += 21 + up
        y += 7
        self.paint_status(p, r, x, y, w)
        y += 27
        if r.whats_new:
            hf, f = font(15 + up, W600), font(15 + up)
            p.setFont(hf)
            p.setPen(T.c("info"))
            p.drawText(QRect(x, y, 60, 20), VC, "New")
            nx = text_w("New", hf) + 10
            p.setFont(f)
            p.setPen(T.c("dim"))
            p.drawText(QRect(x + nx, y, w - nx, 20), VC, elide(r.whats_new, f, w - nx))
        f = font(14)
        p.setFont(f)
        p.setPen(T.c("dim"))
        p.drawText(QRect(x, 145, w, 18), VC, elide(self.meta(r), f, w))
        p.end()

    def meta(self, r):
        if r.latest is None:
            return "Nothing to install yet. The project page shows what it will be." if r.status == MD.NO_RELEASE else ""
        a = r.latest.zip_asset(self.ui.svc.system)
        bits = [MD.nice_date(r.latest.published), MD.human_size(a.size) if a else "no download for this system", MD.method_text(r, self.ui.svc.system),
                "test build" if r.latest.is_test_build else "", "saved list" if r.from_cache else ""]
        return "   \u00b7   ".join(b for b in bits if b)

    def paint_thumb(self, p, r):
        pics = self.ui.thumbs.get(r.product.repo)
        p.save()
        p.setClipPath(rounded(THUMB, 9))
        p.fillRect(THUMB, THEME.c("display"))
        if pics is None:
            paint_no_shot(p, THUMB, r.product.kind, r.product.repo in self.ui.noshot)
        else:
            front, back = pics
            p.drawPixmap(THUMB, back)
            p.fillRect(THUMB, THEME.shade(.45))
            k = min(THUMB.width() / front.width(), THUMB.height() / front.height())
            w, h = front.width() * k, front.height() * k
            p.drawPixmap(QRectF(THUMB.x() + (THUMB.width() - w) / 2, THUMB.y() + (THUMB.height() - h) / 2, w, h), front, QRectF(front.rect()))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(THEME.light(.14), 1))
        p.drawRoundedRect(QRectF(THUMB).adjusted(.5, .5, -.5, -.5), 9, 9)

    def paint_status(self, p, r, x, y, w):
        T, f = THEME, font(17, W600)
        p.setFont(f)
        if self.busy:
            text, frac = self.busy
            bar = QRectF(x, y + 7, 190, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T.shade(.45))
            p.drawRoundedRect(bar, 4, 4)
            full = 0 if text.startswith("Waiting") else 1 if frac is None else frac
            if full > 0:
                g = QLinearGradient(bar.topLeft(), bar.topRight())
                g.setColorAt(0, T.c("info"))
                g.setColorAt(1, T.c("good"))
                p.setBrush(g)
                p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(8, bar.width() * full), 8), 4, 4)
            p.setPen(T.c("text"))
            p.drawText(QRect(x + 202, y, w - 202, 22), VC, elide(text, f, w - 202))
            return
        col = ("good" if self.ok else "bad") if self.message else STATUS_COLOR.get(r.status, "dim")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.c(col, .25))
        p.drawEllipse(QPointF(x + 4.5, y + 11), 7.5, 7.5)
        p.setBrush(T.c(col))
        p.drawEllipse(QPointF(x + 4.5, y + 11), 4.5, 4.5)
        text = elide(self.message or MD.status_line(r), f, w - 17)
        p.setPen(T.c(col))
        p.drawText(QRect(x + 17, y, w - 17, 22), VC, text)
        if not self.message:
            self.paint_versions(p, r, x + 17 + text_w(text, f) + 14, y)

    def paint_versions(self, p, r, x, y):
        """0.2.2 -> 0.2.4 for an update, otherwise the one version that matters."""
        f, new = font(14, family=MONO), (r.latest.version or r.latest.tag) if r.latest else ""
        old = r.installed.version if r.installed and r.status in (MD.UPDATE, MD.CURRENT) else ""
        p.setFont(f)
        p.setPen(THEME.c("soft"))
        if r.status != MD.UPDATE:
            p.drawText(QRect(x, y, 160, 22), VC, old or new)
            return
        p.drawText(QRect(x, y, 160, 22), VC, old)
        x += text_w(old, f) + 8
        p.setPen(QPen(THEME.c("soft"), 1.4))
        p.drawLine(QPointF(x, y + 11), QPointF(x + 16, y + 11))
        p.drawPolyline([QPointF(x + 12.5, y + 7.5), QPointF(x + 16.3, y + 11), QPointF(x + 12.5, y + 14.5)])
        p.setPen(THEME.c("accent"))
        p.drawText(QRect(x + 25, y, 160, 22), VC, new)
