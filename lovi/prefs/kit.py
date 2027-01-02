"""Кирпичики настроек: значки, строки с тонкой чертой, тумблер и плитки темы."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QBoxLayout, QAbstractButton, QFrame, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import clip, voiceparts
from ..parts import font
from ..showcase import glass_lens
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


def _again():
    """Стрелка по кругу: настоящая дуга, а не ломаная."""
    path, box = QPainterPath(), QRectF(4, 4, 16, 16)
    path.arcMoveTo(box, 0)
    path.arcTo(box, 0, -315)
    path.lineTo(20, 9)
    path.moveTo(20, 4)
    path.lineTo(20, 9)
    path.lineTo(15, 9)
    return path


def _drop():
    path = QPainterPath(QPointF(12, 3))
    path.cubicTo(12, 3, 18.5, 10, 18.5, 14.3)
    path.cubicTo(18.5, 18, 15.6, 20.5, 12, 20.5)
    path.cubicTo(8.4, 20.5, 5.5, 18, 5.5, 14.3)
    path.cubicTo(5.5, 10, 12, 3, 12, 3)
    return path


def _user():
    """Голова и плечи плавной дугой, без изломов."""
    path = QPainterPath(QPointF(5, 20.5))
    path.cubicTo(5.8, 17, 8.6, 15.2, 12, 15.2)
    path.cubicTo(15.4, 15.2, 18.2, 17, 19, 20.5)
    path.addEllipse(QPointF(12, 8.4), 3.9, 3.9)
    return path


def _lock_face():
    """Замок с лицом: раздел «Блокировка», где и PIN, и Face ID."""
    p = QPainterPath()
    p.addRoundedRect(QRectF(4, 10, 16, 11.5), 4, 4)
    p.moveTo(7.8, 10)
    p.lineTo(7.8, 7)
    p.arcTo(QRectF(7.8, 2.8, 8.4, 8.4), 180, -180)
    p.lineTo(16.2, 10)
    for x in (9.2, 14.8):
        p.moveTo(x, 13.6)
        p.lineTo(x, 14.4)
    p.moveTo(9.4, 17.4)
    p.cubicTo(10.8, 18.9, 13.2, 18.9, 14.6, 17.4)
    return p


def _face():
    """Лицо: круг, глаза-чёрточки и улыбка одной плавной дугой."""
    path = QPainterPath(QPointF(8.2, 14.2))
    path.cubicTo(9.1, 15.7, 10.4, 16.4, 12, 16.4)
    path.cubicTo(13.6, 16.4, 14.9, 15.7, 15.8, 14.2)
    for x in (9, 15):
        path.moveTo(x, 9.2)
        path.lineTo(x, 10.4)
    path.addEllipse(QPointF(12, 12), 9, 9)
    return path


def _power():
    path, box = QPainterPath(QPointF(12, 3)), QRectF(4, 4.5, 16, 16)
    path.lineTo(12, 11)
    path.arcMoveTo(box, 130)
    path.arcTo(box, 130, 280)
    return path


# значки 24×24, только линии
ICONS = {
    "sun": _path((((12, 2.5), (12, 5)), ((12, 19), (12, 21.5)), ((2.5, 12), (5, 12)), ((19, 12), (21.5, 12)), ((5.3, 5.3), (7, 7)),
                  ((17, 17), (18.7, 18.7)), ((5.3, 18.7), (7, 17)), ((17, 7), (18.7, 5.3))), ((12, 12, 4),)),
    "theme": _path((), ((12, 12, 8),)),
    "folder": _path((((3, 7), (9, 7), (11, 9), (21, 9), (21, 19), (3, 19), (3, 7)),)),
    "user": _user(),
    "tray": _path((((13, 15), (17, 15)),), (), ((3, 5, 18, 14, 3),)),
    "box": _path((((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), (12, 3)),
                  ((4, 7.5), (12, 12), (20, 7.5)), ((12, 12), (12, 21)))),
    "system": _again(),
    "drop": _drop(),
    "file": _path((((7, 3), (14, 3), (19, 8), (19, 21), (7, 21), (7, 3)),
                   ((14, 3), (14, 8), (19, 8)))),
    "tool": _path((((14, 6), (11, 7), (10, 11), (4, 17), (7, 20), (13, 14), (17, 13), (20, 9),
                    (17, 12), (14, 9), (17, 6), (14, 6)),)),
    "disk": _path((((7, 14), (7.1, 14)), ((11, 14), (14, 14))), (), ((3, 6, 18, 12, 3),)),
    "link": _path((((10, 14), (13, 15.5), (16, 14.5), (19, 11.5), (19, 7), (15, 5), (11.5, 8.5)),
                   ((14, 10), (11, 8.5), (8, 9.5), (5, 12.5), (5, 17), (9, 19), (12.5, 15.5)))),
    "shot": _path((((4, 8), (4, 4), (8, 4)), ((16, 4), (20, 4), (20, 8)),
                   ((20, 16), (20, 20), (16, 20)), ((8, 20), (4, 20), (4, 16))), ((12, 12, 3),)),
    "power": _power(),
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
    "zoom": _path((((10, 4), (4, 4), (4, 10)), ((14, 20), (20, 20), (20, 14)), ((4, 4), (10, 10)), ((20, 20), (14, 14)))),
    "moon": _path((((19, 14.5), (16, 15.6), (12.5, 15), (9.6, 12.8), (8.4, 9.4), (8.9, 6.2),
                    (9.5, 5), (6.5, 6.6), (4.6, 9.6), (4.5, 13.4), (6.2, 16.8), (9.4, 19),
                    (13.2, 19.4), (16.6, 17.8), (19, 14.5)),)),
    "clock": _path((((12, 8), (12, 12), (15, 14)),), ((12, 12, 8),)),
    "spark": _path((((12, 3), (13.8, 8.2), (19, 10), (13.8, 11.8), (12, 17), (10.2, 11.8), (5, 10),
                     (10.2, 8.2), (12, 3)),)),
    "mail": _path((((3.5, 7.5), (12, 13.5), (20.5, 7.5)),), (), ((3, 5, 18, 14, 3),)),
    "key": _path((((11.2, 12.8), (19.5, 4.5)), ((16, 8), (19, 11)), ((18.2, 5.8), (20.5, 8))), ((8, 16, 4.5),)),
    "exit": _path((((14, 4), (6.5, 4), (5, 5.5), (5, 18.5), (6.5, 20), (14, 20)), ((10, 12), (21, 12)),
                   ((17, 8), (21, 12), (17, 16)))),
    "bin": _path((((4, 7), (20, 7)), ((9, 7), (9, 4), (15, 4), (15, 7)), ((6, 7), (7, 20), (17, 20), (18, 7)),
                  ((10, 11), (10, 16)), ((14, 11), (14, 16)))),
    "shield": _path((((12, 3), (19.5, 6), (19.5, 11.5), (17.6, 16.4), (12, 21), (6.4, 16.4), (4.5, 11.5), (4.5, 6), (12, 3)),
                     ((8.8, 12), (11.2, 14.4), (15.4, 9.8)))),
    "pin": _path((((8, 12), (8.1, 12)), ((12, 12), (12.1, 12)), ((16, 12), (16.1, 12))), (), ((3, 7, 18, 10, 3.5),)),
    "pc": _path((((12, 16), (12, 20)), ((8.5, 20), (15.5, 20))), (), ((3, 4, 18, 12, 2.5),)),
    "even": _path((((5, 8), (5, 16)), ((9.7, 8), (9.7, 16)), ((14.3, 8), (14.3, 16)), ((19, 8), (19, 16)), ((3, 4), (21, 4)))),
    "leap": _path((((3, 16), (6, 16)), ((18, 16), (21, 16)), ((7, 12), (9, 8.5), (12, 7), (15, 8.5), (17, 12)), ((13.5, 11.5), (17, 12), (17.6, 8.4)))),
    "doc": _path((((10, 8), (14, 8)), ((10, 12), (14, 12)), ((10, 16), (12, 16))), (),
                 ((6.5, 3, 11, 18, 2.5),)),
    "lock": _path((((8, 11), (8, 8), (9.2, 5.6), (12, 4.6), (14.8, 5.6), (16, 8), (16, 11)),), (), ((5.5, 11, 13, 9, 2.5),)),
    "face": _face(),
    "lockface": _lock_face(),
    "eye": _path((((2.5, 12), (5.5, 8), (9, 6.2), (12, 5.8), (15, 6.2), (18.5, 8), (21.5, 12), (18.5, 16), (15, 17.8),
                   (12, 18.2), (9, 17.8), (5.5, 16), (2.5, 12)),), ((12, 12, 3),)),
    "pause": _path((((9.5, 8.5), (9.5, 15.5)), ((14.5, 8.5), (14.5, 15.5))), ((12, 12, 9),)),
    "nod": _path((((12, 4.5), (12, 19.5)), ((8, 8.5), (12, 4.5), (16, 8.5)), ((8, 15.5), (12, 19.5), (16, 15.5)))),
    "magnet": _path((((4.5, 4), (9, 4), (9, 12), (10, 14.5), (12, 15.3), (14, 14.5), (15, 12), (15, 4), (19.5, 4),
                      (19.5, 12), (18.2, 16.6), (15.4, 19.2), (12, 20), (8.6, 19.2), (5.8, 16.6), (4.5, 12), (4.5, 4)),
                     ((4.5, 8), (9, 8)), ((15, 8), (19.5, 8)))),
    "bell": _path((((6, 16), (6.6, 14.6), (7, 9.5), (8.6, 6.4), (12, 5), (15.4, 6.4), (17, 9.5), (17.4, 14.6), (18, 16), (6, 16)),
                   ((10.3, 19.2), (12, 20), (13.7, 19.2)), ((12, 3), (12, 5)))),
    "flake": _path((((12, 3), (12, 21)), ((4.2, 7.5), (19.8, 16.5)), ((19.8, 7.5), (4.2, 16.5)),
                    ((9.6, 4.4), (12, 6.6), (14.4, 4.4)), ((9.6, 19.6), (12, 17.4), (14.4, 19.6)))),
    "aim": _path((((12, 2.5), (12, 7)), ((12, 17), (12, 21.5)), ((2.5, 12), (7, 12)), ((17, 12), (21.5, 12)),
                  ((12, 12), (12.1, 12))), ((12, 12, 7),)),
    "halo": _path((((10, 10), (17.5, 12.8), (14.2, 14.2), (12.8, 17.5), (10, 10)),
                   ((19.4, 16.4), (20.6, 13), (20.2, 8.6), (17.4, 5.2), (13, 3.4), (8.6, 4), (5.2, 6.6),
                    (3.5, 11), (4, 15.4), (6.8, 18.8), (10.2, 20.4)))),
    "sound": _path((((4, 9.5), (7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (4, 14.5), (4, 9.5)),
                    ((15.5, 9.2), (16.8, 12), (15.5, 14.8)), ((18.2, 6.8), (20.4, 12), (18.2, 17.2)))),
    "mouse": _path((((12, 7), (12, 10.5)),), (), ((6.5, 3, 11, 18, 5.5),)),
    "cam": _path((((8.5, 20.5), (15.5, 20.5)), ((12, 17), (12, 20.5))), ((12, 10, 7), (12, 10, 2.6))),
    "unlock": _path((((8, 11), (8, 7), (9.2, 4.6), (12, 3.6), (14.8, 4.6), (16, 7)),), (), ((5.5, 11, 13, 9, 2.5),)),
    "gear": _path((((12, 3), (12, 5.6)), ((12, 18.4), (12, 21)), ((3, 12), (5.6, 12)), ((18.4, 12), (21, 12)),
                   ((5.6, 5.6), (7.5, 7.5)), ((16.5, 16.5), (18.4, 18.4)), ((18.4, 5.6), (16.5, 7.5)),
                   ((7.5, 16.5), (5.6, 18.4))), ((12, 12, 6.4), (12, 12, 2.4))),
    "search": _path((((15, 15), (20, 20)),), ((10.5, 10.5, 6),)),
    "apps": _path((), (), ((4, 4, 6.5, 6.5, 1.8), (13.5, 4, 6.5, 6.5, 1.8), (4, 13.5, 6.5, 6.5, 1.8),
                           (13.5, 13.5, 6.5, 6.5, 1.8))),
    "next": _path((((9.5, 6), (15.5, 12), (9.5, 18)),)),
    "hand": _path((((8, 13), (8, 5.6)), ((11.2, 11.5), (11.2, 4)), ((14.4, 12), (14.4, 5)), ((17.6, 13), (17.6, 7.5)),
                   ((17.6, 13), (17.6, 15.5), (15.5, 20), (11, 20.5), (8, 18.5), (4.5, 13), (6.4, 11.8), (8, 13.5)))),
    "cake": _path((((12, 3.5), (12, 7.5)), ((5, 20), (5, 12), (19, 12), (19, 20)), ((3.5, 20), (20.5, 20)),
                   ((5, 15.5), (8.5, 17), (12, 15.5), (15.5, 17), (19, 15.5)), ((8, 12), (8, 9.5), (16, 9.5), (16, 12)))),
    "alert": _path((((12, 4), (21, 19.5), (3, 19.5), (12, 4)), ((12, 10), (12, 14)), ((12, 16.8), (12, 16.9)))),
}


def draw_icon(p, key, x, y, side=18, colour="mu"):
    """colour — имя цвета темы или сам цвет."""
    ink_ = QColor(T[colour]) if colour in T else QColor(colour)
    p.save()
    p.translate(x, y)
    p.scale(side / 24, side / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ink_, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(ICONS[key])
    if key == "theme":
        half = QPainterPath()
        half.moveTo(12, 4)
        half.arcTo(QRectF(4, 4, 16, 16), 90, -180)
        p.fillPath(half, ink_)
    p.restore()


def _badge_sign(p, name, rect, colour):
    draw_icon(p, name.partition(":")[2], rect.x(), rect.y(), rect.width(), colour)


for _key in ICONS:
    voiceparts.EXTRA["pref:" + _key] = _badge_sign  # свои имена: значки инструментов не меняются

# тон шара у бейджа раздела; None — цвет программы
TONES = {"user": None, "lock": "#EF5F76", "lockface": "#EF5F76", "theme": "#B26CE5", "folder": "#F6AA28", "drop": "#20BFDF",
         "tray": "#5184EC", "box": "#7D67E9", "system": "#35B675"}


def badge(key, tone=None):
    """Иллюстрация 52×52 эталона: шар и матовое стекло с нашим значком."""
    return voiceparts.badge("pref:" + key, tone)


def tile(p, key, x, y, enabled=True):
    """Значок строки: светлая плашка 32×32 со значком внутри."""
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(voiceparts.fill())
    p.drawRoundedRect(QRectF(x, y, 32, 32), 10, 10)
    draw_icon(p, key, x + 7.5, y + 7.5, 17, "mu" if enabled else "line")
    p.restore()


def glass_switch(p, rect, t, enabled=True, focus=False):
    """Тумблер 48×28 эталона: подложка светлее плашки, ручка — матовая линза."""
    p.save()
    if not enabled:
        p.setOpacity(.42)
    p.setPen(QPen(QColor(T["fg"]), 1.5) if focus else Qt.NoPen)
    ground = clip.blend(voiceparts.fill().name(), T["fg"], .1 if QColor(T["bg"]).lightness() > 128 else .06)      # выключенный виден и вне карточки
    p.setBrush(clip.blend(ground, T["ac"], min(max(t, 0.0), 1.0)))
    p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
    size = rect.height() - 6        # ручка от высоты подложки: на низком тумблере она вылезала за край
    knob = QRectF(rect.x() + 3 + (rect.width() - size - 6) * t, rect.y() + 3, size, size)
    track = QPainterPath()
    track.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
    p.setClipPath(track, Qt.IntersectClip)      # тень ручки остаётся внутри тумблера
    glass_lens(p, knob, size / 2)
    if QColor(T["bg"]).lightness() < 128 and t > 0:     # на цвете тёмная линза мутная: включённая светлеет
        light = QLinearGradient(knob.topLeft(), knob.bottomLeft())
        light.setColorAt(0, QColor(255, 255, 255))
        light.setColorAt(1, QColor(236, 234, 240))
        p.setOpacity(p.opacity() * min(t, 1.0))
        p.setPen(Qt.NoPen)
        p.setBrush(light)
        p.drawEllipse(knob)
    p.restore()


class Hair(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(1)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), line())


class Icon(QWidget):
    """Значок строки на своей светлой плашке."""

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setFixedSize(32, 32)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        tile(p, self.key, 0, 0, self.isEnabled())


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
        self.setMinimumHeight(58)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 9, 0, 9)
        row.setSpacing(12)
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
        self.controls, self.side = controls, None
        if len(controls) < 2:
            for control in controls:
                row.addWidget(control, 0, Qt.AlignVCenter)
            return
        holder = QWidget()          # не влезают рядом — встают друг под другом, а не режутся краем
        self.side = QBoxLayout(QBoxLayout.LeftToRight, holder)
        self.side.setContentsMargins(0, 0, 0, 0)
        self.side.setSpacing(8)
        for control in controls:
            self.side.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)
        holder.setMinimumWidth(max(control.sizeHint().width() for control in controls))
        row.addWidget(holder, 0, Qt.AlignVCenter)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.side is None:
            return
        shown = [c.sizeHint().width() for c in self.controls if not c.isHidden()]
        tight = self.width() - (sum(shown) + 8 * max(len(shown) - 1, 0)) - 56 < 150      # словам меньше 150 точек
        want = QBoxLayout.TopToBottom if tight else QBoxLayout.LeftToRight
        if self.side.direction() != want:
            self.side.setDirection(want)

    def paintEvent(self, _):
        if self.top:
            QPainter(self).fillRect(0, 0, self.width(), 1, line())


def twins(*pairs):
    """Кнопки одного ряда: значок, слово, действие. Все одной высоты и ширины."""
    from ..account.parts import Soft
    made = [Soft(sign, text, slot) for sign, text, slot in pairs]
    wide = max(item.width() for item in made)
    for item in made:
        item.setFixedSize(wide, 36)
    return made


class PathRow(Row):
    """Строка с настоящим путём на диске."""

    def __init__(self, icon, name, path, under, *controls, top=True):
        self.path = Elided(path, "mpath")
        words = QWidget()
        box = QVBoxLayout(words)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(1)
        box.addWidget(self.path)
        box.addWidget(note(under))
        super().__init__(icon, name, words, *controls, top=top)


class SwitchRow(clip.Toggle):
    """Строка с тумблером: нажимается целиком, поведение то же, что у clip.Toggle."""

    def __init__(self, icon, name, under, on=False, top=True):
        super().__init__(name, under, on, width=100)
        self.icon_key, self.top = icon, top
        self.setMinimumSize(300, 60)
        self.setMaximumSize(16777215, 60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def slide(self, on):
        """Ручка-линза едет с лёгким перелётом, как во всех инструментах."""
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        self.anim = clip.animate(self, self.t, 1.0 if on else 0.0, 380, self.step,
                                 clip.QEasingCurve.OutBack)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.top:
            p.fillRect(0, 0, self.width(), 1, line())
        tile(p, self.icon_key, 0, 14, self.isEnabled())
        if not self.isEnabled():
            p.setOpacity(.42)
        room = self.width() - 44 - 64
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QPointF(44, 27 if self.note else 35),       # без подписи название по центру строки
                   QFontMetricsF(p.font()).elidedText(self.text(), Qt.ElideRight, room))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(44, 45),
                   QFontMetricsF(p.font()).elidedText(self.note, Qt.ElideRight, room))
        p.setOpacity(1)
        glass_switch(p, QRectF(self.width() - 50, 16, 48, 28), self.t, self.isEnabled(), self.hasFocus())


class _Tile(QAbstractButton):
    """Мини-окно темы: фон, колонка, строки и тумблер в цвете программы."""
    LOOK = {"light": ("#F5F1EA", "#ECE6DC"), "dark": ("#161412", "#2D2C2B")}

    def __init__(self, key, name):
        super().__init__()
        self.key = key
        self.setText(name)
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMinimumSize(124, 110)
        self.setMaximumHeight(110)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        lift = -2 if self.underMouse() else 0
        box = QRectF(6, 6 + lift, self.width() - 12, 80)
        side = min(46.0, box.width() * .24)          # колонка мини-окна растёт вместе с плиткой
        start, room = box.x() + side + 16, box.width() - side - 24
        if self.isChecked():   # тонкий контур вполсилы акента и мягкий ореол
            halo = QColor(T["ac"])
            halo.setAlphaF(.1)
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            p.drawRoundedRect(box.adjusted(-5, -5, 5, 5), 19, 19)
        shape = QPainterPath()
        shape.addRoundedRect(box, 14, 14)
        # без обрезки по контуру: она не сглаживается, и светлая половина торчала засечкой за рамку
        back, group = self.LOOK.get(self.key, self.LOOK["light"])
        p.fillPath(shape, QColor(back))
        if self.key not in self.LOOK:   # «Авто»: косой срез на тёмную половину
            night = QPainterPath()
            night.moveTo(box.left() + box.width() * .6, box.top())
            night.lineTo(box.right(), box.top())
            night.lineTo(box.right(), box.bottom())
            night.lineTo(box.left() + box.width() * .4, box.bottom())
            night.closeSubpath()
            p.fillPath(shape.intersected(night), QColor(self.LOOK["dark"][0]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(group))
        p.drawRoundedRect(QRectF(box.x() + 8, box.y() + 8, side, box.height() - 16), 7, 7)
        p.drawRoundedRect(QRectF(start, box.y() + 14, room * .66, 7), 3.5, 3.5)
        if self.key not in self.LOOK:
            p.setBrush(QColor(self.LOOK["dark"][1]))
        p.drawRoundedRect(QRectF(start, box.y() + 27, room * .44, 7), 3.5, 3.5)
        p.setBrush(QColor(T["ac"]))
        if self.key in self.LOOK:
            p.drawRoundedRect(QRectF(start, box.bottom() - 24, 28, 14), 7, 7)
        else:
            p.drawEllipse(QRectF(box.right() - 24, box.bottom() - 24, 14, 14))
        p.setBrush(Qt.NoBrush)
        if self.isChecked():
            p.setPen(voiceparts.pick())
        elif self.hasFocus():
            p.setPen(QPen(QColor(T["fg"]), 1.5))
        else:
            p.setPen(QPen(line(), 1))
        p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 13.5, 13.5)
        p.setPen(QColor(T["fg" if self.isChecked() else "mu"]))
        p.setFont(font(13, False))
        p.drawText(QRectF(0, 91, self.width(), 18), Qt.AlignCenter, self.text())


class ThemeTiles(QWidget):
    """Три плитки темы. pick_point — откуда падает «Капля» при смене темы."""
    changed = Signal(str)

    def __init__(self, current):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.tiles = {}
        for key, name in (("light", "Светлая"), ("dark", "Тёмная"), ("system", "Авто")):
            item = _Tile(key, name)
            item.setChecked(key == current)
            item.setToolTip("Как в системе" if key == "system" else "")
            item.clicked.connect(lambda _=False, k=key: self.pick(k))
            self.tiles[key] = item
            row.addWidget(item, 1)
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


class Card(QFrame):
    """Блок раздела по эталону: плашка с кромкой, бейдж, название и подпись, ниже содержимое."""

    def __init__(self, glyph, name, under="", tone=None, header=True):
        super().__init__()
        self.glyph, self.tone, self.header = glyph, tone, header
        self.setMaximumWidth(660)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 8)
        box.setSpacing(0)
        if header:
            top = QHBoxLayout()
            top.setContentsMargins(55, 0, 0, 4)   # место под бейдж 43×43
            words = QVBoxLayout()
            words.setSpacing(1)
            self.title = QLabel(name)
            self.title.setObjectName("cardTitle")
            self.note = note(under)
            words.addWidget(self.title)
            words.addWidget(self.note)
            if not under:                     # setVisible(True) до вставки в экран открыл бы подпись отдельным окном
                self.note.hide()
            top.addLayout(words, 1)
            top.setSizeConstraint(QHBoxLayout.SetMinimumSize)
            holder = QWidget()
            holder.setMinimumHeight(47)
            holder.setLayout(top)
            box.addWidget(holder)
        self.body = box

    def set_note(self, text):
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def add(self, widget, align=None):
        if align is None:
            self.body.addWidget(widget)
        else:
            self.body.addWidget(widget, 0, align)
        return widget

    def add_layout(self, layout):
        self.body.addLayout(layout)

    def gap(self, size):
        self.body.addSpacing(size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        voiceparts.flat(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22)
        if self.header:
            p.drawImage(QRectF(15, 12, 43, 43), badge(self.glyph, self.tone))


class Presets(QWidget):
    """Шесть готовых цветов под ползунком: кружки на светлой плашке."""
    HUES = (34, 95, 162, 210, 270, 320, 360)   # коралл … слива и «Монохром» последним

    def __init__(self, slider):
        super().__init__()
        self.slider = slider
        self.setMinimumSize(len(self.HUES) * 34, 32)
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("Коралл, янтарь, трава, бирюза, василёк, слива и монохром")
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.hover = -1
        slider.picked.connect(lambda _: self.update())

    def step(self):
        """Кружки стоят от края до края ползунка."""
        return (self.width() - 32) / (len(self.HUES) - 1)

    def at(self, x):
        index = int((x - 16) / self.step() + .5)
        near = abs(x - 16 - index * self.step()) <= 17
        return index if near and 0 <= index < len(self.HUES) else -1

    def mouseMoveEvent(self, event):
        index = self.at(event.position().x())
        if index != self.hover:
            self.hover = index
            self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def mousePressEvent(self, event):
        index = self.at(event.position().x())
        if index < 0:
            return
        hue = self.HUES[index]
        if hue == 360:
            self.slider.set_mono()
        elif hue == self.slider.value() and self.slider.mono:
            self.slider.colour()
        else:
            self.slider.setValue(hue)
        self.update()

    def paintEvent(self, _):
        from ..accent import palette
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        light = QColor(T["bg"]).lightness() > 127
        now = 360 if self.slider.mono else self.slider.value()
        for i, hue in enumerate(self.HUES):
            cell = QRectF(i * self.step() + 1, 1, 30, 30)
            if i == self.hover or hue == now:
                p.setPen(Qt.NoPen)
                p.setBrush(voiceparts.fill())
                p.drawRoundedRect(cell, 15, 15)
            centre = cell.center()
            if hue == 360:   # монохром: кружок наполовину графит, наполовину молочный
                p.setPen(QPen(line(), 1))
                p.setBrush(QColor("#ECE8E1"))
                p.drawEllipse(centre, 8, 8)
                half = QPainterPath()
                half.moveTo(centre)
                half.arcTo(QRectF(centre.x() - 8, centre.y() - 8, 16, 16), 90, 180)
                half.closeSubpath()
                p.fillPath(half, QColor("#2B2926"))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(palette(hue, light)["ac"]))
                p.drawEllipse(centre, 8, 8)
            if hue == now:
                p.setPen(voiceparts.pick())
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(centre, 12, 12)
