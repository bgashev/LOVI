"""Вкладка «Эффекты»: список справа, выбранный эффект раскрывается под своей строкой."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from ..parts import font
from ..screenrec.tiles import icon
from ..toolparts import painter
from ..viewers.stage import Fader
from ..widgets import T, reduced_motion
from . import effects

ROOM = 262      # ширина, в которую укладываются плашки внутри вкладки


class Row(QAbstractButton):
    """Значок, название и то, что сейчас включено."""

    def __init__(self, mark, title):
        super().__init__()
        self.mark, self.title, self.value, self.open, self.on = mark, title, "", False, False
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(title)

    def show_state(self, value, on, open_):
        self.value, self.on, self.open = value, on, open_
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, 1.5, -.5, -1.5)
        if self.underMouse() or self.open or self.hasFocus():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 12, 12)
        ink = T["ac"] if self.on or self.open else T["fg"]
        icon(p, self.mark, QRectF(0, 0, 40, self.height()).center(), ink, 19)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13, 700))
        p.drawText(box.adjusted(40, 0, -90, 0), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setPen(QColor(T["ac"] if self.on else T["mu"]))
        p.setFont(font(12, 600))
        p.drawText(box.adjusted(130, 0, -12, 0), Qt.AlignRight | Qt.AlignVCenter, self.value)


class Chip(QAbstractButton):
    def __init__(self, key, words):
        super().__init__()
        self.key, self.on = key, False
        self.setText(words)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(words)
        self.setFixedSize(QFontMetrics(font(12, 700)).horizontalAdvance(words) + 24, 30)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"] if self.on else T["line"] if self.underMouse() else T["soft"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setPen(QColor(T["bg"] if self.on else T["fg"]))
        p.setFont(font(12, 700))
        p.drawText(box, Qt.AlignCenter, self.text())


class Chips(QWidget):
    """Варианты в несколько рядов: каждая плашка по своему слову."""
    picked = Signal(str)

    def __init__(self, options):
        super().__init__()
        self.items = []
        x = y = 0
        for key, words in options:
            chip = Chip(key, words)
            chip.setParent(self)
            if x and x + chip.width() > ROOM:
                x, y = 0, y + 34
            chip.move(x, y)
            x += chip.width() + 4
            chip.clicked.connect(lambda _=False, key=key: self.picked.emit(key))
            self.items.append(chip)
        self.setFixedHeight(y + 30)

    def select(self, key):
        for chip in self.items:
            chip.on = chip.key == key
            chip.update()


class Reset(QAbstractButton):
    """Кнопка по ширине значка и слова."""

    def __init__(self, mark, words):
        super().__init__()
        self.mark = mark
        self.setText(words)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(words)
        self.setFixedSize(QFontMetrics(font(12, 700)).horizontalAdvance(words) + 44, 30)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"] if self.underMouse() or self.isDown() else T["soft"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        icon(p, self.mark, QRectF(8, 0, 18, self.height()).center(), T["ac"] if self.isDown() else T["fg"], 16)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12, 700))
        p.drawText(box.adjusted(30, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class Panel(QWidget):
    """page отдаёт fx и принимает set_fx, reset_fx, before_fx."""

    def __init__(self, page):
        super().__init__()
        self.page, self.opened = page, None
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.before = Reset("eye", "До")
        self.before.setToolTip("Держи, чтобы увидеть без эффектов")
        self.before.pressed.connect(lambda: page.before_fx(True))
        self.before.released.connect(lambda: page.before_fx(False))
        self.clear = Reset("refresh", "Сбросить")
        self.clear.clicked.connect(lambda _=False: page.reset_fx())
        head.addWidget(self.before)
        head.addWidget(self.clear)
        head.addStretch()
        column.addLayout(head)
        column.addSpacing(6)
        self.rows, self.bodies, self.chips, self.faders, self.moves = {}, {}, {}, {}, {}
        self.section(column, "skin", "skin", "Кожа", self.fader("skin", "Сглаживание"))
        self.section(column, "young", "spark", "Помоложе", self.fader("young", "Сила"))
        self.section(column, "back", "backdrop", "Фон", self.choice("back", effects.BACKS),
                     self.fader("blur", "Размытие"))
        self.section(column, "color", "palette", "Цвет", self.choice("color", effects.COLORS),
                     self.fader("tint", "Сила"))
        self.section(column, "light", "sun", "Свет", self.fader("light", "Подсветка лица"))
        self.section(column, "follow", "follow", "За лицом",
                     self.choice("follow", (("off", "Выкл"), ("on", "Кадр идёт за мной"))))
        self.section(column, "mask", "mask", "Маски", self.choice("mask", effects.MASKS))
        column.addStretch()

    def fader(self, name, title):
        item = Fader(title, 0, 100, self.page.fx[name], lambda v: f"{v}%", lambda v: self.page.set_fx(name, v))
        self.faders[name] = item
        return item

    def choice(self, name, options):
        item = Chips(options)
        item.picked.connect(lambda key: self.page.set_fx(name, key == "on" if name == "follow" else key))
        self.chips[name] = item
        return item

    def section(self, column, key, mark, title, *parts):
        row = Row(mark, title)
        row.clicked.connect(lambda _=False: self.toggle(key))
        column.addWidget(row)
        body = QWidget()
        inside = QVBoxLayout(body)
        inside.setContentsMargins(4, 4, 4, 8)
        inside.setSpacing(6)
        for part in parts:
            inside.addWidget(part)
        body.setMaximumHeight(0)
        body.hide()
        column.addWidget(body)
        self.rows[key], self.bodies[key] = row, body

    def toggle(self, key):
        last, self.opened = self.opened, None if self.opened == key else key
        for name in (last, key):
            if name:
                self.slide(name, name == self.opened)
        self.sync()

    def slide(self, key, open_):
        body = self.bodies[key]
        old = self.moves.pop(key, None)
        if old:
            old.stop()
        full = body.layout().sizeHint().height()
        if open_:
            body.show()

        def done():
            body.setMaximumHeight(16777215 if open_ else 0)
            body.setVisible(open_)

        if reduced_motion() or not self.isVisible():
            return done()
        move = QVariantAnimation(self)
        move.setDuration(200)
        move.setEasingCurve(QEasingCurve.OutCubic)
        move.setStartValue(body.height() if body.maximumHeight() else 0)
        move.setEndValue(full if open_ else 0)
        move.valueChanged.connect(body.setMaximumHeight)
        move.finished.connect(done)
        self.moves[key] = move
        move.start()

    def sync(self):
        fx = self.page.fx
        pct = lambda v: f"{v}%" if v else "выкл"  # noqa: E731
        states = {"skin": (pct(fx["skin"]), fx["skin"] > 0), "young": (pct(fx["young"]), fx["young"] > 0),
                  "back": (dict(effects.BACKS)[fx["back"]], fx["back"] != "none"),
                  "color": (dict(effects.COLORS)[fx["color"]], fx["color"] != "asis"),
                  "light": (pct(fx["light"]), fx["light"] > 0),
                  "follow": ("вкл" if fx["follow"] else "выкл", fx["follow"]),
                  "mask": (dict(effects.MASKS)[fx["mask"]], fx["mask"] != "none")}
        for key, (value, on) in states.items():
            self.rows[key].show_state(value, on, key == self.opened)
        for name, item in self.chips.items():
            item.select(("on" if fx[name] else "off") if name == "follow" else fx[name])
        for name, item in self.faders.items():
            if item.now != fx[name]:
                item.now = fx[name]
                item.update()
        # сила нужна только там, где есть что усиливать; у открытой части высота тут же подстраивается
        for name, shown in (("blur", fx["back"] == "blur"), ("tint", fx["color"] != "asis")):
            self.faders[name].setVisible(shown)
