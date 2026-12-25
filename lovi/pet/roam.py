"""Персонаж на столе: маленькое прозрачное окошко, которое ходит вместе с ним."""
import math
import os
import threading
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from .. import pace
from ..hotkey import art
from ..studio import menu
from . import body, looks, mind, own, signs, things  # noqa: F401  own добавляет своих

SIZE = 1.25                     # точек экрана в единице рисунка
BUSY = ("walk", "air", "push", "crouch", "held", "squish", "poof", "pop")


def index(key):
    return next((n for n, h in enumerate(body.HEROES) if h.key == key), 0)


class Roam(QWidget):
    found = Signal(list)

    def __init__(self, desk):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        for flag in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(flag)
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("Персонаж на рабочем столе")
        self.setFixedSize(round(looks.WIDE * SIZE), round(looks.HIGH * SIZE))
        self.desk, self.state = desk, desk.state["pet"]
        self.mind = mind.Mind(index(self.state["who"]), self.state["mood"])
        self.boxes, self.asking, self.asked, self.checked = [], False, -99.0, 0.0
        self.held, self.trail, self.covered, self.leaving, self.slack = None, [], False, False, QPointF()
        self.clock, self.last, self.point = 0.0, time.monotonic(), QCursor.pos()
        self.found.connect(self.placed)
        self.area = QGuiApplication.primaryScreen()
        self.look_around()
        m = self.mind
        m.x, m.y = m.right - (m.right - m.left) * .35, m.floor.y
        m.on, m.sq, m.sv = m.floor, .5, 9.0
        m.puff()
        m.go("pop", .35)
        self.timer = QTimer(self)
        pace.tune(self.timer)
        self.quick = self.timer.interval()
        self.timer.timeout.connect(self.tick)
        self.follow()
        self.timer.start()

    # --- стол ---
    def units(self, x, y):
        return x / SIZE, y / SIZE

    def look_around(self):
        """Собрать мир: пол, виджеты, значки. Дёшево, зовём на каждом шаге."""
        screens = QGuiApplication.screens()
        if self.area not in screens:
            self.area = QGuiApplication.primaryScreen()
        room, whole = self.area.availableGeometry(), self.area.geometry()
        walls = []
        for ident, tile in self.desk.tiles.items():
            box = tile.geometry()
            if tile.isVisible() and whole.intersects(box):
                walls.append(mind.Stand("wall", *self.units(box.x(), box.y()), *self.units(box.width(), box.height()), tile.title(), ident))
        icons = [mind.Stand("icon", *self.units(x, y), *self.units(w, h), "", key) for key, (x, y, w, h) in self.boxes
                 if whole.contains(QPoint(round(x + w / 2), round(y + h / 2))) and not any(s.x < (x + w / 2) / SIZE < s.x + s.w and s.y < (y + h / 2) / SIZE < s.y + s.h for s in walls)]
        self.mind.world(room.left() / SIZE, room.top() / SIZE, (room.right() + 1) / SIZE, (room.bottom() + 1) / SIZE, icons, walls)

    def ask_icons(self, now):
        """Значки читаем в стороне: Проводник может задуматься."""
        if self.asking or now - self.asked < (2.5 if things.WINDOWS else 15) or not self.state["folders"]:
            return
        self.asking, self.asked = True, now

        def work():
            boxes = things.icons()
            try:
                self.found.emit(boxes)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def placed(self, boxes):
        self.asking = False
        self.boxes = [(n, self.logical(*box)) for n, box in enumerate(boxes)] if self.state["folders"] else []

    @staticmethod
    def logical(x, y, w, h):
        """Точки экрана Windows → точки Qt: у каждого монитора свой масштаб."""
        if not things.WINDOWS:
            return x, y, w, h
        for screen in QGuiApplication.screens():
            box, k = screen.geometry(), screen.devicePixelRatio()
            if box.x() <= x < box.x() + box.width() * k and box.y() <= y < box.y() + box.height() * k:
                return box.x() + (x - box.x()) / k, box.y() + (y - box.y()) / k, w / k, h / k
        return x, y, w, h

    # --- ход времени ---
    def tick(self):
        now = time.monotonic()
        d, self.last = min(.05, now - self.last), now
        m = self.mind
        if now - self.checked > .5:
            self.checked = now
            self.covered = self.held is None and self.is_covered()
            self.ask_icons(now)
        self.look_around()
        if self.held is None:
            point = QCursor.pos()
            gone, self.point = point - self.point, point
            m.mouse = self.units(point.x(), point.y())
            m.rush = max(m.rush, math.hypot(gone.x(), gone.y()) / SIZE)
        self.clock += d
        was = m.st
        m.step(d)
        if self.leaving and not m.puffs:
            self.timer.stop()
            self.hide()
            return self.deleteLater()
        wait = 120 if self.covered else self.quick if m.st in BUSY or m.puffs or m.par or was != m.st else 66 if m.st == "sleep" else 2 * self.quick
        if self.timer.interval() != wait:
            self.timer.setInterval(wait)
        if not self.covered:
            self.follow()
            self.update()

    def is_covered(self):
        """Над ним чужое окно: рисовать незачем. Живёт дальше, но почти ничего не тратит."""
        if things.MAC:
            handle = self.windowHandle()
            return bool(handle and self.isVisible() and not handle.isExposed())
        k, box = self.area.devicePixelRatio(), self.area.geometry()
        x, y = self.mind.x * SIZE, (self.mind.y - 18) * SIZE
        return things.hidden(box.x() + (x - box.x()) * k, box.y() + (y - box.y()) * k, os.getpid())

    def follow(self):
        """Окошко едет за персонажем, дробный остаток уходит в рисунок: так ход плавный."""
        x, y = (self.mind.x - looks.FOOT_X) * SIZE, (self.mind.y - looks.FOOT_Y) * SIZE
        to = QPoint(math.floor(x), math.floor(y))
        self.slack = QPointF(x - to.x(), y - to.y())
        if to != self.pos():
            self.move(to)

    # --- мышь ---
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.leaving:
            return
        at = event.globalPosition()
        self.held, self.trail = QPointF(self.mind.x * SIZE - at.x(), self.mind.y * SIZE - at.y()), [(time.monotonic(), at)]
        self.mind.grab()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.held is None:
            return
        at, m = event.globalPosition(), self.mind
        self.area = QGuiApplication.screenAt(at.toPoint()) or self.area
        self.trail = [*self.trail[-6:], (time.monotonic(), at)]
        self.look_around()
        m.x = body.clamp((at.x() + self.held.x()) / SIZE, m.left + 18, m.right - 18)
        m.y = body.clamp((at.y() + self.held.y()) / SIZE, m.top + 50, m.floor.y)

    def mouseReleaseEvent(self, event):
        if self.held is None:
            return
        self.held = None
        self.setCursor(Qt.OpenHandCursor)
        now, at = time.monotonic(), event.globalPosition()
        past = next(((t, p) for t, p in self.trail if now - t < .12), None)
        span = max(.016, now - past[0]) if past else 1
        speed = (at - past[1]) / span / SIZE if past else QPointF()
        self.mind.throw(speed.x(), speed.y())
        self.point, self.mind.rush = QCursor.pos(), 0.0

    def contextMenuEvent(self, event):
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        step = lambda table, now: table[(table.index(now) + 1) % len(table)]
        rows = [("Другой персонаж", lambda: self.desk.pet_set(who=step([h.key for h in body.HEROES], self.state["who"])), sign("tab:pet")),
                ("Другой стиль", lambda: self.desk.pet_set(look=step([k for k, _ in looks.LOOKS], self.state["look"])), sign("look:" + self.state["look"])),
                ("Пусть поспит", self.mind.nap, sign("moon")),
                ("Настроить", self.desk.pet_open, sign("gear")),
                *([("Изменить", lambda: self.desk.pet_open(self.state["who"]), sign("edit"))] if self.state["who"].startswith("own-") else []),
                ("Спрятать", lambda: self.desk.pet_set(on=False), sign("x"))]
        if things.MAC:                                                 # Finder спросит разрешение, поэтому включают сами
            on = self.state["folders"]
            rows.insert(3, ("Не замечать значки" if on else "Ходить по значкам", lambda: self.desk.pet_set(folders=not on), sign("grid")))
        self.menu = menu(self, rows)
        self.menu.popup(event.globalPos())

    # --- перемены ---
    def refresh(self):
        """Поменяли героя, стиль или характер."""
        who = index(self.state["who"])
        if who != self.mind.hero:
            self.mind.hero, self.mind.sq, self.mind.sv = who, .6, 8.0
            self.mind.puff()
            if self.mind.st.startswith("own"):
                self.mind.go("idle", .3)
        self.mind.mood = self.state["mood"]
        if not self.state["folders"]:
            self.boxes = []
        self.update()

    def farewell(self):
        """Спрятали: хлопок, и нет его."""
        if not self.leaving:
            self.leaving = True
            self.mind.puff()
            self.mind.go("poof", .2)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(looks.SMOOTH)
        m = self.mind
        p.translate(self.slack)
        p.scale(SIZE, SIZE)
        p.translate(looks.FOOT_X, looks.FOOT_Y)
        if m.on is not None and m.st not in ("poof", "squish"):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 70))
            p.drawEllipse(QPointF(0, 1), 17, 3.4)
        p.save()
        looks.draw(p, m.hero, m.pose(), self.clock, self.state["look"], SIZE * self.devicePixelRatioF())
        p.restore()
        p.setPen(Qt.NoPen)
        for x, y, _, _, t, r in m.puffs:
            p.setBrush(QColor(255, 244, 230, round(255 * max(0.0, 1 - t / .6))))
            if self.state["look"] == "pixel":
                side = max(1, round(r * (1 - t) * .8)) * looks.GRAIN
                p.drawRect(QRectF(x - m.x, y - m.y, side, side))
            else:
                p.drawEllipse(QPointF(x - m.x, y - m.y), r * (1 + 1.5 * t), r * (1 + 1.5 * t))
