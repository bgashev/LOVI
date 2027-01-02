"""Виды Analyzer: колонка разделов, «Автозагрузка» и общая картинка разделов, которые ещё строятся."""
import math
import sys
import threading
import time

from PySide6.QtCore import QByteArray, QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QFrame, QScrollArea, QVBoxLayout, QWidget

from ..llm.smooth import SmoothLine
from ..studio import text
from ..toolparts import painter
from ..voiceparts import Segments
from ..widgets import T, animate, reduced_motion
from . import startup
from .icons import ICONS

NAV = 208
ROW = 36
GROUPS = (("Чистка", (("Мусор", "trash-2"), ("Браузеры", "globe"), ("Кэш программ", "package"))),
          ("Программы", (("Удаление программ", "app-window"), ("Расширения браузеров", "puzzle"), ("Давно не открывал", "moon"))),
          ("Система", (("Процессы", "activity"), ("Долгий старт", "timer"), ("Контекстное меню", "mouse-pointer-click"))),
          ("Здоровье", (("Диски", "disc"), ("Температуры", "thermometer"), ("Батарея", "battery-medium"), ("Драйверы", "cpu"), ("Сбои", "triangle-alert"))),
          ("Сеть и защита", (("Кто в интернете", "radio-tower"), ("Скорость сети", "gauge"), ("Wi-Fi", "wifi"), ("Камера и микрофон", "video"), ("Сторож", "shield"))))
MAIN = (("startup", "Автозагрузка", "power"), ("disk", "Память", "hard-drive"))


def icon(p, name, box, color):
    color = QColor(color)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color.name()}" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(box))


def faded(color, alpha):
    color = QColor(color)
    color.setAlpha(alpha)
    return color


# --- колонка ----------------------------------------------------------------------
class Nav(QWidget):
    """Разделы. Группы складываются, открыта не больше одной: всё помещается без прокрутки."""
    picked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.current, self.group, self.hover = "startup", None, None
        self.share = [0.0] * len(GROUPS)       # насколько раскрыта каждая
        self.anim = None
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Разделы Analyzer")

    def rows(self):
        """(вид, ключ, подпись, значок, прямоугольник, видимая доля)"""
        y, wide = 8.0, self.width() - 16
        for key, name, glyph in MAIN:
            yield "page", key, name, glyph, QRectF(8, y, wide, ROW), 1.0
            y += ROW + 2
        y += 10
        for i, (title, inside) in enumerate(GROUPS):
            yield "group", i, title, "chevron-down", QRectF(8, y, wide, ROW), 1.0
            y += ROW
            share, top = self.share[i], y
            if share > .001:
                for name, glyph in inside:
                    seen = max(0.0, min(1.0, (top + len(inside) * ROW * share - y) / ROW))
                    if seen > .01:
                        yield "page", name, name, glyph, QRectF(8, y, wide, ROW), seen
                    y += ROW
                y = top + len(inside) * ROW * share

    def open_group(self, index):
        self.group = None if self.group == index else index
        start = list(self.share)
        goal = [1.0 if i == self.group else 0.0 for i in range(len(GROUPS))]

        def step(t):
            self.share = [a + (b - a) * t for a, b in zip(start, goal)]
            self.update()
        if self.anim is not None:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        if reduced_motion() or not self.isVisible():
            return step(1.0)
        self.anim = animate(self, 0.0, 1.0, 320, step, QEasingCurve.InOutCubic)

    def at(self, point):
        return next(((kind, key) for kind, key, _, _, box, seen in self.rows() if seen > .5 and box.contains(point)), None)

    def mouseMoveEvent(self, event):
        hover = self.at(event.position())
        if hover != self.hover:
            self.hover = hover
            self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        hit = self.at(event.position())
        if not hit:
            return
        if hit[0] == "group":
            self.open_group(hit[1])
        else:
            self.pick(hit[1])

    def keyPressEvent(self, event):
        if event.key() not in (Qt.Key_Up, Qt.Key_Down):
            return super().keyPressEvent(event)
        keys = [k for k, _, _ in MAIN] + [name for _, inside in GROUPS for name, _ in inside]
        key = keys[(keys.index(self.current) + (1 if event.key() == Qt.Key_Down else -1)) % len(keys)]
        group = next((i for i, (_, inside) in enumerate(GROUPS) if key in [n for n, _ in inside]), None)
        if group is not None and group != self.group:
            self.open_group(group)
        self.pick(key)

    def pick(self, key):
        self.current = key
        self.update()
        self.picked.emit(key)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(faded(T["soft"], 120))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        soon = {name for _, inside in GROUPS for name, _ in inside}
        for kind, key, name, glyph, box, seen in self.rows():
            p.save()
            p.setClipRect(QRectF(box.x(), box.y(), box.width(), box.height() * seen))
            p.setOpacity(seen)
            if kind == "page" and key == self.current:
                p.setBrush(QColor(T["card"]))
                p.setPen(QPen(faded(T["ac"], 130), 1.5))
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 12, 12)
            elif self.hover == (kind, key):
                p.setPen(Qt.NoPen)
                p.setBrush(faded(T["card"], 150))
                p.drawRoundedRect(box, 12, 12)
            if kind == "group":
                text(p, box.adjusted(12, 0, -30, 0), name, 11, T["mu"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
                p.translate(box.right() - 18, box.center().y())
                p.rotate(180 * self.share[key])
                icon(p, glyph, QRectF(-7, -7, 14, 14), T["mu"])
            else:
                color = T["mu"] if key in soon and key != self.current else T["fg"]
                icon(p, glyph, QRectF(box.x() + 11, box.center().y() - 8, 16, 16), color)
                text(p, box.adjusted(36, 0, -6, 0), name, 12, color, 500 if key in soon else 700,
                     align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            p.restore()


# --- «В разработке» ----------------------------------------------------------------
class Building(QWidget):
    """Одна картинка на все будущие разделы: за матовым стеклом плывёт шар, на стекле собирается раздел."""
    LOOP = 5.2
    TILES = ((0, 0, 2, 1), (2, 0, 1, 1), (0, 1, 1, 1), (1, 1, 2, 1))     # клетка: x, y, ширина, высота

    def __init__(self, parent):
        super().__init__(parent)
        self.glyph = "activity"
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.update)

    def show_for(self, glyph):
        self.glyph, self.born = glyph, time.monotonic()
        self.update()

    def showEvent(self, _):
        if not reduced_motion():
            self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()

    @staticmethod
    def spring(t):
        """0 → 1 с лёгким перелётом."""
        if t <= 0:
            return 0.0
        return 1.0 if t >= 1 else 1 - math.exp(-6 * t) * math.cos(9 * t) * (1 - t)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        still = reduced_motion()
        now = 2.6 if still else time.monotonic() - self.born
        t = now % self.LOOP
        cx, cy = self.width() / 2, min(self.height() * .42, 250)
        glass = QRectF(cx - 112, cy - 82, 224, 164)

        def ball(alpha, size):
            angle = now * .9
            at = QPointF(cx + math.cos(angle) * 128, cy + math.sin(angle * 1.35) * 92)
            fill = QRadialGradient(at, size)
            fill.setColorAt(0, faded(T["ac"], alpha))
            fill.setColorAt(.55 if size < 40 else .25, faded(T["ac"], alpha))
            fill.setColorAt(1, faded(T["ac"], 0))
            p.setBrush(fill)
            p.drawEllipse(at, size, size)

        ball(235, 36)                                   # резкий — там, где стекло его не закрывает
        shape = QPainterPath()
        shape.addRoundedRect(glass, 28, 28)
        p.save()
        p.setClipPath(shape)
        p.setBrush(QColor(T["bg"]))
        p.drawRect(glass)
        ball(150, 78)                                   # за стеклом тот же шар размыт
        p.restore()
        shine = QLinearGradient(glass.topLeft(), glass.bottomRight())
        shine.setColorAt(0, faded(T["card"], 190))
        shine.setColorAt(1, faded(T["card"], 95))
        p.setBrush(shine)
        p.setPen(QPen(faded("#FFFFFF", 110), 1.2))
        p.drawPath(shape)
        p.setPen(Qt.NoPen)

        cell, gap = 56.0, 8.0
        left, top = cx - (cell * 3 + gap * 2) / 2, cy - (cell * 2 + gap) / 2
        for i, (x, y, w, h) in enumerate(self.TILES):
            come = self.spring((t - .25 - i * .38) / .9)
            gone = max(0.0, min(1.0, (t - 4.3 - i * .08) / .5)) ** 2
            seen = min(1.0, come) * (1 - gone)
            if seen <= .01:
                continue
            box = QRectF(left + x * (cell + gap), top + y * (cell + gap), w * cell + (w - 1) * gap, h * cell + (h - 1) * gap)
            box.translate(0, -54 * (1 - come) + 26 * gone)
            p.setOpacity(seen)
            p.setBrush(QColor(T["card"]) if i else faded(T["ac"], 225))
            p.drawRoundedRect(box, 14, 14)
            if i == 0:
                icon(p, self.glyph, QRectF(box.x() + 16, box.center().y() - 13, 26, 26), T["on"])
                p.setBrush(faded(T["on"], 200))
                p.drawRoundedRect(QRectF(box.x() + 54, box.center().y() - 8, 46, 6), 3, 3)
                p.setBrush(faded(T["on"], 120))
                p.drawRoundedRect(QRectF(box.x() + 54, box.center().y() + 3, 30, 6), 3, 3)
            elif i == 1:                                # кольцо дорисовывается
                ring = QRectF(box.center().x() - 16, box.center().y() - 16, 32, 32)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["soft"]), 6))
                p.drawEllipse(ring)
                p.setPen(QPen(QColor(T["ac"]), 6, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(ring, 90 * 16, int(-260 * 16 * max(0.0, min(1.0, (t - 1.2) / 1.6))))
                p.setPen(Qt.NoPen)
            else:                                       # столбики дышат
                bars = 3 if i == 2 else 7
                for n in range(bars):
                    high = 10 + 24 * (.5 + .5 * math.sin(now * 3 + n * .9 + i))
                    p.setBrush(faded(T["ac"], 90 + 120 * n // bars))
                    step = (box.width() - 20) / bars
                    p.drawRoundedRect(QRectF(box.x() + 10 + n * step, box.bottom() - 10 - high, step - 4, high), 3, 3)
            p.setOpacity(1)


# --- «Автозагрузка» ----------------------------------------------------------------
class Line(QAbstractButton):
    """Строка списка: значок вида, название, что это, тумблер."""

    def __init__(self, item, owner):
        super().__init__(owner)
        self.item, self.owner = item, owner
        self.spot, self.busy, self.anim = float(item.on), False, None
        self.setFixedHeight(54)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{item.name}: {'включено' if item.on else 'выключено'}")
        self.setToolTip(item.note)
        if not item.locked:
            self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: owner.flip(self))

    def settle(self):
        goal = float(self.item.on)
        self.setAccessibleName(f"{self.item.name}: {'включено' if self.item.on else 'выключено'}")
        if reduced_motion() or not self.isVisible():
            self.spot = goal
            return self.update()

        def move(v):
            self.spot = v
            self.update()
        self.anim = animate(self, self.spot, goal, 320, move, QEasingCurve.OutBack)

    def paintEvent(self, _):
        p = painter(self)
        item, box = self.item, QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(faded(T["ac"], 130), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 14, 14)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(12, 10, 34, 34), 10, 10)
        icon(p, ("app-window", "settings-2", "calendar-clock")[item.kind], QRectF(20, 18, 18, 18), T["fg"])
        kind = ("Программа", "Служба", "Задача")[item.kind]
        wide = self.width() - 58 - 74
        text(p, QRectF(58, 9, wide, 19), item.name, 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(58, 28, wide, 16), f"{kind} · {item.note}", 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        if item.locked:
            return icon(p, "lock", QRectF(self.width() - 42, 19, 16, 16), T["mu"])
        track = QRectF(self.width() - 58, 15, 42, 24)
        p.setOpacity(.45 if self.busy else 1)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 12, 12)
        p.setBrush(faded(T["ac"], int(255 * max(0.0, min(1.0, self.spot)))))
        p.drawRoundedRect(track, 12, 12)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(track.x() + 3 + 18 * self.spot, track.y() + 3, 18, 18))


class Startup(QWidget):
    loaded = Signal(list)
    flipped = Signal(object, bool, str)
    changed = Signal()

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        self.items, self.lines, self.kind = [], [], -1
        self.reading, self.asked, self.message = False, False, ""
        self.tabs = Segments([(-1, "Все"), (startup.APP, "Программы"), (startup.SERVICE, "Службы"), (startup.TASK, "Задачи")], -1, 92, 36)
        self.tabs.setParent(self)
        self.mac = sys.platform == "darwin"         # на Mac служб и задач в этом списке нет: вкладки не нужны
        self.tabs.setVisible(not self.mac)
        self.tabs.changed.connect(self.pick_kind)
        self.find = SmoothLine(self)
        self.find.setPlaceholderText("Найти")
        self.find.setAccessibleName("Найти в автозагрузке")
        self.find.typed.connect(lambda _: self.sift())
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)     # листается колесом, полоса не нужна
        inner = QWidget()
        self.column = QVBoxLayout(inner)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(6)
        self.column.addStretch()
        self.scroll.setWidget(inner)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.loaded.connect(self.fill)
        self.flipped.connect(self.after)
        self.paint_style()

    def paint_style(self):
        self.find.setStyleSheet(f"QPlainTextEdit {{ background: {T['soft']}; border: none; border-radius: 18px; padding: 8px 14px; color: {T['fg']}; }}")

    def off(self):
        """Службы, которые выключили мы: система их в автозапуске уже не числит."""
        return list(self.host.settings.get("startup_off") or [])

    def load(self):
        if self.reading:
            return
        self.reading, self.asked, off = True, True, self.off()
        self.update()
        threading.Thread(target=lambda: self.send(self.loaded, self.read(off)), daemon=True).start()

    @staticmethod
    def read(off):
        try:
            return startup.scan(off)
        except Exception:       # чужие записи бывают любыми: пустой список лучше падения
            return []

    @staticmethod
    def send(signal, *args):
        try:
            signal.emit(*args)
        except RuntimeError:    # экран уже закрыли
            pass

    def fill(self, items):
        self.reading, self.items = False, items
        for line in self.lines:
            line.hide()
            line.deleteLater()
        self.lines = [Line(item, self) for item in items]
        for at, line in enumerate(self.lines):
            self.column.insertWidget(at, line)
        self.sift()
        self.changed.emit()

    def pick_kind(self, kind):
        self.kind = kind
        self.sift()

    def sift(self):
        word = self.find.text().strip().lower()
        for line in self.lines:
            item = line.item
            line.setVisible((self.kind < 0 or item.kind == self.kind) and word in (item.name + " " + item.note).lower())
        self.scroll.verticalScrollBar().setValue(0)
        self.update()

    def flip(self, line):
        item = line.item
        if item.locked or line.busy:
            return
        line.busy, self.message, goal = True, "", not item.on
        line.update()

        def job():
            try:
                startup.switch(item, goal)
                error = ""
            except startup.Refused as refused:
                error = str(refused)
            except Exception:
                error = "Не получилось переключить"
            self.send(self.flipped, line, goal, error)
        threading.Thread(target=job, daemon=True).start()

    def after(self, line, goal, error):
        line.busy, self.message = False, error
        if not error and line.item.kind == startup.SERVICE:
            off = set(self.off()) - {line.item.key} if goal else set(self.off()) | {line.item.key}
            self.host.set_option("startup_off", sorted(off))
        line.settle()
        self.update()
        self.changed.emit()

    def status(self):
        if self.reading:
            return "Смотрю, что запускается…"
        if self.message:
            return self.message
        return "Изменения подействуют со следующего входа" if self.mac else "Что запускается вместе с компьютером"

    def resizeEvent(self, _):
        w = self.width()
        self.tabs.move(0, 98)
        left = 0 if self.mac else self.tabs.width() + 10
        self.find.setGeometry(left, 98, max(80, w - left), 36)
        self.scroll.setGeometry(0, 144, w, max(0, self.height() - 144))

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        card = QRectF(0, 0, self.width(), 86)
        p.drawRoundedRect(card, 20, 20)
        free = [i for i in self.items if not i.locked]
        on = [i for i in free if i.on]
        text(p, QRectF(20, 12, 120, 44), "…" if self.reading else str(len(on)), 34, T["fg"], 800, True, Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(20, 58, 150, 16), f"включено из {len(free)}", 11, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        wide = self.width() - 190 - 20
        x = 190.0
        names = ("Программы", "Службы", "Задачи")
        kinds = 1 if self.mac else 3
        for kind in range(kinds):
            count = sum(1 for i in on if i.kind == kind)
            part = (wide - 8) * (count / len(on)) if on else 0
            if part > 1:
                p.setPen(Qt.NoPen)
                p.setBrush(faded(T["ac"], 255 - kind * 75))
                p.drawRoundedRect(QRectF(x, 30, part, 12), 6, 6)
                x += part + 4
        for kind in range(kinds):
            left = 190 + kind * min(130, wide / 3)
            p.setPen(Qt.NoPen)
            p.setBrush(faded(T["ac"], 255 - kind * 75))
            p.drawEllipse(QRectF(left, 58, 8, 8))
            text(p, QRectF(left + 13, 54, 110, 16), f"{names[kind]} {sum(1 for i in on if i.kind == kind)}", 11, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        if not self.reading and not any(line.isVisibleTo(self) for line in self.lines):
            text(p, QRectF(0, 190, self.width(), 24), "Ничего не нашлось" if self.items else "Здесь пока пусто", 13, T["mu"], 600)
