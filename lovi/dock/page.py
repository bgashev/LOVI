"""Dock: настройки. Слева живой экран с твоим доком, справа вид, движение, поведение и состав."""
import math
import os

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from .. import clip, voiceparts
from ..hotkey import art, system
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat, scroller
from ..llm.edges import Edges
from ..llm.smooth import SmoothLine
from ..pace import tune
from ..prefs.kit import glass_switch
from ..smart import halt
from ..studio import TOP, FullPage, text
from ..toolparts import painter
from ..viewers.stage import Fader
from ..voiceparts import cool, header, place_header
from ..widget.shop import scene
from ..widgets import T, animate, reduced_motion
from . import faces, service, shelf, win
from .row import Row, drop, hop

SIDE, GAP = 22, 14
TILES = ("#5A7BFF", "#3FB37F", "#E0628F", "#E9A23B", "#7B6CF0", "#E5604D", "#2FA8B8")
TABS = (("look", "Вид", "image"), ("move", "Движение", "wavy"), ("act", "Поведение", "press"), ("mix", "Состав", "grid"))
art.PATHS.update({"d:l": "M3 4h18v16H3zM6 7v10", "d:b": "M3 4h18v16H3zM8 17h8", "d:r": "M3 4h18v16H3zM18 7v10", "d:hide": "M4 5h16M12 9v9M8 14l4 4l4-4", "d:room": "M3 4h18v16H3zM3 16h18M8 7h8v6H8z",
                  "d:win": "M3 5h18v14H3zM3 9h18", "d:text": "M5 6h14M12 6v13", "d:mono": "M12 3a9 9 0 1 0 0 18zM12 3a9 9 0 0 1 0 18"})


class Choice(QWidget):
    """Ряд карточек: на каждой маленький живой рисунок того, что она меняет."""
    picked = Signal(str)
    HIGH = 104

    def __init__(self, kind, options, value):
        super().__init__()
        self.kind, self.options, self.value, self.hot, self.clock = kind, options, value, None, 0.0
        self.setFixedHeight(self.HIGH)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName({"style": "Стиль", "pos": "Где стоит", "hover": "Под мышью", "launch": "Запуск", "mark": "Что открыто"}[kind])
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def live(self):
        if not self.window().isMinimized() and self.visibleRegion().isEmpty() is False:
            self.clock += self.timer.interval() / 1000
            self.update()

    def showEvent(self, _):
        if self.kind in ("hover", "launch") and not reduced_motion():
            self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def cell(self, n):
        w = (self.width() - (len(self.options) - 1) * 10) / len(self.options)
        return QRectF(n * (w + 10), 0, w, self.HIGH)

    def mouseMoveEvent(self, event):
        hot = next((n for n in range(len(self.options)) if self.cell(n).contains(event.position())), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = next((n for n in range(len(self.options)) if self.cell(n).contains(event.position())), None)
        if n is not None:
            self.choose(self.options[n][0])

    def keyPressEvent(self, event):
        names = [k for k, _ in self.options]
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step:
            return self.choose(names[(names.index(self.value) + step) % len(names)])
        super().keyPressEvent(event)

    def choose(self, key):
        if key != self.value:
            self.value = key
            self.update()
            self.picked.emit(key)

    def paintEvent(self, _):
        p = painter(self)
        for n, (key, name) in enumerate(self.options):
            box, on = self.cell(n), key == self.value
            p.setPen(QPen(QColor(T["ac"]), 1.8) if on else Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 20, 20)
            pane = QRectF(box.left() + 8, box.top() + 8, box.width() - 16, 60)
            p.save()
            path = QPainterPath()
            path.addRoundedRect(pane, 14, 14)
            p.setClipPath(path)
            fill = QLinearGradient(pane.topLeft(), pane.bottomRight())
            for at, tone in ((0, "#5673B4"), (.55, "#B9857E"), (1, "#574077")):
                fill.setColorAt(at, QColor(tone))
            p.fillRect(pane, fill)
            self.draw(p, pane, key)
            p.restore()
            text(p, QRectF(box.left(), box.bottom() - 32, box.width(), 24), name, 12.5, T["fg" if on else "mu"], 700)

    def draw(self, p, pane, key):
        c, t = pane.center(), self.clock
        def dots(y, size, step, scales=None, lifts=None, count=5):
            """Значки в ряд: выросший раздвигает соседей."""
            scales, lifts = scales or [1] * count, lifts or [0] * count
            x = c.x() - (sum(size * k for k in scales) + (step - size) * (count - 1)) / 2
            p.setBrush(QColor(255, 255, 255, 235))
            for k, lift in zip(scales, lifts):
                p.drawRoundedRect(QRectF(x, y - size * k - lift, size * k, size * k), size * k * .28, size * k * .28)
                x += size * k + step - size
        p.setPen(Qt.NoPen)
        if self.kind == "pos":
            p.setBrush(QColor(12, 11, 14, 190))
            bar = {"l": QRectF(pane.left() + 6, c.y() - 21, 11, 42), "r": QRectF(pane.right() - 17, c.y() - 21, 11, 42), "b": QRectF(c.x() - 27, pane.bottom() - 16, 54, 11)}[key]
            p.drawRoundedRect(bar, 5.5, 5.5)
            p.setBrush(QColor("#FFFFFF"))
            for n in range(4):
                q = QRectF(bar.left() + 3, bar.top() + 4 + n * 9.2, 5, 5) if key != "b" else QRectF(bar.left() + 5 + n * 12.4, bar.top() + 3, 5, 5)
                p.drawRoundedRect(q, 1.5, 1.5)
            return
        ground = QRectF(c.x() - 46, pane.bottom() - 30, 92, 24)
        low = ground.bottom() - 5
        if self.kind == "style":
            if key == "isles":
                for x, w in ((-48, 40), (-4, 28), (28, 20)):
                    p.setBrush(QColor(255, 255, 255, 70))
                    p.drawRoundedRect(QRectF(c.x() + x, ground.top(), w, 24), 8, 8)
                for x in (-43, -26, 1, 14 - 1, 31):
                    p.setBrush(QColor(255, 255, 255, 240))
                    p.drawRoundedRect(QRectF(c.x() + x, ground.top() + 6, 11 if x != 1 and x != 13 else 9, 12), 3.4, 3.4)
                return
            if key == "line":
                fill = QLinearGradient(ground.left(), 0, ground.right(), 0)
                for at, a in ((0, 0), (.5, 255), (1, 0)):
                    fill.setColorAt(at, QColor(255, 255, 255, a))
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(ground.left(), ground.bottom() + 1, 92, 2.4), 1.2, 1.2)
            else:
                p.setBrush(QColor("#0B0B0C") if key == "black" else QColor(255, 255, 255, 78))
                p.drawRoundedRect(ground, 8, 8)
                if key == "glass":
                    p.setPen(QPen(QColor(255, 255, 255, 150), 1))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(ground.adjusted(.5, .5, -.5, -.5), 8, 8)
                    p.setPen(Qt.NoPen)
            return dots(low, 13, 17)
        p.setBrush(QColor(12, 11, 14, 150))
        p.drawRoundedRect(ground, 8, 8)
        if self.kind == "hover":
            at = math.sin(t * 1.7) * 2.2
            near = [max(0.0, math.cos(min(1.0, abs(n - 2 - at) / 2.2) * math.pi / 2)) for n in range(5)]
            if key == "glow":
                for n in range(5):
                    for grow in (7, 4):
                        p.setBrush(QColor(255, 255, 255, round(60 * near[n])))
                        q = QRectF(c.x() + (n - 2) * 17 - 6.5, low - 13, 13, 13).adjusted(-grow, -grow, grow, grow)
                        p.drawRoundedRect(q, 7, 7)
            dots(low, 13, 17, [1 + .6 * q if key == "zoom" else 1 for q in near], [9 * q if key == "lift" else 0 for q in near])
            if key != "calm":
                x = c.x() + at * 17
                art.sign(p, "press", QRectF(x - 5, pane.top() + 4, 11, 11), "#FFFFFF", 2)
        elif self.kind == "launch":
            v = (t % 1.7) / .95
            up, flat = (hop(v) if key == "hop" else drop(v) if key == "drop" else (0, 0)) if v < 1 else (0, 0)
            size = 17
            p.setBrush(QColor("#FFFFFF"))
            p.save()
            p.translate(c.x(), low + 1 - up * size)
            p.scale(1 + flat, 1 - flat)
            p.drawRoundedRect(QRectF(-size / 2, -size, size, size), 5, 5)
            p.restore()
            if key == "ring":
                box = QRectF(c.x() - 13, low - size / 2 - 12, 26, 26)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(box, 90 * 16, -round(min(1.0, v) * 360 * 16))
        else:
            dots(low - 4, 12, 17, count=3)
            y = ground.bottom() - 5
            if key == "glow":
                p.setBrush(QColor(255, 255, 255, 70))
                p.drawRoundedRect(QRectF(c.x() - 9, y - 2, 18, 6), 3, 3)
            p.setBrush(QColor("#FFFFFF"))
            wide = {"dot": 4, "bar": 11, "glow": 13}[key]
            p.drawRoundedRect(QRectF(c.x() - wide / 2, y, wide, 4 if key == "dot" else 2.6), 2, 2)


class Line(clip.Toggle):
    """Строка с тумблером. Значок отзывается на переключение: подпрыгивает и загорается."""

    def __init__(self, icon, name, under, on, slot):
        super().__init__(name, under, on, 100)
        self.icon, self.pulse, self.beat = icon, 0.0, None
        self.setMinimumSize(200, 58)
        self.setMaximumSize(16777215, 58)
        self.toggled.connect(slot)
        self.toggled.connect(self.knock)

    def knock(self, _):
        halt(self.beat)
        self.beat = animate(self, 1.0, 0.0, 420, self.shake, QEasingCurve.OutCubic)

    def shake(self, value):
        self.pulse = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        plate = QRectF(0, 12, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["ac"], .18 * self.t))
        p.drawRoundedRect(plate, 11, 11)
        p.save()
        p.translate(plate.center())
        p.rotate(math.sin(self.pulse * 9) * 16 * self.pulse)
        k = 1 + .22 * math.sin(self.pulse * math.pi)
        p.scale(k, k)
        art.sign(p, self.icon, QRectF(-8.5, -8.5, 17, 17), blend(T["mu"], T["ac"], self.t), 2)
        p.restore()
        room = self.width() - 46 - 62
        if self.note:
            text(p, QRectF(46, 9, room, 21), self.text(), 14, T["fg"], 600, align=LEFT, elide=True)
            text(p, QRectF(46, 30, room, 18), self.note, 12, T["mu"], 500, align=LEFT, elide=True)
        else:
            text(p, QRectF(46, 0, room, self.height()), self.text(), 14, T["fg"], 600, align=LEFT, elide=True)
        glass_switch(p, QRectF(self.width() - 50, 15, 48, 28), self.t, self.isEnabled(), self.hasFocus())


class Card(QWidget):
    """Плашка с заголовком: внутри стопкой то, чем управляют."""

    def __init__(self, title, *items):
        super().__init__()
        self.title = title
        self.rows = QVBoxLayout(self)
        self.rows.setContentsMargins(20, 48, 20, 14)
        self.rows.setSpacing(6)
        for item in items:
            self.rows.addWidget(item)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
        text(p, QRectF(20, 14, self.width() - 40, 26), self.title, 15, T["fg"], 700, align=LEFT)


class Show(QWidget):
    """Маленький экран: док с нынешними настройками живёт сам, мышь гуляет по нему."""

    def __init__(self, page):
        super().__init__()
        self.page, self.row, self.clock, self.aside = page, Row(), 0.0, 0.0
        self.setAccessibleName("Как выглядит док")
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def state(self):
        k = self.k()
        return {**self.page.dock.state, "size": self.page.dock.state["size"] * k, "gap": self.page.dock.state["gap"] * k}

    def k(self):
        return .52

    def upright(self):
        return self.page.dock.state["pos"] != "b"

    def live(self):
        if self.window().isMinimized():
            return
        dt = self.timer.interval() / 1000
        self.clock += 0 if reduced_motion() else dt
        items = [i for i in self.page.dock.state["items"] if i["k"] != "gap"][:7]
        keys = [i["id"] for i in items] or [f"demo{n}" for n in range(6)]
        self.row.put(keys)
        length = self.height() if self.upright() else self.width()
        wave = math.sin(self.clock * .9)
        inside = math.sin(self.clock * .33) > -.35
        self.row.step(dt, self.state(), length, length / 2 + wave * (self.row.end - self.row.start) * .5 if inside else None, True)
        wide = self.row.end - self.row.start + 14
        self.aside = (self.page.dock.state["along"] - 50) / 100 * max(0.0, length - wide - 20)
        self.update()

    def spot(self, along, depth, size, other=None):
        w, h, tall, pos = self.width(), self.height(), size if other is None else other, self.page.dock.state["pos"]
        along += self.aside
        return QRectF(along, h - depth - tall, size, tall) if pos == "b" else QRectF(depth if pos == "l" else w - depth - tall, along, tall, size)

    def paintEvent(self, _):
        p, state, row, page = painter(self), self.page.dock.state, self.row, self.page
        box = QRectF(self.rect())
        scene(p, box, page.clear_paper(), 22)
        path = QPainterPath()
        path.addRoundedRect(box, 22, 22)
        p.setClipPath(path)
        if not state["bar"] and state["pos"] == "b":
            p.fillRect(QRectF(0, box.height() - 13, box.width(), 13), QColor(20, 20, 24, 170))
        low = 3 + state["rise"] * self.k() + (13 if not state["bar"] and state["pos"] == "b" else 0)
        slab = self.spot(row.start - 7, low, row.end - row.start + 14, row.size + 14)
        r = min(slab.width(), slab.height()) * .34
        if state["style"] != "line":
            p.setPen(QPen(QColor(255, 255, 255, 90), 1) if state["style"] != "black" else Qt.NoPen)
            p.setBrush(QColor("#0B0B0C") if state["style"] == "black" else QColor(24, 22, 28, 130))
            p.drawRoundedRect(slab, r, r)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 200))
            p.drawRoundedRect(self.spot(row.start - 7, low - 4, row.end - row.start + 14, 2), 1, 1)
        table = {i["id"]: i for i in state["items"]}
        for n, key in enumerate(row.keys):
            cell = row.cells[key]
            if cell.at is None:
                continue
            place = self.spot(cell.at, low + 7 + cell.lift * self.k(), cell.size)
            if key in table:
                pix = page.album.get(table[key], state["mono"])
                if pix is not None:
                    p.drawPixmap(place, pix, QRectF(pix.rect()))
                    continue
            faces.tile(p, place.adjusted(1, 1, -1, -1), "#8A8A90" if state["mono"] else TILES[n % len(TILES)])
        page.album.work()


class Shelf(QWidget):
    """Программы и инструменты: нажал — встало в док, ещё раз — убралось."""
    toggled = Signal(object)
    HIGH, MIN = 50, 190

    def __init__(self, page):
        super().__init__()
        self.page, self.rows, self.hot = page, [], None
        self.setMouseTracking(True)
        self.setAccessibleName("Что поставить в док")

    def fill(self, rows):
        self.rows = rows
        self.fit()

    def columns(self):
        return max(2, self.width() // self.MIN)

    def fit(self):
        self.setFixedHeight(max(60, -(-len(self.rows) // self.columns()) * (self.HIGH + 6)))
        self.update()

    def resizeEvent(self, _):
        self.fit()

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * 6) / c
        return QRectF(n % c * (w + 6), n // c * (self.HIGH + 6), w, self.HIGH)

    def hit(self, at):
        return next((n for n in range(len(self.rows)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is not None:
            self.toggled.emit(self.rows[n])

    def paintEvent(self, event):
        p, seen = painter(self), QRectF(event.rect())
        if not self.rows:
            return text(p, QRectF(self.rect()), "Ничего не нашлось", 13, T["mu"], 500)
        drew = False
        for n, item in enumerate(self.rows):
            box = self.cell(n)
            if not box.intersects(seen):
                continue
            on = self.page.has(item)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["ac"], .16) if on else blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box, 16, 16)
            icon = QRectF(box.left() + 9, box.top() + 8, 34, 34)
            pix = self.page.album.get(item)
            if pix is not None:
                p.drawPixmap(icon, pix, QRectF(pix.rect()))
            else:
                p.setBrush(blend(cool(), T["fg"], .08))
                p.drawRoundedRect(icon, 9, 9)
                drew = True
            text(p, QRectF(icon.right() + 10, box.top(), box.width() - 86, box.height()), item["name"], 13, T["fg"], 600, align=LEFT, elide=True)
            art.sign(p, "ok" if on else "plus", QRectF(box.right() - 28, box.center().y() - 7.5, 15, 15), T["ac"] if on else T["mu"], 2.2)
        if drew:                                              # значки готовим по одному: список открывается сразу
            QTimer.singleShot(0, self, lambda: (self.page.album.work(), self.update()))


class DockPage(FullPage):
    key, title, empty = "dock", "Dock", ""
    want, least = (1180, 780), (960, 660)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.dock = service.shared(box.host)
        self.album = self.dock.bar.album if self.dock.bar else faces.Album()
        self.note, self.where, self.wall = "", "look", None
        self.tabs = voiceparts.Marked(TABS, "look", 112)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.turn)
        self.show_ = Show(self)
        self.show_.setParent(self)
        self.power = Line("eye", "Показывать Dock", "Встанет у края экрана", self.dock.state["on"], self.flip)
        self.power.setParent(self)
        self.place = Choice("pos", shelf.PLACES, self.dock.state["pos"])
        self.place.setParent(self)
        self.place.picked.connect(self.move_to)
        self.body_, self.area, self.library, self.find = None, None, None, None
        self.dock.changed.connect(self.sync)
        self.dock.said.connect(self.tell)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(350)
        self.settle.timeout.connect(self.dock.reserve)
        self.quiet = QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(lambda: self.tell(""))
        self.build()

    def clear_paper(self):
        if self.wall is None:
            from ..widget.desk import Paper
            self.wall = Paper()
        return self.wall.clear(self.screen() or QGuiApplication.primaryScreen())

    # --- страницы ---
    def switch(self, key, icon, name, under=""):
        return Line(icon, name, under, self.dock.state[key], lambda on, key=key: self.dock.set(**{key: on}))

    def slider(self, key, name, unit=""):
        low, high, _ = shelf.RANGE[key]
        return Fader(name, low, high, self.dock.state[key], lambda v: f"{v}{unit}", lambda v, key=key: self.slide(key, v))

    def slide(self, key, value):
        self.dock.state[key] = value
        if self.dock.bar is not None and key in ("size", "rise", "along"):
            self.dock.bar.restyle()
            self.settle.start()                              # место для окон меняем, когда ползунок остановился
        self.dock.keep()

    def along_words(self):
        return ("Отступ от края", "Выше или ниже") if self.dock.state["pos"] != "b" else ("Высота над краем", "Левее или правее")

    def where_along(self):
        low, high, _ = shelf.RANGE["along"]
        line = Fader(self.along_words()[1], low, high, self.dock.state["along"], lambda v: "По центру" if v == 50 else f"{v}%", lambda v: self.slide("along", v))
        line.home = 50
        return line

    def choice(self, key):
        item = Choice(key, shelf.CHOICE[key], self.dock.state[key])
        item.picked.connect(lambda value, key=key: self.dock.set(**{key: value}))
        return item

    def move_to(self, key):
        self.dock.set(pos=key)
        if self.where == "look":                             # слова у ползунков зависят от стороны
            for line in self.body_.findChildren(Fader):
                words = {"Отступ от края": 0, "Высота над краем": 0, "Выше или ниже": 1, "Левее или правее": 1}
                if line.title in words:
                    line.title = self.along_words()[words[line.title]]
                    line.setAccessibleName(line.title)
                    line.update()

    def pages(self):
        s = self.switch
        if self.where == "look":
            return [Card("Стиль", self.choice("style")), Card("Размер", self.slider("size", "Значки"), self.slider("gap", "Расстояние")),
                    Card("Положение", self.slider("rise", *self.along_words()[:1]), self.where_along()),
                    Card("Цвет", s("mono", "d:mono", "Одноцветные значки", "Все в один тон: спокойнее на ярких обоях"))]
        if self.where == "move":
            return [Card("Под мышью", self.choice("hover"), self.slider("power", "Сила", "%")), Card("Запуск программы", self.choice("launch")), Card("Что открыто", self.choice("mark"))]
        if self.where == "act":
            screen = [s("hide", "d:hide", "Прятать, пока не нужен", "Подведи мышь к краю, и он выедет"), s("room", "d:room", "Не пускать окна под док", "Развёрнутые окна останавливаются у его края"),
                      s("bar", "d:b", "Убрать панель задач Windows", "Вернётся, как только выключишь это или закроешь LOVI")]
            names = [x.name() for x in QGuiApplication.screens()]
            if len(names) > 1:
                screen.append(Flat("Перенести на другой экран", "pc", slot=self.next_screen, high=40))
            return [Card("Экран", *screen),
                    Card("Подсказки", s("prev", "d:win", "Окна при наведении", "Живые миниатюры: видно, что внутри, лишнее закрывается"), s("name", "d:text", "Названия"), s("badge", "bell", "Счётчики сообщений", "Берём число из заголовка окна, если программа его пишет")),
                    Card("Быстрее", s("keys", "key", "Alt и цифра", "Alt+1 открывает первый значок, Alt+2 второй"), s("file", "wand", "Действия для файлов", "Потяни файл к доку: над ним появится кнопка «Действия»"))]
        self.find = SmoothLine(self)
        self.find.setPlaceholderText("Найти программу или инструмент")
        self.find.typed.connect(lambda *_: self.search())
        self.find.setFixedHeight(44)
        base = cool().name()
        self.find.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 22px; padding: 0; font-size: 13.5px; }} QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.library = Shelf(self)
        self.library.toggled.connect(self.toggle)
        self.search()
        return [Card("Живые блоки", s("others", "d:win", "Открытые программы", "Те, что не закреплены, стоят рядом, пока работают"), s("media", "music", "Музыка", "Полоски прыгают под звук, щелчок ставит на паузу"),
                     s("down", "down", "Загрузки", "Последние файлы раскрываются веером"), s("clock", "clock", "Часы"), s("bin", "bin", "Корзина", "Видно, пустая ли она")),
                Card("Программы и инструменты", self.find, self.library, Flat("Файл или программа с диска", "dir", slot=self.browse_file, high=40))]

    def build(self):
        old, self.library, self.find = self.area, None, None
        self.body_ = QWidget()
        rows = QVBoxLayout(self.body_)
        rows.setContentsMargins(0, 0, 14, 10)
        rows.setSpacing(GAP)
        for card in self.pages():
            rows.addWidget(card)
        rows.addStretch()
        self.area = scroller(self.body_, self)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 34))
        if old is not None:
            old.hide()
            old.deleteLater()
        self.area.show()
        self.arrange()

    def turn(self, where):
        if where != self.where:
            voiceparts.melt(self, TOP + 104)
        self.where = where
        self.build()

    # --- разметка ---
    def arrange(self):
        if getattr(self, "area", None) is None:
            return
        place_header(self, TOP, SIDE)
        w, h, line = self.width(), self.height(), TOP + 56
        left = min(380, round((w - 2 * SIDE) * .36))
        top = line
        self.card_ = QRectF(SIDE, top, left, h - top - SIDE)
        inner = left - 40
        self.power.setGeometry(SIDE + 20, top + 12, inner, 58)
        low = h - SIDE - 18 - Choice.HIGH
        self.place.setGeometry(SIDE + 20, low, inner, Choice.HIGH)
        self.show_.setGeometry(SIDE + 14, top + 82, left - 28, max(80, low - 40 - top - 82))
        x = SIDE + left + GAP
        self.tabs.move(x + (w - SIDE - x - self.tabs.width()) // 2, line)
        self.area.setGeometry(x, line + 52, w - SIDE - x + 8, h - line - 52 - 14)

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, self.width() - 2 * SIDE - 70)
        if not hasattr(self, "card_"):
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.card_, 26, 26)
        text(p, QRectF(self.card_.left() + 20, self.place.y() - 30, 200, 22), "Где стоит", 13, T["mu"], 600, align=LEFT)

    def status(self):
        if self.note:
            return self.note
        if not win.WINDOWS:
            return "У Mac есть свой Dock, этот работает в Windows" if win.system.MAC else "Работает только в Windows"
        n = sum(i["k"] != "gap" for i in self.dock.state["items"])
        return "Перетащи на док программу, ярлык или файл: он там и останется" if not n else f"Закреплено: {n}. Убрать: вытащи значок из дока"

    def tell(self, words):
        self.note = words
        if words:
            self.quiet.start(5000)
        self.update()

    def flip(self, on):
        self.dock.set(on=on)
        self.album = self.dock.bar.album if self.dock.bar else faces.Album()

    def sync(self):
        if self.library is not None:
            self.library.update()
        self.place.value = self.dock.state["pos"]
        self.place.update()
        self.update()

    def next_screen(self):
        names = [s.name() for s in QGuiApplication.screens()]
        now = self.dock.state["screen"] if self.dock.state["screen"] in names else QGuiApplication.primaryScreen().name()
        self.dock.set(screen=names[(names.index(now) + 1) % len(names)])

    # --- состав ---
    def everything(self):
        """Инструменты LOVI и программы из «Пуска»."""
        if not hasattr(self, "all_"):
            from .. import toolbox
            hidden = (*toolbox.HIDDEN, *toolbox.INSIDE_PHOTO, *toolbox.SOON, "dock")
            tools = [{**shelf.one("tool", t[0], t[1]), "id": "t:" + t[0]} for t in toolbox.TOOLS if t[0] not in hidden]
            try:
                apps = [{**shelf.one("app", path, name, win.resolve(path) if path.lower().endswith(".lnk") else path), "id": f"m:{n}"} for n, (name, path) in enumerate(system.installed())]
            except OSError:
                apps = []
            self.all_ = apps + tools
        return self.all_

    def search(self):
        words = self.find.text().strip().lower() if self.find else ""
        rows = [i for i in self.everything() if words in i["name"].lower()]
        rows.sort(key=lambda i: not self.has(i))
        if self.library is not None:
            self.library.fill(rows)

    def twin(self, item):
        return next((i for i in self.dock.state["items"] if shelf.same(i, item)), None)

    def has(self, item):
        return self.twin(item) is not None

    def toggle(self, item):
        old = self.twin(item)
        if old:
            return self.dock.unpin(old["id"])
        if item["k"] == "tool":
            return self.dock.pin(shelf.one("tool", item["path"], item["name"]))
        self.dock.pin_paths([item["path"]])

    def browse_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Что закрепить", os.path.expanduser("~"))
        if path:
            self.dock.pin_paths([path])

    # --- общее ---
    def refresh(self):
        super().refresh()
        self.power.blockSignals(True)
        self.power.setChecked(self.dock.state["on"])
        self.power.t = float(self.dock.state["on"])
        self.power.blockSignals(False)
        self.sync()

    def retheme(self):
        super().retheme()
        self.build()

    def add(self, paths):
        self.dock.pin_paths(paths)

    def clear(self):
        pass

    def browse(self):
        self.browse_file()

    def loaded(self):
        return False

    def sizeHint(self):
        return QSize(*self.want)
