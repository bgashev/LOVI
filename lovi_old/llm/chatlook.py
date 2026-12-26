"""Вид переписки: масштаб реплик. Шрифт один — «Круглый». Кнопка «Аа» в шапке открывает плашку масштаба."""
import math
import re
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from .. import typeface
from ..widgets import T, reduced_motion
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
    """Прозрачный слой во всю страницу; под кнопкой «Tt» — узкая капсула: мелкая «А», деления, крупная «А».
    Цифры нет, пока её не ждут: процент всплывает у бегунка, когда масштаб меняют."""
    WIDE, HIGH, EDGE = 176, 38, 38

    def __init__(self, page, choose):
        """choose(масштаб, шрифт) — применить и запомнить."""
        super().__init__(page)
        self.page, self.choose = page, choose
        self.body = QWidget(self)
        self.body.setFixedSize(self.WIDE, self.HIGH)
        self.body.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.at = float(STEPS.index(zoom))        # где бегунок на экране; едет к нужному делению
        self.come, self.tip, self.held, self.closing = 0.0, 0.0, False, False
        self.stamp = 0.0
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.tick)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Масштаб чата")
        self.hide()

    # --- выбор ---
    def pick(self, **what):
        value = what.get("zoom", zoom)
        if value != zoom:
            self.choose(value, face)
        self.tip = 1.6
        self.sync()

    def sync(self):
        self.setAccessibleDescription(f"{zoom}%")
        self.wake()

    def track(self):
        box = QRectF(self.body.geometry())
        return box.left() + self.EDGE, box.right() - self.EDGE, box.center().y()

    def take(self, x):
        left, right, _ = self.track()
        share = max(0.0, min(1.0, (x - left) / (right - left)))
        self.pick(zoom=STEPS[round(share * (len(STEPS) - 1))])

    # --- показать и убрать ---
    def open_at(self, point):
        self.setGeometry(self.page.rect())
        x = max(8, min(point.x(), self.width() - self.WIDE - 8))
        self.body.move(x, point.y())
        self.at, self.tip, self.closing, self.held = float(STEPS.index(zoom)), 0.0, False, False
        self.come = 1.0 if reduced_motion() else 0.0
        self.show()
        self.raise_()
        self.setFocus()
        self.sync()

    def leave(self):
        """Уходит тем же путём, каким пришла."""
        if reduced_motion():
            return self.hide()
        self.closing = True
        self.wake()

    def wake(self):
        if not self.clock.isActive():
            self.stamp = time.monotonic()
            self.clock.start()
        self.update()

    def tick(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        goal = 0.0 if self.closing else 1.0
        self.come += (goal - self.come) * (1 - math.exp(-passed * 17))
        spot = STEPS.index(zoom)
        self.at += (spot - self.at) * (1 - math.exp(-passed * 20))
        if not self.held:
            self.tip = max(0.0, self.tip - passed)
        self.update()
        if self.closing and self.come < .02:
            self.clock.stop()
            self.closing = False
            return self.hide()
        if abs(goal - self.come) < .003 and abs(spot - self.at) < .003 and (self.held or not self.tip):
            self.come, self.at = goal, float(spot)
            self.clock.stop()

    # --- мышь и клавиши ---
    def mousePressEvent(self, event):
        spot = event.position()
        box = QRectF(self.body.geometry())
        if not box.contains(spot):
            return self.leave()
        if spot.x() < box.left() + self.EDGE - 8:
            return self.pick(zoom=step(-1))
        if spot.x() > box.right() - self.EDGE + 8:
            return self.pick(zoom=step(1))
        self.held = True
        self.take(spot.x())

    def mouseMoveEvent(self, event):
        inside = QRectF(self.body.geometry()).contains(event.position())
        self.setCursor(Qt.PointingHandCursor if inside or self.held else Qt.ArrowCursor)
        if self.held:
            self.take(event.position().x())

    def mouseReleaseEvent(self, _):
        self.held = False
        self.wake()

    def mouseDoubleClickEvent(self, event):
        if QRectF(self.body.geometry()).contains(event.position()):
            self.pick(zoom=100)

    def wheelEvent(self, event):
        self.pick(zoom=step(1 if event.angleDelta().y() > 0 else -1))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Down, Qt.Key_Minus):
            self.pick(zoom=step(-1))
        elif event.key() in (Qt.Key_Right, Qt.Key_Up, Qt.Key_Plus, Qt.Key_Equal):
            self.pick(zoom=step(1))
        elif event.key() == Qt.Key_Escape:
            self.leave()
        else:
            super().keyPressEvent(event)

    # --- вид ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.body.geometry()).adjusted(.5, .5, -.5, -.5)
        k = max(0.0, min(1.0, self.come))
        p.setOpacity(k)
        p.translate(box.left() + 60, box.top())      # вырастает из кнопки над собой
        p.scale(.94 + .06 * k, .94 + .06 * k)
        p.translate(-box.left() - 60, -box.top() - 8 * (1 - k))
        half = box.height() / 2
        for grow, alpha in ((10, 6), (6, 9), (3, 12)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 5, grow, grow + 5), half + grow, half + grow)
        p.setPen(QPen(lens.tint("fg", .10), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, half, half)
        for x, size, on in ((box.left() + 19, 11, zoom > STEPS[0]), (box.right() - 19, 17, zoom < STEPS[-1])):
            letter = font(size)
            letter.setWeight(QFont.DemiBold)
            p.setFont(letter)
            p.setPen(lens.tint("fg", .85 if on else .28))
            p.drawText(QRectF(x - 14, box.top(), 28, box.height()), Qt.AlignCenter, "А")
        left, right, y = self.track()
        gap = (right - left) / (len(STEPS) - 1)
        knob = left + self.at * gap
        p.setPen(QPen(lens.tint("fg", .16), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(left, y), QPointF(right, y))
        p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(left, y), QPointF(knob, y))
        p.setPen(Qt.NoPen)
        p.setBrush(lens.tint("fg", .45))              # обычный размер: одна метка на дорожке
        p.drawEllipse(QPointF(left + STEPS.index(100) * gap, y), 2.4, 2.4)
        size = 6.5 + (1.2 if self.held else 0)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(QPointF(knob, y), size, size)
        told = min(1.0, self.tip * 3)
        if told > 0:                                  # процент под бегунком, пока меняют
            p.setOpacity(k * told)
            tag = QRectF(knob - 23, box.bottom() + 7, 46, 22)
            p.setBrush(QColor(T["card"]))
            p.setPen(QPen(lens.tint("fg", .10), 1))
            p.drawRoundedRect(tag, 11, 11)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(11))
            p.drawText(tag, Qt.AlignCenter, f"{zoom}%")
        p.end()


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
