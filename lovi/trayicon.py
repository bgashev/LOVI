"""Значки для трея на выбор и зелёный кружок «есть обновление»."""
import re

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from .widgets import T, label

ORANGE, PAPER, INK, GREEN = "#FF5C39", "#FFF8F2", "#1D1B18", "#2FC57E"
NAMES = {"0": "Классика", "0t": "Тёмный", "1": "Капля", "2": "Всплеск", "3": "Плитка",
         "4": "Прицел", "6": "Улов"}
DEFAULT = "2"
DROP = "M128 14C166 70 216 112 216 158C216 207 177 242 128 242S40 207 40 158C40 112 90 70 128 14Z"


def clean(key) -> str:
    return key if isinstance(key, str) and key in NAMES else DEFAULT


def svg_path(data) -> QPainterPath:
    """Команды SVG M, L, H, V, C, S, Z с абсолютными координатами."""
    path, last = QPainterPath(), None
    for command, tail in re.findall(r"([MLHVCSZ])([^MLHVCSZ]*)", data):
        n = [float(v) for v in tail.split()]
        here = path.currentPosition()
        if command == "M":
            path.moveTo(n[0], n[1])
        elif command == "L":
            path.lineTo(n[0], n[1])
        elif command == "H":
            path.lineTo(n[0], here.y())
        elif command == "V":
            path.lineTo(here.x(), n[0])
        elif command == "Z":
            path.closeSubpath()
        else:
            for i in range(0, len(n), 6 if command == "C" else 4):
                here = path.currentPosition()
                if command == "C":
                    a, b, c = (QPointF(*n[i + j:i + j + 2]) for j in (0, 2, 4))
                else:  # первая ручка зеркалит предыдущую
                    a = here * 2 - last if last is not None else here
                    b, c = (QPointF(*n[i + j:i + j + 2]) for j in (0, 2))
                path.cubicTo(a, b, c)
                last = b
        if command not in "CS":
            last = None
    return path


def _fill(p, data, color):
    p.fillPath(svg_path(data), QColor(color))


def _stroke(p, shape, color, width):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if isinstance(shape, str):
        p.drawPath(svg_path(shape))
    else:
        p.drawEllipse(QPointF(128, 128), shape, shape)


def _dot(p, x, y, radius, color):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x, y), radius, radius)


def _tile(p, color, inset=0, radius=64):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(inset, inset, 256 - 2 * inset, 256 - 2 * inset), radius, radius)


def draw(p, key):
    """Значок в квадрате 256×256."""
    key = clean(key)
    if key in ("0", "0t"):
        dark = key == "0t"
        _tile(p, INK if dark else "#F5F1EA")
        if dark:  # кайма, чтобы плитка не растворялась в тёмной панели
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#5A534B"), 8))
            p.drawRoundedRect(QRectF(4, 4, 248, 248), 60, 60)
        _stroke(p, 76, ORANGE, 18)
        _dot(p, 128, 128, 28, ORANGE)
        _dot(p, 188, 68, 24, "#F5F1EA" if dark else INK)
    elif key == "1":
        _fill(p, DROP, ORANGE)
        _stroke(p, "M128 104V188M92 156L128 192L164 156", PAPER, 24)
    elif key == "2":
        _fill(p, "M128 10C152 48 184 74 184 108C184 140 159 162 128 162S72 140 72 108"
                 "C72 74 104 48 128 10Z", ORANGE)
        _stroke(p, "M24 178C30 214 74 238 128 238S226 214 232 178", ORANGE, 28)
    elif key == "3":
        _tile(p, ORANGE, 8, 68)
        _fill(p, "M128 38C155 78 190 108 190 148C190 183 162 210 128 210S66 183 66 148"
                 "C66 108 101 78 128 38Z", PAPER)
        _dot(p, 128, 154, 24, ORANGE)
    elif key == "4":
        _stroke(p, 108, ORANGE, 28)
        _fill(p, "M128 58C148 88 176 112 176 142C176 170 155 190 128 190S80 170 80 142"
                 "C80 112 108 88 128 58Z", ORANGE)
    else:
        _stroke(p, "M128 24V146M76 100L128 152L180 100", ORANGE, 34)
        _stroke(p, "M30 164C30 212 66 232 128 232S226 212 226 164", ORANGE, 34)


def pixmap(key, side, update=False) -> QPixmap:
    pix = QPixmap(side, side)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(side / 256, side / 256)
    draw(p, key)
    if update:  # прозрачный зазор отделяет кружок от значка
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        _dot(p, 208, 48, 60, INK)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        _dot(p, 208, 48, 45, GREEN)
    p.end()
    return pix


def make(key, update=False) -> QIcon:
    icon = QIcon()
    for side in (16, 20, 24, 32, 40, 48, 64, 128, 256):  # свой рисунок под масштаб экрана
        icon.addPixmap(pixmap(key, side, update))
    return icon


class _Choice(QAbstractButton):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setFixedSize(50, 50)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(NAMES[key])
        self.setAccessibleName(NAMES[key])
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        ring = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        active = self.isChecked() or self.hasFocus()
        p.setPen(QPen(QColor(T["ac" if self.isChecked() else "fg"]), 2) if active else Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if self.underMouse() else Qt.NoBrush)
        p.drawRoundedRect(ring, 16, 16)
        side = 34 if self.underMouse() else 30
        ratio = self.devicePixelRatioF()
        spot = QRectF((50 - side) / 2, (50 - side) / 2, side, side)
        pix = pixmap(self.key, round(side * ratio))
        p.drawPixmap(spot, pix, QRectF(pix.rect()))


class Picker(QWidget):
    """Карточка в разделе «Трей»: ряд значков на выбор."""

    picked = Signal(str)

    def __init__(self, current, compact=False):
        """compact — только ряд значков, без своей карточки и заголовка."""
        super().__init__()
        self.compact = compact
        self.setFixedWidth(50 * len(NAMES) if compact else 430)
        box = QVBoxLayout(self)
        box.setContentsMargins(*((0, 0, 0, 0) if compact else (18, 14, 18, 12)))
        box.setSpacing(8)
        if not compact:
            box.addWidget(label("Значок в трее", "head"))
        line = QHBoxLayout()
        line.setSpacing(0)
        box.addLayout(line)
        self.buttons = {}
        for key in NAMES:
            item = _Choice(key)
            item.setChecked(key == clean(current))
            item.clicked.connect(lambda _=False, k=key: self.picked.emit(k))
            self.buttons[key] = item
            line.addWidget(item)

    def paintEvent(self, _):
        if self.compact:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
