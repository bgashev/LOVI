"""Вид переписки: масштаб реплик. Шрифт один — «Круглый». Кнопка «Аа» в шапке открывает плашку масштаба."""
import re

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import typeface
from ..widgets import T
from . import lens

# Выбор шрифтов убран по просьбе: остаётся только «Круглый»
FACES = (("round", "Круглый", "LOVI Round"),)
STEPS = (85, 100, 115, 130, 150, 175)
BASE = 14

zoom, face = 100, "round"


def load(settings):
    global zoom, face
    try:
        zoom = min(STEPS, key=lambda step: abs(step - int(settings.get("llm_zoom", 100))))
    except (TypeError, ValueError):
        zoom = 100
    face = "round"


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
        self.hide()

    def pick(self, **what):
        self.choose(what.get("zoom", zoom), face)
        self.sync()

    def sync(self):
        self.value.setText(f"{zoom}%")
        self.less.setEnabled(zoom > STEPS[0])
        self.more.setEnabled(zoom < STEPS[-1])
        self.caption.setStyleSheet(f"color:{T['fg']}; font-size:13px; font-weight:800;")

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


def short_dashes(text):
    """Длинное и среднее тире в ответах — короткой чёрточкой: людей раздражает «ИИ-тире»."""
    return text.replace("\u2014", "-").replace("\u2013", "-")


_MARK = ("#", ">", "|", "```", "~~~", "---", "***")


def _plain(line):
    bare = line.lstrip()
    if bare != line:   # отступ: продолжение пункта списка или код, не трогаем
        return False
    return bool(bare) and not bare.startswith(_MARK) and not _item(bare)


def _item(line):
    bare = line.lstrip()
    return bare.startswith(("- ", "* ", "+ ")) or (bare[:1].isdigit() and ". " in bare[:5])


# Недописанная строка из одних знаков разметки: «-», «---», «* **», «|--», «1.», «#»…
_LOOSE = re.compile(r"[ \t]*(?:\d{1,9}[.)]?)?[ \t\-*_=#>|:`~+]*")


def steady(text):
    """Ответ ещё печатается: последнюю строку, пока в ней одни знаки разметки, не показываем.
    Иначе на кадр мелькает чужое: «* **» (начало пункта «* **Жирное**») Qt рисует как черту
    поперёк ответа, «---» и «- » под строкой делают из неё заголовок, «#» — пустой заголовок."""
    head, cut, tail = text.rpartition("\n")
    if tail and _LOOSE.fullmatch(tail):
        return head + cut
    return text


def airy(text):
    """Две строки простого текста подряд — это два абзаца, а не один слипшийся: модели
    ставят один перенос там, где имели в виду новый абзац."""
    lines, out, fence = text.split("\n"), [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        out.append(line)
        if not fence and i + 1 < len(lines) and _plain(lines[i + 1]) and not line.endswith("  ") \
                and (_plain(line) or _item(line)):
            out.append("")   # после пункта списка простая строка — уже не продолжение пункта
    return "\n".join(out)
