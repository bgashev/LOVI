"""Цвет акцента: любой оттенок с ровной яркостью (OKLCH) и ползунок для него."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractSlider

from .widgets import T, THEMES

CORAL = 34  # родной цвет LOVI, берётся из темы без пересчёта
SNAP = 3
NAMES = ((12, "Малина"), (28, "Алый"), (45, "Коралл"), (70, "Апельсин"), (95, "Янтарь"),
         (115, "Лимон"), (135, "Лайм"), (162, "Трава"), (185, "Мята"), (210, "Бирюза"),
         (240, "Небо"), (270, "Василёк"), (295, "Ирис"), (320, "Слива"), (345, "Фуксия"),
         (360, "Малина"))


def clean(value) -> int:
    """Оттенок из настроек; всё непонятное считается кораллом."""
    return value % 360 if type(value) is int else CORAL


def name(hue) -> str:
    return next(title for edge, title in NAMES if hue < edge)


def _linear(light, chroma, hue):
    """OKLCH в линейный RGB; насыщенность убавляется, пока цвет не влезет в экран."""
    angle = math.radians(hue)
    while True:
        a, b = chroma * math.cos(angle), chroma * math.sin(angle)
        l = (light + .3963377774 * a + .2158037573 * b) ** 3
        m = (light - .1055613458 * a - .0638541728 * b) ** 3
        s = (light - .0894841775 * a - 1.291485548 * b) ** 3
        rgb = (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s,
               -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
               -.0041960863 * l - .7034186147 * m + 1.707614701 * s)
        if chroma <= 0 or all(-.001 <= v <= 1.001 for v in rgb):
            return [min(1.0, max(0.0, v)) for v in rgb]
        chroma -= .004


def _hex(rgb):
    return "#" + "".join(
        f"{round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)):02X}"
        for v in rgb)


def palette(hue, light) -> dict:
    """Цвета ac, ac2 и on для темы."""
    hue = clean(hue)
    if hue == CORAL:
        base = THEMES["light" if light else "dark"]
        return {key: base[key] for key in ("ac", "ac2", "on")}
    yellow = math.exp(-(((hue - 100) / 45) ** 2))  # жёлтому нужна яркость повыше
    level = (.63 + .04 * yellow) if light else (.71 + .13 * yellow)
    chroma = .21 if light else .19
    rgb = _linear(level, chroma, hue)
    shine = .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]
    white = light and 1.05 / (shine + .05) >= 2.7
    return {"ac": _hex(rgb), "ac2": _hex(_linear(level + .05, chroma, hue)),
            "on": "#FFFFFF" if white else _hex(_linear(.18, .03, hue))}


class HueSlider(QAbstractSlider):
    """Полоса всех оттенков с круглой ручкой. Двойной щелчок возвращает коралл."""
    KNOB = 34
    picked = Signal(int)

    def __init__(self, hue, width=336):
        super().__init__()
        self.setRange(0, 359)
        self.setSingleStep(5)
        self.setPageStep(30)
        self.setValue(clean(hue))
        self.setFixedSize(width, self.KNOB + 8)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Цвет акцента")
        self.setToolTip("Двойной щелчок вернёт коралл")
        self.keyed = False
        self.tones = {}
        self.valueChanged.connect(self._changed)

    def _changed(self, value):
        self.update()
        self.picked.emit(value)

    def _at(self, event):
        span = self.width() - self.KNOB - 8
        share = (event.position().x() - 4 - self.KNOB / 2) / span
        value = round(max(0.0, min(1.0, share)) * 359)
        self.setValue(CORAL if abs(value - CORAL) <= SNAP else value)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self._at(event)
            self.update()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._at(event)

    def mouseReleaseEvent(self, _):
        self.setSliderDown(False)
        self.update()

    def mouseDoubleClickEvent(self, _):
        self.setValue(CORAL)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        light = QColor(T["bg"]).lightness() > 127
        if light not in self.tones:
            self.tones[light] = [palette(min(359, i * 15), light)["ac"] for i in range(25)]
        bar = QRectF(4, 4, self.width() - 8, self.KNOB)
        half = self.KNOB / 2
        fill = QLinearGradient(bar.left() + half, 0, bar.right() - half, 0)
        for i, tone in enumerate(self.tones[light]):
            fill.setColorAt(i / 24, QColor(tone))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(bar, half, half)
        center = QPointF(bar.left() + half + (bar.width() - self.KNOB) * self.value() / 359,
                         bar.center().y())
        radius = half + (3 if self.isSliderDown() else 0)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawEllipse(center + QPointF(0, 2), radius + 1, radius + 1)
        p.setBrush(QColor(palette(self.value(), light)["ac"]))
        p.setPen(QPen(QColor("#FFFFFF"), 4))
        p.drawEllipse(center, radius - 2, radius - 2)
        if self.hasFocus() and self.keyed:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["fg"]), 1.5))
            p.drawEllipse(center, radius + 2.5, radius + 2.5)
