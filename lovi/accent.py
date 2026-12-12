"""Цвет акцента: любой оттенок с ровной яркостью (OKLCH) и ползунок для него."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractSlider, QSizePolicy

from .widgets import T, THEMES

CORAL = 34  # родной цвет LOVI, берётся из темы без пересчёта
MONO = 360  # «Монохром»: без цвета, графит на светлой теме и молочный на тёмной
SNAP = 3
MONO_TONES = {True: {"ac": "#2B2926", "ac2": "#4A4743", "on": "#FFFFFF"},
              False: {"ac": "#ECE8E1", "ac2": "#FFFFFF", "on": "#161412"}}
NAMES = ((12, "Малина"), (28, "Алый"), (45, "Коралл"), (70, "Апельсин"), (95, "Янтарь"),
         (115, "Лимон"), (135, "Лайм"), (162, "Трава"), (185, "Мята"), (210, "Бирюза"),
         (240, "Небо"), (270, "Василёк"), (295, "Ирис"), (320, "Слива"), (345, "Фуксия"),
         (360, "Малина"))


def clean(value) -> int:
    """Оттенок из настроек; всё непонятное считается кораллом."""
    if type(value) is not int:
        return CORAL
    return MONO if value == MONO else value % 360


def name(hue) -> str:
    if hue == MONO:
        return "Монохром"
    return next(title for edge, title in NAMES if hue % 360 < edge)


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
    if hue == MONO:
        return dict(MONO_TONES[bool(light)])
    if hue == CORAL:
        base = THEMES["light" if light else "dark"]
        return {key: base[key] for key in ("ac", "ac2", "on")}
    yellow = math.exp(-(((hue - 100) / 45) ** 2))  # жёлтому нужна яркость повыше
    level = (.63 + .04 * yellow) if light else (.71 + .13 * yellow)
    chroma = .21 if light else .19
    rgb = _linear(level, chroma, hue)
    shine = .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]
    dark = _linear(.18, .03, hue)
    deep = .2126 * dark[0] + .7152 * dark[1] + .0722 * dark[2]
    # текст на акценте: белый или тёмный — какой контрастнее (мелкие подписи вроде «Studio»)
    white = 1.05 / (shine + .05) >= (shine + .05) / (deep + .05)
    return {"ac": _hex(rgb), "ac2": _hex(_linear(level + .05, chroma, hue)),
            "on": "#FFFFFF" if white else _hex(dark)}


class HueSlider(QAbstractSlider):
    """Ползунок «Стекло» всех оттенков: тонкая радуга в капсуле и матовая линза.
    Двойной щелчок возвращает коралл; «Монохром» включается кружком под ползунком."""
    LENS, HIGH = 46, 34
    picked = Signal(int)

    def __init__(self, hue, width=336):
        super().__init__()
        hue = clean(hue)
        self.mono = hue == MONO
        self.setRange(0, 359)
        self.setSingleStep(5)
        self.setPageStep(30)
        self.setValue(CORAL if self.mono else hue)
        self.setMinimumWidth(min(width, 200))
        self.setFixedHeight(self.HIGH)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Цвет акцента")
        self.setToolTip("Двойной щелчок вернёт коралл")
        self.keyed = False
        self.tones = {}
        self.valueChanged.connect(self._changed)

    def set_mono(self):
        """Без цвета: ручка остаётся на месте, программа становится серо-белой."""
        self.mono = True
        self.update()
        self.picked.emit(MONO)

    def colour(self):
        self.mono = False
        self.update()
        self.picked.emit(self.value())

    def _changed(self, value):
        self.mono = False
        self.update()
        self.picked.emit(value)

    def _at(self, event):
        span = self.width() - self.LENS - 6
        share = (event.position().x() - 3 - self.LENS / 2) / span
        value = round(max(0.0, min(1.0, share)) * 359)
        value = CORAL if abs(value - CORAL) <= SNAP else value
        if value == self.value() and self.mono:   # щелчок по месту ручки тоже возвращает цвет
            self.colour()
        self.setValue(value)

    def keyPressEvent(self, event):
        if self.mono and event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End):
            self.colour()
        super().keyPressEvent(event)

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
        if self.value() == CORAL:
            self.colour()
        self.setValue(CORAL)

    def focusInEvent(self, event):
        self.keyed = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def paintEvent(self, _):
        from .showcase import glass_lens   # поздно: showcase сам тянет виджеты
        from .voiceparts import cool
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        light = QColor(T["bg"]).lightness() > 127
        if light not in self.tones:
            self.tones[light] = [palette(min(359, i * 15), light)["ac"] for i in range(25)]
        track = QRectF(self.rect())
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() and self.keyed else Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(track.adjusted(.5, .5, -.5, -.5), self.HIGH / 2, self.HIGH / 2)
        line = QRectF(17, self.HIGH / 2 - 2, self.width() - 34, 4)
        fill = QLinearGradient(line.left(), 0, line.right(), 0)
        for i, tone in enumerate(self.tones[light]):
            fill.setColorAt(i / 24, QColor(tone))
        p.setPen(Qt.NoPen)
        p.setOpacity(.35 if self.mono else 1.0)
        p.setBrush(fill)
        p.drawRoundedRect(line, 2, 2)
        p.setOpacity(1.0)
        x = 3 + (self.width() - self.LENS - 6) * self.value() / 359
        lens = QRectF(x, 3, self.LENS, self.HIGH - 6)
        if self.isSliderDown():
            lens.adjust(-2, -1, 2, 1)
        glass_lens(p, lens, lens.height() / 2)
        p.setPen(QPen(QColor(T["card"]), 2))
        p.setBrush(QColor(T["mu"] if self.mono else palette(self.value(), light)["ac"]))
        p.drawEllipse(lens.center(), 5, 5)


def shades():
    """(главный, светлый, густой) оттенки выбранного акцента — для рисунков и переливов.

    Родной коралл остаётся как нарисован; у «Монохрома» рисунок серый, чтобы не пропасть на тёмном."""
    ac = QColor(T["ac"])
    if ac.name() in ("#ff5c39", "#ff6b4a"):
        return "#ff5c39", "#ffb49c", "#8d2a52"
    if ac.hslSaturationF() < .15:
        return "#aaa39a", "#d9d3c9", "#6f6a63"

    def toward(other, share):
        other = QColor(other)
        return QColor(*(round(x + (y - x) * share) for x, y in
                        zip(ac.getRgb()[:3], other.getRgb()[:3]))).name()

    return ac.name(), toward("#ffffff", .5), toward("#1d1b18", .42)
