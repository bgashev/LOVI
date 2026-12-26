"""Ход и итог сжатия в стиле эталона: крупное число, строки файлов, капсула действий."""
import time

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .converter import clock, files, weight
from .cutoutparts import Go, Key, Soft, face
from .disk import parts as _glyphs  # регистрирует значки видов файлов
from .voiceparts import badge, fill, flat
from .widgets import corner, T, window_shape

assert _glyphs.NEW
GLYPH = {"pdf": "d_docs", "img": "photo", "vid": "d_video", "aud": "d_audio"}
ROW, GAP, TOP = 64, 8, 52


def text(p, box, value, size=12, color=None, weight=600, display=False, align=Qt.AlignCenter,
         elide=False):
    p.setFont(face(size, weight))
    p.setPen(QColor(color or T["fg"]))
    if elide:
        value = p.fontMetrics().elidedText(value, Qt.ElideRight, int(box.width()))
    p.drawText(QRectF(box), align, value)


def tint(color, alpha):
    c = QColor(color)
    c.setAlphaF(alpha)
    return c


class RunStage(QWidget):
    """Совместим с прежним PressStage: start, units, work_done, reset, кнопки итога."""

    def __init__(self, parent):
        super().__init__(parent)
        self.units, self.shown, self.scroll = [], [], 0.0
        self.where, self.failed, self.on_open = "", "Не сжалось", lambda unit: None
        self.began = self.took = 0.0
        self.finished, self.hover = False, -1
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.cancel_btn = Soft("reset", "Отменить", self)
        self.open_btn = Key("eye", "Открыть", self, (44, 44), 19)
        self.folder_btn = Key("folder", "Показать в папке", self, (44, 44), 19)
        self.phone_btn = Key("phone", "На телефон", self, (44, 44), 19)
        self.again_btn = Soft("reset", "Ещё раз", self)
        self.new_btn = Go()
        self.new_btn.setParent(self)
        self.new_btn.set_state("ready", "Новые файлы")
        self.new_btn.glyph = "plus"
        self.row = []
        self.reset()
        self.hide()

    # --- ход ---
    def start(self, units, where):
        self.reset()
        self.units, self.where = units, where
        self.shown = [0.0] * len(units)
        self.began = time.monotonic()
        self.timer.start(16)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.show()
        self.show()
        self.layout()

    def reset(self):
        self.timer.stop()
        self.units, self.shown, self.scroll, self.finished, self.hover = [], [], 0.0, False, -1
        for item in (self.cancel_btn, self.open_btn, self.folder_btn, self.phone_btn,
                     self.again_btn, self.new_btn):
            item.hide()

    def work_done(self):
        self.took = time.monotonic() - self.began
        self.finished = True
        good = any(u.state == "done" for u in self.units)
        self.cancel_btn.hide()
        for item in (self.open_btn, self.folder_btn, self.phone_btn):
            item.setVisible(good)
        self.again_btn.show()
        self.new_btn.show()
        self.layout()
        self.update()

    def step(self):
        for i, unit in enumerate(self.units):
            goal = 1.0 if unit.state in ("done", "fail") else unit.progress
            self.shown[i] += (goal - self.shown[i]) * .13
        self.update()

    def recolor(self):
        self.update()

    # --- числа ---
    def now(self, index):
        unit = self.units[index]
        if unit.state == "done":
            return unit.new_size or unit.size
        return unit.size - (unit.size - unit.guess) * self.shown[index]

    def saved(self):
        return sum(max(u.size - self.now(i), 0) for i, u in enumerate(self.units)
                   if u.state != "fail" and (u.state == "done" or u.progress > 0))

    # --- раскладка ---
    def column(self):
        wide = min(self.width() - 48, 660)
        return (self.width() - wide) / 2, wide

    def area(self):
        x, wide = self.column()
        return QRectF(x, TOP + 168, wide, self.height() - TOP - 168 - 92)

    def layout(self):
        x, wide = self.column()
        y = self.height() - 13 - 52 - 14
        if not self.finished:
            self.cancel_btn.setGeometry(int(self.width() / 2 - 80), y, 160, 40)
            return
        keys = (self.open_btn, self.folder_btn, self.phone_btn)
        shown = [k for k in keys if not k.isHidden()]
        dock = 4 + 48 * len(shown)
        for n, k in enumerate(shown):
            k.move(int(x + 4 + n * 48), y - 6)
        self.again_btn.setGeometry(int(x + dock + 10), y, 110, 40)
        self.new_btn.setGeometry(int(x + dock + 130), y - 6, int(wide - dock - 130), 52)

    def resizeEvent(self, _):
        self.layout()

    # --- мышь ---
    def at(self, point):
        area = self.area()
        if not area.contains(point):
            return -1
        index = int((point.y() - area.top() + self.scroll) // (ROW + GAP))
        return index if 0 <= index < len(self.units) else -1

    def mouseMoveEvent(self, event):
        index = self.at(event.position())
        if index != self.hover:
            self.hover = index
            can = index >= 0 and self.finished and self.units[index].state == "done"
            self.setCursor(Qt.PointingHandCursor if can else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        index = self.at(event.position())
        if event.button() == Qt.LeftButton and index >= 0 and self.finished \
                and self.units[index].state == "done":
            self.on_open(self.units[index])

    def wheelEvent(self, event):
        if self.coast is None:
            from .coast import Coast
            self.coast = Coast(self, lambda: self.scroll, self.slide_to, lambda: (0, max(0, len(self.units) * (ROW + GAP) - GAP - self.area().height())))
        self.coast.wheel(event, 96)

    coast = None

    def slide_to(self, value):
        self.scroll = value
        self.update()

    # --- рисунок ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.fillPath(window_shape(self.rect(), corner(self)),
                   QColor(T["bg"]))
        if not self.units:
            return
        x, wide = self.column()
        ready = [u for u in self.units if u.state == "done"]
        saved = self.saved()
        count = sum(u.state in ("done", "fail") for u in self.units)
        top = TOP
        if self.finished and not ready:
            title, big = self.failed, "—"
        elif self.finished:
            title, big = "Готово", "−" + weight(max(saved, 0)) if saved > 0 else "0 КБ"
        else:
            title, big = f"Сжимаю · {count} из {len(self.units)}", "−" + weight(max(saved, 1))
        text(p, QRectF(0, top, self.width(), 18), title.upper(), 11, T["mu"], 700)
        text(p, QRectF(0, top + 22, self.width(), 76), big, 56, T["ok" if self.finished and ready else "fg"],
             700, True)
        was = sum(u.size for u in self.units if u.state == "done")
        now = sum(u.new_size for u in ready)
        if self.finished:
            line = f"{files(len(ready))} · {weight(was)} → {weight(now)} · за {clock(self.took or 1)}" \
                if ready else "Оригиналы не тронуты"
        else:
            line = f"прошло {clock(time.monotonic() - self.began)}"
        text(p, QRectF(0, top + 102, self.width(), 18), line, 12, T["mu"], 500)
        if self.finished and ready:
            text(p, QRectF(0, top + 124, self.width(), 18), self.where + " · оригиналы не тронуты", 11,
                 T["mu"], 400)
        if self.finished:
            n = sum(not k.isHidden() for k in (self.open_btn, self.folder_btn, self.phone_btn))
            if n:
                p.setPen(Qt.NoPen)
                p.setBrush(fill())
                p.drawRoundedRect(QRectF(x, self.height() - 13 - 52 - 14 - 10, 4 + 48 * n, 52), 26, 26)
        area = self.area()
        p.save()
        p.setClipRect(area.adjusted(-6, -4, 6, 4))
        for i, unit in enumerate(self.units):
            y = area.top() + i * (ROW + GAP) - self.scroll
            if y + ROW < area.top() - 4 or y > area.bottom() + 4:
                continue
            self.paint_row(p, QRectF(x, y, wide, ROW), i, unit)
        p.restore()

    def paint_row(self, p, box, i, unit):
        done, fail = unit.state == "done", unit.state == "fail"
        flat(p, box.adjusted(.5, .5, -.5, -.5), 22)
        if fail:
            p.setPen(QPen(QColor(T["bad"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 22, 22)
        elif i == self.hover and self.finished and done:
            p.setPen(QPen(QColor(T["ac"]), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 22, 22)
        p.drawImage(QRectF(box.left() + 8, box.top() + 6, 52, 52), badge("cut:" + GLYPH.get(unit.kind, "d_more")))
        room = box.width() - 76 - 150
        text(p, QRectF(box.left() + 70, box.top() + 11, room, 20), unit.name, 14, T["fg"], 600,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        side = QRectF(box.right() - 156, box.top() + 8, 142, 24)
        if fail:
            text(p, QRectF(box.left() + 70, box.top() + 33, box.width() - 90, 18),
                 unit.error or "не сжалось", 11, T["bad"], 500, align=Qt.AlignLeft | Qt.AlignVCenter,
                 elide=True)
            return
        if done:
            percent = round((1 - (unit.new_size or unit.size) / unit.size) * 100)
            text(p, QRectF(box.left() + 70, box.top() + 33, room, 18),
                 f"было {weight(unit.size)}" + (f" · {unit.detail}" if unit.detail else ""), 11,
                 T["mu"], 400, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, side, weight(unit.new_size or unit.size), 17, T["fg"], 700, True,
                 align=Qt.AlignRight | Qt.AlignVCenter)
            if percent > 0:
                chip = QRectF(box.right() - 66, box.top() + 35, 52, 20)
                p.setPen(Qt.NoPen)
                p.setBrush(tint(T["ok"], .18))
                p.drawRoundedRect(chip, 10, 10)
                text(p, chip, f"−{percent}%", 11, T["ok"], 700)
            return
        if unit.state == "wait":
            text(p, QRectF(box.left() + 70, box.top() + 33, room, 18), "в очереди", 11, T["mu"], 400,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
            return
        bar = QRectF(box.left() + 70, box.bottom() - 17, box.width() - 90, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(bar, 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(6, bar.width() * self.shown[i]), 6), 3, 3)
        text(p, side, "≈ " + weight(self.now(i)), 15, T["fg"], 700, True, align=Qt.AlignRight | Qt.AlignVCenter)
