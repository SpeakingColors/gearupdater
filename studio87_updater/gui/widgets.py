"""Custom painted glass widgets. Everything is laid out in design pixels; the window scales them uniformly."""
import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from .theme import LOOKS, THEME

ASSETS = Path(__file__).resolve().parents[1] / "assets"
COND, MONO = "Barlow Condensed", "JetBrains Mono"
W500, W600, W700 = QFont.Weight.Medium, QFont.Weight.DemiBold, QFont.Weight.Bold
VC = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip        # letters like g and p keep their tails in a tight line
HC = Qt.AlignmentFlag.AlignHCenter
_cats = {}


def font(px, weight=W500, family=COND, italic=False, spacing=0.0):
    f = QFont(family)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setItalic(italic)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing or .01)      # not 0: that would draw "--" as one long dash
    return f


def text_w(text, f):
    return QFontMetrics(f).horizontalAdvance(text)


def elide(text, f, w):
    return QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, max(0, int(w)))


def wrap_lines(text, fm, width, max_lines=99):
    """Greedy word wrap. The last allowed line ends in an ellipsis when the text is longer; a word that is too long is cut."""
    lines, cur = [], ""
    for w in (text or "").split():
        while fm.horizontalAdvance(w) > width and len(w) > 1:
            n = max(1, next((i for i in range(len(w), 0, -1) if fm.horizontalAdvance(w[:i]) <= width), 1))
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:n])
            w = w[n:]
        t = (cur + " " + w).strip()
        if not cur or fm.horizontalAdvance(t) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        rest = " ".join(lines[max_lines - 1:])
        lines = lines[:max_lines - 1] + [fm.elidedText(rest, Qt.TextElideMode.ElideRight, width)]
    return lines


def balanced(text, fm, width, max_lines=2):
    """Like wrap_lines, but both lines end up about equally long (no single word alone on the last line)."""
    lines = wrap_lines(text, fm, width, max_lines)
    if len(lines) != 2 or lines[-1].endswith("\u2026"):
        return lines
    lo, hi = width // 2, width
    while hi - lo > 4:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if len(wrap_lines(text, fm, mid, 9)) <= 2 else (mid, hi)
    return wrap_lines(text, fm, hi, max_lines)


def rounded(rect, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), r, r)
    return path


def glass(p, rect, radius, hi=.095, lo=.045, line=.13, rim=.16, edge=None):
    """A translucent sheet: lighter at the top, a thin edge and a bright rim along the top edge."""
    r = QRectF(rect)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, THEME.c("tint", hi))
    g.setColorAt(1, THEME.c("tint", lo))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(r, radius, radius)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if rim:
        g = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + max(3, radius)))
        g.setColorAt(0, THEME.light(rim))
        g.setColorAt(1, THEME.light(0))
        p.setPen(QPen(g, 1))
        p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1, radius - 1)
    p.setPen(QPen(edge or THEME.c("tint", line), 2 if edge else 1))
    d = 1 if edge else .5
    p.drawRoundedRect(r.adjusted(d, d, -d, -d), radius, radius)


def backdrop(w, h):
    """The still picture behind the glass: a dark gradient with three soft glows in the look's colours."""
    pm = QPixmap(w, h)
    p = QPainter(pm)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, THEME.c("bg0"))
    g.setColorAt(1, THEME.c("bg1"))
    p.fillRect(0, 0, w, h, g)
    ga = THEME.t["ga"]
    for key, a, x, y, rx, ry in (("glow1", ga, .16, .04, 520, 420), ("glow2", ga, .92, .46, 640, 560), ("glow1", ga * .7, .22, 1, 560, 420)):
        p.save()
        p.translate(w * x, h * y)
        p.scale(1, ry / rx)
        g = QRadialGradient(0, 0, rx)
        g.setColorAt(0, THEME.c(key, a))
        g.setColorAt(1, THEME.c(key, 0))
        p.fillRect(QRectF(-rx, -rx, 2 * rx, 2 * rx), g)
        p.restore()
    p.end()
    return pm


def blurred(pm, w, h, step=14):
    """A cheap wide blur: shrink, then grow in smooth steps."""
    ignore, smooth = Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    for k in (step, step * 1.6, step, step / 2, step / 4, 1):
        pm = pm.scaled(max(2, round(w / k)), max(2, round(h / k)), ignore, smooth)
    return pm


def paint_cat(p, rect):
    """The Studio 87 cat head in glass (see LOGO.txt), in the colours of the current look."""
    if THEME.name not in _cats:
        svg = (ASSETS / "cat-head.svg").read_text(encoding="utf-8")
        swap = dict(zip(LOOKS["purr"]["logo"], THEME.t["logo"]))        # the file holds the PurrOne colours
        svg = re.sub("|".join(swap), lambda m: swap[m.group()], svg)
        _cats[THEME.name] = QSvgRenderer(QByteArray(svg.encode()))
    _cats[THEME.name].render(p, QRectF(rect))


def paint_wood(p, rect, left):
    """The suite's walnut, one picture per side, stretched to the cheek with a thin black edge."""
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(rect, wood(left))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(THEME.shade(.6), 1))
    p.drawRect(QRectF(rect).adjusted(.5, .5, -.5, -.5))


_wood = {}


def wood(left):
    if left not in _wood:
        _wood[left] = QPixmap(str(ASSETS / ("wood-left.jpg" if left else "wood-right.jpg")))
    return _wood[left]


class Btn(QAbstractButton):
    """kind: 'normal' and 'primary' (glass and filled buttons), 'tab' and 'seg' (one choice in a tray), 'flat' (text only)."""

    def __init__(self, text, parent=None, kind="normal", px=17, family=COND):
        super().__init__(parent)
        self.setText(text)
        self.kind, self.px, self.family = kind, px, family
        self.count = None               # tabs: the number after the label
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(kind in ("tab", "seg"))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def label_font(self):
        return font(self.px, W500 if self.family == MONO else W600, self.family, spacing=0 if self.family == MONO else .3)

    def natural(self, pad=14):
        w = text_w(self.text(), self.label_font())
        if self.count is not None:
            w += 5 + text_w(str(self.count), font(self.px))
        return w + 2 * pad

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        T, on, hot = THEME, self.isEnabled(), self._hover and self.isEnabled()
        r = QRectF(self.rect())
        rad = min(10, r.height() * .29)
        fg = T.c("text") if on else T.c("dim")
        if self.isDown() and on:
            p.translate(0, 1)
        if self.kind in ("normal", "primary") and not on:
            glass(p, r, rad, .035, .035, .08, 0)
        elif self.kind == "primary":
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            k = 108 if hot else 100
            g.setColorAt(0, T.c("primary").lighter(k))
            g.setColorAt(1, T.c("primary2").lighter(k))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(r, rad, rad)
            glass(p, r, rad, 0, 0, 0, .5)
            fg = T.c("primary_text")
        elif self.kind == "normal":
            glass(p, r, rad, .22 if hot else .13, .12 if hot else .06, .3 if hot else .16, .14)
        elif self.isChecked():
            glass(p, r, rad, .26, .14, .23, .25)
        else:
            if hot:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(T.c("tint", .09))
                p.drawRoundedRect(r, rad, rad)
            fg = T.c("text") if hot else T.c("soft") if on else T.c("dim")
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(T.c("info"), 2))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), rad, rad)
        f = self.label_font()
        p.setFont(f)
        p.setPen(fg)
        if self.count is None:
            p.drawText(self.rect(), VC | HC, self.text())
            return
        n, nf = str(self.count), font(self.px)
        tw = text_w(self.text(), f)
        x = (self.width() - tw - 5 - text_w(n, nf)) // 2
        p.drawText(QRect(x, 0, tw + 4, self.height()), VC, self.text())
        p.setFont(nf)
        p.setPen(T.c("accent") if self.isChecked() else T.c("dim"))
        p.drawText(QRect(x + tw + 5, 0, 60, self.height()), VC, n)


class Seg(QWidget):
    """A tray with one choice out of a few."""
    picked = Signal(str)

    def __init__(self, options, current, parent=None):
        super().__init__(parent)
        self.buttons, x = {}, 4
        for key, label in options:
            b = Btn(label, self, "seg", 16)
            w = b.natural()
            b.setGeometry(x, 4, w, 28)
            b.setChecked(key == current)
            b.clicked.connect(lambda _=False, k=key: self.pick(k))
            self.buttons[key] = b
            x += w
        self.setFixedSize(x + 4, 36)

    def pick(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        self.picked.emit(key)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(THEME.shade(.28))
        p.setPen(QPen(THEME.c("tint", .1), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 11, 11)


class Switch(QAbstractButton):
    def __init__(self, on, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(on)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedSize(56, 30)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        p.setBrush(THEME.c("good") if on else THEME.shade(.35))
        p.setPen(QPen(THEME.c("info"), 2) if self.hasFocus() else QPen(THEME.c("tint", .2), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(THEME.light(1) if on else THEME.c("dim"))
        p.drawEllipse(QRectF(30 if on else 4, 4, 22, 22))


class Check(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.resize(22, 22)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(.3)
        on = self.isChecked()
        p.setBrush(THEME.c("good") if on else THEME.shade(.3))
        p.setPen(QPen(THEME.c("info"), 2) if self.hasFocus() else QPen(THEME.c("good") if on else THEME.c("tint", .38), 1.5))
        p.drawRoundedRect(QRectF(1, 1, 20, 20), 6, 6)
        if on:
            p.setPen(QPen(QColor("#04201a"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(6.5, 11.5), QPointF(9.8, 14.8), QPointF(15.5, 7.5)])


class Bubble(QLabel):
    """Info bubble: appears after about one second of hovering, hides on leave or click."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.fillPath(rounded(r, 10), THEME.c("solid", .96))
        glass(p, r, 10, .06, .02, .3, .2)
        p.end()
        super().paintEvent(e)


class BubbleManager(QObject):
    def __init__(self, root, enabled=lambda: True, delay=1000):
        super().__init__(root)
        self.root, self.enabled = root, enabled
        self.bubble = Bubble(root)
        self.timer = QTimer(root)
        self.timer.setSingleShot(True)
        self.timer.setInterval(delay)
        self.timer.timeout.connect(self._show)
        self.target = None

    def attach(self, widget, text):
        """text: the bubble, or a function that returns it."""
        widget.setProperty("tip", text)
        widget.installEventFilter(self)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Type.Enter:
            self.target = obj
            self.timer.start()
        elif t in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Hide):
            self.hide()
        return False

    def hide(self):
        self.timer.stop()
        self.bubble.hide()
        self.target = None

    def _show(self):
        w = self.target
        text = w.property("tip") if w is not None and self.enabled() else ""
        text = text() if callable(text) else text
        if not text:
            return
        b, f = self.bubble, font(15 + THEME.up)
        b.setFont(f)
        b.setStyleSheet("color:%s; padding:8px 12px;" % THEME.css("text"))
        b.setText(text)
        b.setFixedWidth(min(320, text_w(text, f) + 28))
        b.setFixedHeight(b.heightForWidth(b.width()))
        pos = w.mapTo(self.root, QPoint(0, w.height() + 6))
        y = pos.y()
        if y + b.height() > self.root.height() - 8:
            y = w.mapTo(self.root, QPoint(0, 0)).y() - b.height() - 6
        b.move(max(42, min(pos.x(), self.root.width() - 42 - b.width())), y)
        b.raise_()
        b.show()
