"""Кирпичики настроек: значки, строки с тонкой чертой, тумблер и плитки темы."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import clip
from ..parts import font
from ..widgets import T, Elided


def ink(name, alpha=1.0):
    colour = QColor(T[name])
    colour.setAlphaF(colour.alphaF() * alpha)
    return colour


def line():
    return ink("fg", .09)


def _path(strokes, circles=(), rects=()):
    path = QPainterPath()
    for points in strokes:
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
    for x, y, r in circles:
        path.addEllipse(QPointF(x, y), r, r)
    for x, y, w, h, r in rects:
        path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


# значки 24×24, только линии
ICONS = {
    "theme": _path((), ((12, 12, 8),)),
    "folder": _path((((3, 7), (9, 7), (11, 9), (21, 9), (21, 19), (3, 19), (3, 7)),)),
    "user": _path((((5, 21), (7, 17.5), (12, 16.5), (17, 17.5), (19, 21)),), ((12, 8, 4),)),
    "tray": _path((((13, 15), (17, 15)),), (), ((3, 5, 18, 14, 3),)),
    "box": _path((((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), (12, 3)),
                  ((4, 7.5), (12, 12), (20, 7.5)), ((12, 12), (12, 21)))),
    "system": _path((((19, 8), (16.5, 5), (12, 4), (7, 6), (4, 12), (6, 17), (12, 20), (17, 18),
                      (20, 14)), ((20, 3), (20, 9), (14, 9)))),
    "drop": _path((((12, 3), (7, 11), (6, 15), (8, 19), (12, 20), (16, 19), (18, 15), (17, 11),
                    (12, 3)),)),
    "file": _path((((7, 3), (14, 3), (19, 8), (19, 21), (7, 21), (7, 3)),
                   ((14, 3), (14, 8), (19, 8)))),
    "tool": _path((((14, 6), (11, 7), (10, 11), (4, 17), (7, 20), (13, 14), (17, 13), (20, 9),
                    (17, 12), (14, 9), (17, 6), (14, 6)),)),
    "disk": _path((((7, 14), (7.1, 14)), ((11, 14), (14, 14))), (), ((3, 6, 18, 12, 3),)),
    "link": _path((((10, 14), (13, 15.5), (16, 14.5), (19, 11.5), (19, 7), (15, 5), (11.5, 8.5)),
                   ((14, 10), (11, 8.5), (8, 9.5), (5, 12.5), (5, 17), (9, 19), (12.5, 15.5)))),
    "shot": _path((((4, 8), (4, 4), (8, 4)), ((16, 4), (20, 4), (20, 8)),
                   ((20, 16), (20, 20), (16, 20)), ((8, 20), (4, 20), (4, 16))), ((12, 12, 3),)),
    "power": _path((((12, 3), (12, 11)), ((7, 6), (4.5, 10), (4.5, 15), (8, 19.5), (12, 20.5),
                                          (16, 19.5), (19.5, 15), (19.5, 10), (17, 6)))),
    "dot": _path((), ((12, 12, 9), (12, 12, 3.5))),
    "load": _path((((12, 4), (12, 15)), ((7, 10), (12, 15), (17, 10)), ((5, 20), (19, 20)))),
    "heart": _path((((12, 20), (5, 13), (4, 8.5), (8, 5.5), (12, 8), (16, 5.5), (20, 8.5),
                     (19, 13), (12, 20)), ((8, 12), (10, 12), (11.5, 9.5), (13.5, 14.5), (15, 12),
                                           (16, 12)))),
    "chip": _path((((9, 2), (9, 6)), ((15, 2), (15, 6)), ((9, 18), (9, 22)), ((15, 18), (15, 22)),
                   ((2, 9), (6, 9)), ((2, 15), (6, 15)), ((18, 9), (22, 9)),
                   ((18, 15), (22, 15))), (), ((6, 6, 12, 12, 2),)),
    "memory": _path((((8, 9), (16, 9)), ((8, 13), (16, 13)), ((8, 17), (13, 17))), (), ((4, 4, 16, 16, 3),)),
    "brain": _path((((12, 3), (14, 10), (21, 12), (14, 14), (12, 21), (10, 14), (3, 12), (10, 10),
                     (12, 3)),)),
    "stats": _path((((5, 20), (5, 12)), ((12, 20), (12, 5)), ((19, 20), (19, 14)))),
}


def draw_icon(p, key, x, y, side=18, colour="mu"):
    p.save()
    p.translate(x, y)
    p.scale(side / 24, side / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(T[colour]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(ICONS[key])
    if key == "theme":
        half = QPainterPath()
        half.moveTo(12, 4)
        half.arcTo(QRectF(4, 4, 16, 16), 90, -180)
        p.fillPath(half, QColor(T[colour]))
    p.restore()


class Hair(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(1)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), line())


class Icon(QWidget):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setFixedSize(18, 18)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_icon(p, self.key, 0, 0)


def title(text):
    item = QLabel(text)
    item.setObjectName("rowTitle")
    return item


def note(text=""):
    item = QLabel(text)
    item.setObjectName("muted")
    item.setWordWrap(True)
    return item


class Row(QWidget):
    """Значок, название с подписью и то, чем управляют, справа. Сверху тонкая черта."""

    def __init__(self, icon, name, under=None, *controls, top=True):
        super().__init__()
        self.top = top
        self.setMinimumHeight(68)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 10, 0, 10)
        row.setSpacing(14)
        row.addWidget(Icon(icon), 0, Qt.AlignVCenter)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addStretch()
        words.addWidget(title(name))
        self.note = under if isinstance(under, QWidget) else None
        if isinstance(under, str) and under:
            self.note = note(under)
        if self.note:
            words.addWidget(self.note)
        words.addStretch()
        row.addLayout(words, 1)
        for control in controls:
            row.addWidget(control, 0, Qt.AlignVCenter)

    def paintEvent(self, _):
        if self.top:
            QPainter(self).fillRect(0, 0, self.width(), 1, line())


class PathRow(Row):
    """Строка с настоящим путём на диске."""

    def __init__(self, icon, name, path, under, *controls):
        self.path = Elided(path, "mpath")
        words = QWidget()
        box = QVBoxLayout(words)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(1)
        box.addWidget(self.path)
        box.addWidget(note(under))
        super().__init__(icon, name, words, *controls)


class SwitchRow(clip.Toggle):
    """Строка с тумблером: нажимается целиком, поведение то же, что у clip.Toggle."""

    def __init__(self, icon, name, under, on=False, top=True):
        super().__init__(name, under, on, width=100)
        self.icon_key, self.top = icon, top
        self.setMinimumSize(300, 68)
        self.setMaximumSize(16777215, 68)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.top:
            p.fillRect(0, 0, self.width(), 1, line())
        if not self.isEnabled():
            p.setOpacity(.4)
        draw_icon(p, self.icon_key, 0, 25)
        room = self.width() - 32 - 64
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QPointF(32, 31), self.text())
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(32, 50),
                   QFontMetricsF(p.font()).elidedText(self.note, Qt.ElideRight, room))
        track = QRectF(self.width() - 44, 21.5, 42, 25)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(clip.blend(T["soft"], T["ac"], self.t))
        p.drawRoundedRect(track, 12.5, 12.5)
        p.setPen(Qt.NoPen)
        wide = 19 + 7 * (1 - abs(2 * self.t - 1))  # в пути шарик вытянут
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(track.x() + 3 + (36 - wide) * self.t, track.y() + 3, wide, 19),
                          9.5, 9.5)


class _Tile(QAbstractButton):
    NAMES = {"light": ("#fffdf9", "#1d1b18"), "dark": ("#1b1816", "#f4f0e9")}

    def __init__(self, key, name):
        super().__init__()
        self.key = key
        self.setText(name)
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedHeight(112)
        self.setMinimumWidth(110)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(2, 2, self.width() - 4, 84)
        if self.key in self.NAMES:
            back, mark = self.NAMES[self.key]
            fill = QColor(back)
        else:
            fill = QLinearGradient(box.topLeft(), box.bottomRight())
            for at, colour in ((.499, "#fffdf9"), (.5, "#1b1816")):
                fill.setColorAt(at, QColor(colour))
            mark = "#8a837a"
        p.setPen(QPen(QColor(T["ac"]), 2) if self.isChecked() else
                 QPen(ink("fg", .3 if self.underMouse() or self.hasFocus() else .1), 1))
        p.setBrush(fill)
        p.drawRoundedRect(box, 14, 14)
        p.setPen(Qt.NoPen)
        shade = QColor(mark)
        shade.setAlphaF(.45)
        p.setBrush(shade)
        p.drawRoundedRect(QRectF(14, 15, box.width() * .38, 6), 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QRectF(box.right() - 29, box.bottom() - 29, 18, 18))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.drawText(QRectF(2, 94, self.width() - 4, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text())


class ThemeTiles(QWidget):
    """Три плитки темы. pick_point — откуда падает «Капля» при смене темы."""
    changed = Signal(str)

    def __init__(self, current):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.tiles = {}
        for key, name in (("light", "Светлая"), ("dark", "Тёмная"),
                          ("system", "Авто, как в системе")):
            tile = _Tile(key, name)
            tile.setChecked(key == current)
            tile.clicked.connect(lambda _=False, k=key: self.pick(k))
            self.tiles[key] = tile
            row.addWidget(tile, 1)
        self.current = current

    def select(self, key):
        self.current = key
        for name, tile in self.tiles.items():
            tile.setChecked(name == key)
            tile.update()

    def pick(self, key):
        same = key == self.current
        self.select(key)
        if not same:
            self.changed.emit(key)

    def pick_point(self):
        tile = self.tiles[self.current]
        return tile.mapTo(self, tile.rect().center())
