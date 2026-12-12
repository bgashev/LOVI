"""Вид переписки: масштаб и шрифт реплик. Кнопка «Аа» в шапке открывает плашку выбора."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import typeface, voiceparts
from ..widgets import T
from . import lens

FACES = (("onest", "Онест", "LOVI Text"), ("golos", "Голос", "LOVI Golos"),
         ("round", "Круглый", "LOVI Round"), ("book", "Книжный", "LOVI Book"))
STEPS = (85, 100, 115, 130, 150, 175)
BASE = 14

zoom, face = 100, "onest"


def load(settings):
    global zoom, face
    try:
        zoom = min(STEPS, key=lambda step: abs(step - int(settings.get("llm_zoom", 100))))
    except (TypeError, ValueError):
        zoom = 100
    face = settings.get("llm_font", "onest")
    face = face if face in [key for key, _, _ in FACES] else "onest"


def family(key=None):
    typeface.load()
    return next(name for k, _, name in FACES if k == (key or face))


def px():
    return round(BASE * zoom / 100)


def scaled(value):
    return round(value * zoom / 100)


def style():
    """Кусок стиля для текста реплик."""
    return f"font-family: '{family()}'; font-size: {px()}px;"


def font(size=None, key=None):
    item = QFont(family(key))
    item.setPixelSize(size or px())
    return item


def step(direction):
    """Соседняя ступень масштаба."""
    at = STEPS.index(zoom) + direction
    return STEPS[max(0, min(len(STEPS) - 1, at))]


class Sample(QAbstractButton):
    """Плитка шрифта: крупное «Аа» и название этим же шрифтом."""

    def __init__(self, key, title, pick):
        super().__init__()
        self.key, self.title = key, title
        self.setFixedSize(108, 76)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"Шрифт {title}")
        self.clicked.connect(lambda _=False: pick(key))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(voiceparts.pick() if self.key == face else Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(box, 18, 18)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(28, self.key))
        p.drawText(QRectF(0, 8, self.width(), 40), Qt.AlignCenter, "Аа")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, self.key))
        p.drawText(QRectF(0, 48, self.width(), 20), Qt.AlignCenter, self.title)
        p.end()


class Panel(QWidget):
    """Прозрачный слой во всю страницу; плашка стоит под кнопкой «Аа»."""

    def __init__(self, page, choose):
        """choose(масштаб, шрифт) — применить и запомнить."""
        super().__init__(page)
        self.page, self.choose = page, choose
        self.body = QWidget(self)
        column = QVBoxLayout(self.body)
        column.setContentsMargins(14, 14, 14, 14)
        column.setSpacing(10)
        row = QHBoxLayout()
        self.caption = QLabel("Масштаб")
        self.less = lens.capsule("−", "go", lambda: self.pick(zoom=step(-1)))
        self.more = lens.capsule("+", "go", lambda: self.pick(zoom=step(1)))
        self.value = lens.capsule("100%", "", lambda: self.pick(zoom=100))
        self.value.setToolTip("Вернуть 100%")
        row.addWidget(self.caption)
        row.addStretch()
        for button in (self.less, self.value, self.more):
            row.addWidget(button)
        column.addLayout(row)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.samples = [Sample(key, title, lambda k: self.pick(face=k)) for key, title, _ in FACES]
        for number, sample in enumerate(self.samples):
            grid.addWidget(sample, number // 2, number % 2)
        column.addLayout(grid)
        self.hide()

    def pick(self, **what):
        self.choose(what.get("zoom", zoom), what.get("face", face))
        self.sync()

    def sync(self):
        self.value.setText(f"{zoom}%")
        self.less.setEnabled(zoom > STEPS[0])
        self.more.setEnabled(zoom < STEPS[-1])
        self.caption.setStyleSheet(f"color:{T['fg']}; font-size:13px; font-weight:800;")
        for sample in self.samples:
            sample.update()

    def open_at(self, point):
        self.setGeometry(self.page.rect())
        self.sync()
        self.body.adjustSize()
        x = max(8, min(point.x(), self.width() - self.body.width() - 8))
        self.body.move(x, point.y())
        self.show()
        self.raise_()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.body.geometry()).adjusted(.5, .5, -.5, -.5)
        for grow, alpha in ((14, 6), (9, 8), (5, 10)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 26 + grow, 26 + grow)
        p.setPen(QPen(lens.tint("fg", .12), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 26, 26)
        p.end()

    def mousePressEvent(self, event):
        if not self.body.geometry().contains(event.position().toPoint()):
            self.hide()
