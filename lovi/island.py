"""«Остров»: переключатель разделов внизу главного экрана.

В покое это маленькая капсула с названием раздела. Под курсором она раскрывается,
а оранжевая точка вырастает в пилюлю выбранного пункта и перетекает между разделами.
«Инструменты» стоят за чертой, в пунктирном контуре: это не ещё один раздел про файлы.
Когда над окном держат файл, остров расходится на две цели: «Конвертировать» и «Сжать».

Движение считают пружины: прерванная анимация продолжается с той же скоростью.
Пункты и цели ловят курсор по конечным местам, а виджет меняет размер только дважды:
перед раскрытием и после того, как всё успокоилось."""
import math
import os
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .smart import halt
from .toolparts import draw_icon
from .widgets import T, animate

LOADER, CONVERTER, COMPRESSOR, TOOLS = range(4)
NAMES = ("Загрузчик", "Конвертер", "Компрессор", "Инструменты")
GLYPHS = ("down", "swap", "pack", "tools")
COUNT = len(NAMES)
PENCIL = COUNT  # кнопка «выбрать свои три» в конце капсулы
PEN = 36
APARTNESS = 15  # дополнительный просвет перед «Инструментами», посередине черта
DOTS = 14 + 5 * (COUNT - 1) + 4 * (COUNT - 1) + 5  # ширина точек в покое
# всё, что можно поставить на три первых места: ключ → короткая подпись
KEYS = ("loader", "convert", "compress")  # разделы по порядку их номеров
SHORT = {"loader": "Загрузчик", "convert": "Конвертер", "compress": "Компрессор",
         "cutout": "Фон", "photo": "Фото", "video": "Видео", "audio": "Звук", "voice": "Голос",
         "split": "Разделить", "join": "Склеить", "order": "Страницы", "qr": "QR-код", "editor": "Монтаж", "analysis": "Анализ", "metro": "Метроном", "tuner": "Тюнер", "notes": "Ноты", "dictate": "Диктовка",
         "upscale": "Увеличить", "vector": "Вектор", "record": "Запись", "llm": "AI", "touchpad": "TouchPad", "webcam": "Камера", "disk": "Память", "timer": "Таймер", "audiolab": "Студия",
         "screentext": "Текст", "viewphoto": "Смотреть", "viewplayer": "Плеер", "viewpdf": "PDF", "wordcraft": "Word", "gridcraft": "Grid", "viewcdr": "CDR",
         "viewarchive": "Архив", "viewtorrent": "Торрент"}
ZONES = ((CONVERTER, "Конвертировать"), (COMPRESSOR, "Сжать"))
REST, ZONE = (192, 44), (164, 52)
TALL, APART = 52, 88    # высота раскрытой капсулы и разлёт целей от середины
EDGE, GAP, ITEM = 5, 4, 42  # поле вокруг пунктов, просвет между ними и их высота
INTENT, LINGER, CHOSEN = 70, 340, 500  # мс: до раскрытия, до закрытия, после выбора
PAD, BOTTOM = 18, 18    # поле под тень и отступ от низа окна

# значки в клетке 24×24
LINES = {
    "pencil": [[(4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20)],  # остриё слева внизу
               [(13.5, 6.5), (17.5, 10.5)]],
    "check": [[(5, 13), (10, 18), (19, 7)]],
    "down": [[(12, 4), (12, 19)], [(6, 13), (12, 19), (18, 13)]],
    "swap": [[(4, 8), (19, 8), (15, 4)], [(20, 16), (5, 16), (9, 20)]],
    "pack": [[(4, 10), (10, 10), (10, 4)], [(20, 10), (14, 10), (14, 4)],
             [(4, 14), (10, 14), (10, 20)], [(20, 14), (14, 14), (14, 20)]],
    "tools": [[(4, 4), (10, 4), (10, 10), (4, 10), (4, 4)],
              [(14, 4), (20, 4), (20, 10), (14, 10), (14, 4)],
              [(4, 14), (10, 14), (10, 20), (4, 20), (4, 14)],
              [(17, 13.5), (17, 20.5)], [(13.5, 17), (20.5, 17)]],
}


def glyph(p, kind, center, size, color, weight=1.9, angle=0.0):
    p.save()
    p.translate(center)
    p.rotate(angle)
    p.scale(size / 24, size / 24)
    p.translate(-12, -12)
    p.setPen(QPen(color, weight, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    for line in LINES[kind]:
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(*point)
        p.drawPath(path)
    p.restore()


def mark(p, kind, center, size, color):
    """Значок пункта: раздела или закреплённого инструмента."""
    if kind in KEYS:
        kind = GLYPHS[KEYS.index(kind)]
    if kind in LINES:
        glyph(p, kind, center, size, color)
    else:
        draw_icon(p, kind, center, size, color, 1.05)


def faded(name, alpha):
    color = QColor(T[name])
    color.setAlphaF(min(max(alpha, 0.0), 1.0) * color.alphaF())
    return color


def mix(a, b, t):
    return a + (b - a) * t


def clamp(value):
    return min(max(value, 0.0), 1.0)


class Spring:
    def __init__(self, value=0.0, stiff=500.0, damp=45.0):
        self.x = self.to = float(value)
        self.v, self.stiff, self.damp = 0.0, stiff, damp

    def snap(self, value=None):
        self.to = self.to if value is None else float(value)
        self.x, self.v = self.to, 0.0

    @property
    def resting(self):
        return self.x == self.to and not self.v

    def step(self, passed):
        count = max(1, math.ceil(passed / .004))
        h = passed / count
        for _ in range(count):
            self.v += (self.stiff * (self.to - self.x) - self.damp * self.v) * h
            self.x += self.v * h
        if abs(self.to - self.x) < .002 and abs(self.v) < .03:
            self.snap()


class Island(QWidget):
    picked = Signal(int)
    edit = Signal()
    reordered = Signal(list)  # свои три перетащили: новый порядок
    drag = None  # место, которое сейчас тащат (только пока выбирают)
    editing = False
    waiting = -1  # место, куда ещё летит капля: пока пустое
    muted = False  # открыт большой инструмент: капсула не должна ему мешать

    retired = False  # капсула нужна только как мишень для брошенных файлов
    area = None

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Разделы LOVI")
        self.current = LOADER
        self.opened = self.hunting = False
        self.over = -1                   # пункт или цель под курсором
        self.cool = False                # после выбора не раскрываться, пока не увели мышь
        self.mouse = QPointF(-1, -1)
        self.area = (parent.width(), parent.height(), 1.0)
        self.measure_slots(KEYS)
        self.spread = Spring(0, 260, 22)         # раскрытие
        self.hunter = Spring(0, 300, 25)         # разлёт на цели
        self.left, self.right = Spring(), Spring()   # края пилюли выбранного
        self.hover_at, self.hover_on = Spring(0, 600, 48), Spring()
        self.press = Spring(0, 700, 24)
        self.glows = [Spring() for _ in NAMES]  # подсветка под курсором
        self.shifts = [Spring(0, 520, 40) for _ in range(TOOLS)]  # соседи уступают место
        self.grip = self.drag_x = 0.0
        for spring, value in zip((self.left, self.right), self.slot_edges(self.current)):
            spring.snap(value)
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.PreciseTimer)
        self.frames.timeout.connect(self.tick)
        self.stamp = 0.0
        self.opener = QTimer(self)
        self.opener.setSingleShot(True)
        self.opener.timeout.connect(self.open_under_mouse)
        self.closer = QTimer(self)
        self.closer.setSingleShot(True)
        self.closer.timeout.connect(lambda: self.set_open(False))
        self.shake = QTimer(self)  # пока выбирают, свои три пункта подрагивают
        self.shake.timeout.connect(self.update)

    def measure_slots(self, pins):
        self.keys = (*pins, "tools")
        self.names = [SHORT.get(key, f"место {i + 1}") for i, key in enumerate(pins)]
        self.names.append(NAMES[TOOLS])
        measure = QFontMetricsF(font(13))
        self.words = [measure.horizontalAdvance(name) for name in self.names]
        self.widths = [round(word + 25 + 32) for word in self.words]
        self.wide = sum(self.widths) + (COUNT - 1) * GAP + APARTNESS + 2 * EDGE
        self.wide += GAP + PEN

    def set_slots(self, pins):
        """Три своих пункта перед «Инструментами»."""
        if tuple(pins) == self.keys[:-1]:
            return
        self.measure_slots(pins)
        for spring, value in zip((self.left, self.right), self.slot_edges(self.current)):
            spring.snap(value)
        self.fit()

    # --- состояния -------------------------------------------------------
    open = property(lambda self: self.spread.x)    # 0..1
    hunt = property(lambda self: self.hunter.x)    # 0..1, у пружины может чуть перелетать
    glow = property(lambda self: [spring.x for spring in self.glows])

    def springs(self):
        return (self.spread, self.hunter, self.left, self.right, self.hover_at,
                self.hover_on, self.press, *self.glows, *self.shifts)

    def run(self):
        if not self.frames.isActive():
            self.stamp = time.monotonic()
            self.frames.start(15)
        self.fit()

    def tick(self):
        now = time.monotonic()
        passed, self.stamp = min(now - self.stamp, .05), now
        for spring in self.springs():
            spring.step(passed)
        if all(spring.resting for spring in self.springs()):
            self.frames.stop()
        self.fit()

    def set_open(self, value):
        self.closer.stop()
        self.opener.stop()
        if not value and self.editing:  # идёт выбор: капсула остаётся раскрытой
            return
        if value == self.opened:
            return
        self.opened = value
        if not value:
            self.hover(-1)
        self.spread.to = float(value)
        self.run()

    def set_editing(self, value):
        if value == self.editing:
            return
        self.editing = value
        if value:
            self.shake.start(33)
            self.set_open(True)
        else:
            self.drop()
            self.shake.stop()
            self.closer.start(CHOSEN)
        self.update()

    def open_under_mouse(self):
        self.set_open(True)
        self.hover(self.index_at(self.mouse))

    def set_hunt(self, value):
        if value == self.hunting:
            return
        if value:
            self.set_open(False)
        self.hunting = value
        if self.retired and self.area:  # капсулы не видно, пока не несут файл
            self.place(*self.area)
        self.hover(-1)
        self.hunter.to = float(value)
        self.run()

    def set_current(self, index):
        if index != self.current:
            ahead = index > self.current  # передний край пилюли бежит быстрее заднего
            for spring, fast in ((self.left, not ahead), (self.right, ahead)):
                spring.stiff, spring.damp = (620, 42) if fast else (300, 30)
            self.current = index
        for spring, value in zip((self.left, self.right), self.slot_edges(index)):
            spring.to = value
            if not self.opened and self.open <= 0:
                spring.snap()
        self.setAccessibleName(f"Разделы LOVI, открыт {self.names[index]}")
        self.run()

    def hover(self, index):
        self.setCursor(Qt.PointingHandCursor if index >= 0 else Qt.ArrowCursor)
        if index == self.over:
            return
        self.over = index
        for i, spring in enumerate(self.glows):
            spring.to = float(i == index)
        self.hover_on.to = float(0 <= index < COUNT and not self.hunting and index != self.current)
        if index >= 0:
            if index < COUNT:
                if self.hover_on.x < .05:  # новая подсветка появляется на месте
                    self.hover_at.snap(index)
                self.hover_at.to = float(index)
        self.run()

    # --- геометрия -------------------------------------------------------
    def body(self):
        """Ширина и высота капсулы сейчас."""
        k = clamp(self.open)
        return mix(REST[0], self.wide, k), mix(REST[1], TALL, k)

    blocked = False  # конвертер занял весь экран

    def place(self, width, height, shown):
        self.area = (width, height, shown)
        self.setVisible(shown > .01 and not self.blocked and not self.muted
                        and (not self.retired or self.hunting))
        if shown <= .01:
            self.opener.stop()
            self.closer.stop()
            self.opened = self.hunting = False
            self.over = -1
            for spring in (self.spread, self.hunter, self.hover_on, self.press, *self.glows):
                spring.snap(0)
        self.fit()

    def fit(self):
        """В покое виджет по капсуле, чтобы не перехватывать клики вокруг; пока что-то
        происходит, он сразу полного размера и по ходу анимации не дёргается."""
        width, height, shown = self.area
        busy = self.opened or self.hunting or self.open != 0 or self.hunt != 0
        w = max(self.wide, 2 * APART + ZONE[0] + 24) if busy else REST[0]
        h = TALL if busy else REST[1]
        half = math.ceil(w / 2) + PAD
        sink = (1 - shown) * 90
        self.setGeometry(width // 2 - half, int(height - BOTTOM - h - PAD + sink),
                         2 * half, h + 2 * PAD)
        self.update()

    def base(self):
        return QPointF(self.width() / 2, self.height() - PAD)

    def shape(self):
        w, h = self.body()
        base = self.base()
        return QRectF(base.x() - w / 2, base.y() - h, w, h)

    def slot_edges(self, index):
        """Края пункта относительно середины острова."""
        left = -self.wide / 2 + EDGE + sum(self.widths[:index]) + GAP * index
        if index >= TOOLS:
            left += APARTNESS
        return left, left + self.widths[index]

    def item_rect(self, index):
        """Место пункта в раскрытом острове; по нему и клики, и рисунок."""
        left, right = self.slot_edges(index)
        base = self.base()
        return QRectF(base.x() + left, base.y() - TALL / 2 - ITEM / 2, right - left, ITEM)

    def pencil_rect(self):
        base = self.base()
        x = base.x() + self.slot_edges(TOOLS)[1] + GAP
        return QRectF(x, base.y() - TALL / 2 - PEN / 2, PEN, PEN)

    def zone_rect(self, index, amount=None):
        """Цель для файла: index 0 конвертер, 1 компрессор."""
        base, (w, h) = self.base(), self.body()
        amount = self.hunt if amount is None else amount
        k, glow = clamp(amount), self.glows[index].x
        side = 1 if index else -1
        width = mix(w, ZONE[0], k) * (1 + .03 * glow)
        height = mix(h, ZONE[1], k) * (1 + .06 * glow)
        cx = base.x() + side * APART * amount
        cy = base.y() - mix(h, ZONE[1], k) / 2
        return QRectF(cx - width / 2, cy - height / 2, width, height)

    def zone_at(self, point):
        """Раздел, на цель которого указывает точка в координатах окна, или None."""
        if not self.hunting:
            return None
        local = QPointF(point) - QPointF(self.pos())
        for i, (section, _) in enumerate(ZONES):
            if self.zone_rect(i, 1.0).adjusted(-6, -16, 6, 16).contains(local):
                return section
        return None

    def drag_at(self, point):
        section = self.zone_at(point)
        self.hover(-1 if section is None else section - 1)
        return section

    # --- мышь и клавиши ---------------------------------------------------
    def index_at(self, point):
        if not self.opened or not QRectF(self.rect()).contains(point):
            return -1
        local = point.x() - self.base().x()
        if abs(local) > self.wide / 2 + 8:
            return -1
        if local > self.slot_edges(TOOLS)[1] + GAP / 2:
            return PENCIL
        for i in range(COUNT):
            if local < self.slot_edges(i)[1] + GAP / 2:
                return i
        return COUNT - 1

    def on_rest(self, point):
        base = self.base()
        rest = QRectF(base.x() - REST[0] / 2, base.y() - REST[1], *REST)
        return rest.adjusted(-4, -4, 4, 4).contains(point)

    def enterEvent(self, _):
        self.cool = False

    # --- перетаскивание своих трёх ----------------------------------------
    def carry(self, x):
        """Пункт едет за курсором; перейдя середину соседа, меняется с ним местами."""
        filled = sum(1 for key in self.keys[:TOOLS] if key)  # пустые места стоят в конце
        half = self.widths[self.drag] / 2
        first, last = self.item_rect(0), self.item_rect(filled - 1)
        self.drag_x = min(max(x - self.grip, first.left() + half), last.right() - half)
        while self.drag > 0 and self.drag_x - self.widths[self.drag] / 2 < \
                self.item_rect(self.drag - 1).center().x():
            self.swap(self.drag - 1)
        while self.drag < filled - 1 and self.drag_x + self.widths[self.drag] / 2 > \
                self.item_rect(self.drag + 1).center().x():
            self.swap(self.drag + 1)
        self.update()

    def swap(self, target):
        pins = list(self.keys[:TOOLS])
        was = {key: self.slot_edges(i)[0] + self.shifts[i].x for i, key in enumerate(pins) if key}
        pins[self.drag], pins[target] = pins[target], pins[self.drag]
        self.measure_slots(pins)
        for i, key in enumerate(pins):
            other = key and i != target
            self.shifts[i].snap(was[key] - self.slot_edges(i)[0] if other else 0)
            self.shifts[i].to = 0.0
        self.drag = target
        self.run()

    def drop(self):
        if self.drag is None:
            return
        index, self.drag = self.drag, None
        self.shifts[index].snap(self.drag_x - self.item_rect(index).center().x())
        self.shifts[index].to = 0.0  # отпущенный доезжает на место
        self.reordered.emit(list(self.keys[:TOOLS]))
        self.run()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.drag is not None:
            self.drop()
            self.setCursor(Qt.OpenHandCursor)

    def mouseMoveEvent(self, event):
        if self.hunting:
            return
        if self.drag is not None:
            return self.carry(event.position().x())
        self.mouse = event.position()
        if self.opened:
            self.closer.stop()
        elif self.on_rest(self.mouse):
            if not self.cool and not self.opener.isActive():
                self.opener.start(INTENT)
        else:
            self.cool = False
            self.opener.stop()
        index = self.index_at(self.mouse)
        self.hover(index)
        if self.movable(index):
            self.setCursor(Qt.OpenHandCursor)
        if index < 0 and self.on_rest(self.mouse):
            self.setCursor(Qt.PointingHandCursor)

    def leaveEvent(self, _):
        self.cool = False
        self.opener.stop()
        self.hover(-1)
        if self.opened:
            self.closer.start(LINGER)

    def mousePressEvent(self, event):
        point = event.position()
        index = self.index_at(point)
        if event.button() != Qt.LeftButton or (index < 0 and not self.on_rest(point)):
            return event.ignore()
        if self.movable(index):
            self.drag = index
            self.drag_x = self.item_rect(index).center().x()
            self.grip = point.x() - self.drag_x
            self.setCursor(Qt.ClosedHandCursor)
            self.update()
        elif index >= 0:
            self.choose(index)
        else:
            self.cool = False
            self.mouse = point
            self.open_under_mouse()

    def movable(self, index):
        return self.editing and 0 <= index < TOOLS and bool(self.keys[index])

    def choose(self, index):
        if index == PENCIL:
            self.cool = False
            return self.edit.emit()
        if self.editing:  # сначала закончить выбор
            return
        self.cool = True
        self.press.snap(1)
        self.press.to = 0.0
        self.set_current(index)
        self.hover_on.to = 0.0
        self.picked.emit(index)
        self.closer.start(CHOSEN)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right):
            self.set_open(True)
            index = (self.current + (1 if key == Qt.Key_Right else -1)) % COUNT
            self.set_current(index)
            self.picked.emit(index)
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.set_open(not self.opened)
        else:
            super().keyPressEvent(event)

    def focusOutEvent(self, _):
        if not self.cool:  # после клика даём пилюле доехать, закроет таймер
            self.set_open(False)

    # --- рисунок -----------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        hunt = clamp(self.hunt)
        if hunt > .001:
            shapes = [self.zone_rect(0), self.zone_rect(1)]
        else:
            shapes = [self.shape()]
        body = QPainterPath()
        body.setFillRule(Qt.WindingFill)
        for rect in shapes:
            part = QPainterPath()
            part.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
            body = body.united(part)
        p.setPen(Qt.NoPen)
        for spread in (12, 8, 4):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, 7))
            for rect in shapes:
                r = rect.adjusted(-spread, -spread + 5, spread, spread + 3)
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(body, QColor(T["fg"]))
        if hunt > .001:
            for i, (section, text) in enumerate(ZONES):
                rect, glow = self.zone_rect(i), self.glows[i].x
                if glow > .01:
                    p.setPen(Qt.NoPen)
                    p.setBrush(faded("ac", glow))
                    p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
                color = QColor(T["on" if self.over == i else "bg"])
                color.setAlphaF(clamp(hunt * 1.6 - .6))
                self.caption(p, rect.center(), GLYPHS[section], text, color,
                             18 * (1 + .3 * clamp(glow)))
        k = clamp(self.open)
        alpha = clamp(1 - hunt * 2.5)
        rest = clamp(1 - k * 2.6) * alpha
        p.setClipPath(body)
        if rest > .01:
            self.paint_rest(p, rest)
        if hunt < .4:
            self.paint_drop(p, k, alpha)
        if self.hasFocus():
            p.setClipping(False)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            r = self.shape().adjusted(-3, -3, 3, 3)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)

    def rest_parts(self):
        """Где в покое стоят значок с подписью и три точки."""
        wide = self.words[self.current]
        left = self.base().x() - (18 + 9 + wide + 13 + DOTS) / 2
        cy = self.base().y() - self.body()[1] / 2
        x, dots = left + 27 + wide + 13, []
        for i in range(COUNT):
            if i == TOOLS:
                x += 5  # в точках тоже виден просвет перед «Инструментами»
            width = 14 if i == self.current else 5
            dots.append(QRectF(x, self.base().y() - REST[1] / 2 - 2.5, width, 5))
            x += width + 4
        return left, cy, wide, dots

    def paint_rest(self, p, alpha):
        left, cy, wide, _ = self.rest_parts()
        color = faded("bg", alpha)
        name = self.names[self.current]
        mark(p, self.keys[self.current], QPointF(left + 9, cy), 18, color)
        p.setFont(font(13))
        p.setPen(color)
        p.drawText(QRectF(left + 27, cy - 12, wide + 4, 24), Qt.AlignLeft | Qt.AlignVCenter,
                   name)

    def paint_drop(self, p, k, alpha):
        """Точки, пилюля выбранного, которая вырастает из своей точки, и подписи."""
        base, dots = self.base(), self.rest_parts()[3]
        p.setPen(Qt.NoPen)
        p.setBrush(faded("bg", .3 * clamp(1 - k * 3) * alpha))
        for i, dot in enumerate(dots):
            if i != self.current:
                p.drawRoundedRect(dot, 2.5, 2.5)
        if self.hover_on.x > .01:
            place = min(max(self.hover_at.x, 0.0), COUNT - 1.0)
            low, high = int(place), min(int(place) + 1, COUNT - 1)
            a, b, f = self.item_rect(low), self.item_rect(high), place - low
            p.setBrush(faded("bg", .09 * clamp(self.hover_on.x) * k * alpha))
            p.drawRoundedRect(QRectF(mix(a.x(), b.x(), f), a.y(), mix(a.width(), b.width(), f),
                                     ITEM), ITEM / 2, ITEM / 2)
        dot, grow = dots[self.current], k * k * (3 - 2 * k)
        left = mix(dot.left(), base.x() + self.left.x, grow)
        right = mix(dot.right(), base.x() + self.right.x, grow)
        stretch = clamp(abs(self.right.x - self.left.x - self.widths[self.current]) / 160)
        tall = mix(5, ITEM - stretch * 10 - self.press.x * 5, grow)
        cy = mix(dot.center().y(), base.y() - TALL / 2, grow)
        pill = QRectF(left, cy - tall / 2, max(right - left, tall), tall)
        self.paint_apart(p, clamp((k - .45) / .55) * alpha)
        p.setPen(Qt.NoPen)
        p.setBrush(faded("ac", alpha))
        p.drawRoundedRect(pill, tall / 2, tall / 2)
        shown = clamp((k - .45) / .55) * alpha
        if shown <= .01:
            return

        def captions(name):
            order = sorted(range(COUNT), key=lambda i: i == self.drag)  # тащимый поверх всех
            for i in order:
                center = self.item_rect(i).center() + QPointF(0, (1 - shown) * 5)
                if i == self.drag:
                    center.setX(self.drag_x)
                elif i < TOOLS:
                    center.setX(center.x() + self.shifts[i].x)
                p.save()
                if i == self.drag:  # приподнят над капсулой своей плашкой
                    if name == "bg":
                        lifted = self.item_rect(i)
                        lifted.moveCenter(center)
                        p.setPen(QPen(faded("ac", shown), 1.5))
                        p.setBrush(QColor(T["fg"]))
                        p.drawRoundedRect(lifted, ITEM / 2, ITEM / 2)
                elif self.editing and i < TOOLS:
                    p.translate(center)
                    p.rotate(2.6 * math.sin(time.monotonic() * 17 + i * 2))
                    p.translate(-center)
                if i == self.waiting:
                    pass
                elif not self.keys[i]:  # свободное место при выборе
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(faded("bg", .34 * shown), 1.4, Qt.DashLine, Qt.RoundCap))
                    p.drawRoundedRect(self.item_rect(i).adjusted(2, 2, -2, -2), 19, 19)
                    p.setPen(faded("bg", .5 * shown))
                    p.setFont(font(12, False))
                    p.drawText(self.item_rect(i), Qt.AlignCenter, self.names[i])
                else:
                    self.caption(p, center, self.keys[i], self.names[i], faded(name, shown))
                p.restore()

        captions("bg")
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(pill, tall / 2, tall / 2)
        p.setClipPath(clip, Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        p.setBrush(faded("ac", alpha))
        p.drawPath(clip)
        captions("on")
        p.restore()
        spot = self.pencil_rect().translated(0, (1 - shown) * 5)
        p.setPen(Qt.NoPen)
        p.setBrush(faded("ac", shown) if self.editing else
                   faded("bg", (.2 if self.over == PENCIL else .09) * shown))
        p.drawEllipse(spot)
        glyph(p, "check" if self.editing else "pencil", spot.center(), 18,
              faded("on" if self.editing else "bg", shown))

    def paint_apart(self, p, shown):
        """Черта и пунктирный контур, отделяющие «Инструменты»."""
        if shown <= .01:
            return
        item = self.item_rect(TOOLS)
        p.setPen(Qt.NoPen)
        p.setBrush(faded("bg", .14 * shown))
        p.drawRoundedRect(QRectF(item.left() - (APARTNESS + GAP) / 2 - 1, item.center().y() - 13,
                                 2, 26), 1, 1)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(faded("ac", shown), 1.5, Qt.DashLine, Qt.RoundCap))
        p.drawRoundedRect(item.adjusted(.5, .5, -.5, -.5), ITEM / 2, ITEM / 2)

    def caption(self, p, center, kind, text, color, size=18.0):
        """Значок и подпись одной группой по центру."""
        p.setFont(font(13))
        wide = QFontMetricsF(p.font()).horizontalAdvance(text)
        left = center.x() - (18 + 7 + wide) / 2
        mark(p, kind, QPointF(left + 9, center.y()), size, color)
        p.setPen(color)
        p.drawText(QRectF(left + 25, center.y() - 12, wide + 4, 24),
                   Qt.AlignLeft | Qt.AlignVCenter, text)


def describe_files(paths):
    """«отпуск.mov · 1,2 ГБ» или «3 файла · 48 МБ»."""
    size = float(sum(os.path.getsize(p) for p in paths if os.path.isfile(p)))
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024 or unit == "ГБ":
            break
        size /= 1024
    weight = f"{size:.1f}".replace(".", ",").replace(",0", "") + " " + unit
    count = len(paths)
    if count == 1:
        return f"{os.path.basename(paths[0].rstrip('/' + os.sep))} · {weight}"
    word = ("файл" if count % 10 == 1 and count % 100 != 11 else
            "файла" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "файлов")
    return f"{count} {word} · {weight}"


class Soon(QWidget):
    """Место будущих разделов: поле для файлов с пометкой «скоро»."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(64)
        self.text = ""
        self.grow = 1.0
        self.anim = None
        self.tag = True  # пометка «скоро»

    def show_text(self, text, loaded=False):
        self.text, self.loaded = text, loaded
        self.setAccessibleName(text)
        halt(self.anim)
        curve = QEasingCurve(QEasingCurve.OutBack)

        def step(v):
            self.grow = v
            self.update()

        self.grow = 0.0
        self.anim = animate(self, 0.0, 1.0, 560, step, curve)

    def paintEvent(self, _):
        if not self.text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        width = mix(420, 520, self.grow)
        rect = QRectF((self.width() - width) / 2, 1.5, width, 60)
        pen = QPen(QColor(T["ac" if self.loaded else "line"]), 1.5, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(rect, 30, 30)
        if self.tag:
            tag = QRectF(rect.right() - 92, rect.center().y() - 15, 80, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(tag, 15, 15)
            p.setFont(font(12))
            p.setPen(QColor(T["mu"]))
            p.drawText(tag, Qt.AlignCenter, "СКОРО")
        p.setFont(font(15, self.loaded))
        p.setPen(faded("fg" if self.loaded else "mu", clamp(self.grow)))
        room = QRectF(rect.left() + 26, rect.top(), rect.width() - (132 if self.tag else 52),
                      rect.height())
        text = QFontMetricsF(p.font()).elidedText(self.text, Qt.ElideMiddle, room.width())
        p.drawText(room, (Qt.AlignLeft if self.tag else Qt.AlignHCenter) | Qt.AlignVCenter, text)
