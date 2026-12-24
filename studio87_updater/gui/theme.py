"""One token table for the three suite looks. No literal colour anywhere else in the GUI (the mockup uses the same names)."""
from PySide6.QtGui import QColor

# logo: the three colours inside the glass cat head (left ear, right ear, chin). The shape never changes.
LOOKS = {
    # Look A, Neon Navy
    "navy": dict(label="Neon Navy", bg0="#25256a", bg1="#0f0f2c", glow1="#ffa600", glow2="#6cc9f5", ga=.15, tint="#c4c8ff", solid="#24245a",
                 text="#f3f1ec", soft="#d8d8ee", dim="#aeadd2", title="#E1CBF4", accent="#FFA600", good="#02EBBA", info="#6CC9F5", bad="#FF6FA9",
                 display="#05060d", primary="#FFA600", primary2="#f08c00", primary_text="#1b1204",
                 logo=("#FFA600", "#6CC9F5", "#FF1383")),
    # Look B, Purple Soda Pop
    "soda": dict(label="Purple Soda Pop", bg0="#1f1a2c", bg1="#09090c", glow1="#a43dff", glow2="#ff1383", ga=.17, tint="#ece2ff", solid="#1d1a27",
                 text="#f4f5f7", soft="#d5d1e0", dim="#aca8bb", title="#E1CBF4", accent="#FFD100", good="#02EBBA", info="#CD92FE", bad="#FF6FA9",
                 display="#06080a", primary="#8f2bee", primary2="#7a18d8", primary_text="#ffffff",
                 logo=("#A43DFF", "#FF1383", "#6CC9F5")),
    # Look C, PurrOne
    "purr": dict(label="PurrOne", bg0="#20232b", bg1="#0e0f13", glow1="#02ebba", glow2="#6cc9f5", ga=.13, tint="#ffffff", solid="#22242b",
                 text="#ffffff", soft="#d3d5dc", dim="#a9acb8", title="#ffffff", accent="#FFD100", good="#02EBBA", info="#6CC9F5", bad="#FF5C9F",
                 display="#0a0b0e", primary="#02EBBA", primary2="#00cfa4", primary_text="#04201a",
                 logo=("#02EBBA", "#6CC9F5", "#A43DFF")),
}


class Theme:
    def __init__(self, name="purr"):
        self.up = 0                 # added to the size of reading text ("Large text" in Settings)
        self.set(name)

    def set(self, name):
        self.name = name if name in LOOKS else "purr"
        self.t = LOOKS[self.name]

    def c(self, key, alpha=1.0):
        col = QColor(self.t[key])
        col.setAlphaF(alpha)
        return col

    def css(self, key, alpha=1.0):
        c = self.c(key, alpha)
        return "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), c.alpha())

    @staticmethod
    def shade(alpha):
        return QColor(0, 0, 0, round(255 * alpha))

    @staticmethod
    def light(alpha):
        return QColor(255, 255, 255, round(255 * alpha))


THEME = Theme()
