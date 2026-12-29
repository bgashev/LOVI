"""Персонаж на столе: маленькое прозрачное окошко, которое ходит вместе с ним."""
import math
import os
import threading
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from .. import pace, quiet
from ..hotkey import art
from ..studio import menu
from . import access, body, builds, faces, looks, mind, own, props, scenes, signs, things  # noqa: F401  own добавляет своих

SIZE = 1.25                     # точек экрана в единице рисунка, если размер обычный
BUSY = ("walk", "slide", "air", "push", "crouch", "held", "squish", "poof", "pop", "scene")


def index(key):
    return next((n for n, h in enumerate(body.HEROES) if h.key == key), 0)


class Roam(QWidget):
    found = Signal(object)
    weighed = Signal(object, object)

    def __init__(self, desk):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        for flag in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(flag)
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("Персонаж на рабочем столе")
        self.desk, self.state = desk, desk.state["pet"]
        self.k = SIZE * looks.SIZES[self.state["size"]]             # точек экрана в единице рисунка
        self.setFixedSize(round(looks.WIDE * self.k), round(looks.HIGH * self.k))
        self.mind = mind.Mind(index(self.state["who"]), self.state["mood"])
        self.mind.ask, self.box, self.ghostly = self.look_up, QRectF(), False
        self.down, self.grip, self.known = False, None, None
        self.measure()
        self.boxes, self.asking, self.asked, self.checked = [], False, -99.0, 0.0
        self.held, self.trail, self.covered, self.leaving, self.slack = None, [], False, False, QPointF()
        self.paused, self.put_away = "", False        # пауза: "here", "away" (программа на весь экран) или "idle"
        self.card, self.refused = None, False         # Mac: вопрос о значках и был ли уже отказ системы
        self.clock, self.last, self.point = 0.0, time.monotonic(), QCursor.pos()
        self.found.connect(self.placed)
        self.weighed.connect(self.learn)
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
        return x / self.k, y / self.k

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
        dock = getattr(getattr(self.desk, "host", None), "dock", None)
        slab = dock.bar.footprint() if dock is not None and dock.bar is not None else None
        if slab is not None and whole.intersects(slab.toAlignedRect()):     # док — такая же преграда, как виджет: обойти нельзя, залезть можно
            low = room.bottom() + 1 if dock.state["pos"] == "b" else slab.bottom()
            walls.append(mind.Stand("wall", *self.units(slab.x(), slab.y()), *self.units(slab.width(), max(slab.height(), low - slab.y())), "Dock", "dock"))
        icons = [mind.Stand("icon", *self.units(x, y), *self.units(w, h), "", key) for key, (x, y, w, h) in self.boxes
                 if whole.contains(QPoint(round(x + w / 2), round(y + h / 2))) and not any(s.x < (x + w / 2) / self.k < s.x + s.w and s.y < (y + h / 2) / self.k < s.y + s.h for s in walls)]
        self.mind.world(room.left() / self.k, room.top() / self.k, (room.right() + 1) / self.k, (room.bottom() + 1) / self.k, icons, walls)

    def ask_icons(self, now):
        """Значки читаем в стороне: Проводник может задуматься."""
        if self.asking or now - self.asked < (2.5 if things.WINDOWS else 6) or not self.state["folders"]:
            return
        if things.MAC and not self.state["finder"]:                     # сначала объясняем, потом спросит macOS
            self.asked = now
            return self.explain("ask")
        self.asking, self.asked = True, now

        def work():
            boxes = things.icons()
            try:
                self.found.emit(boxes)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def placed(self, boxes):
        """Свежие места значков. Кто стоял на месте, сохраняет ключ; лишний, которого не было, — новый файл."""
        self.asking = False
        if not self.state["folders"]:
            self.boxes, self.known = [], None
            return
        if boxes is None:                                               # система не пустила: говорим один раз
            self.boxes, self.known = [], None
            if not self.refused:
                self.refused = True
                self.explain("denied")
            return
        spots = [self.logical(*box) for box in boxes]
        old, keys = dict(self.boxes), [None] * len(spots)
        for n, spot in enumerate(spots):
            keys[n] = next((k for k, was in old.items() if abs(was[0] - spot[0]) + abs(was[1] - spot[1]) < 3), None)
            old.pop(keys[n], None)
        fresh, gone = [n for n, k in enumerate(keys) if k is None], list(old)
        for n in fresh:                                                 # переложили, а не добавили
            keys[n] = gone.pop(0) if gone else self.serial()
        self.boxes = list(zip(keys, spots))
        more = self.known is not None and len(spots) - self.known
        self.known = len(spots) if spots else self.known                # Проводник промолчал — это не пустой стол
        if more and 0 < more <= 3 and fresh and not self.covered and self.held is None:
            self.look_around()
            new = next((s for s in self.mind.icons if s.key == keys[fresh[-1]]), None)
            if new is not None:
                self.mind.notice(new)

    def explain(self, kind):
        """Mac: карточка «нужно разрешение» с тем, что делать."""
        if self.card is not None and self.card.isVisible():
            return
        quit_ = lambda: self.desk.pet_set(folders=False, finder=True)
        if kind == "ask":
            def agree():
                self.desk.pet_set(finder=True)
                self.asked = -99.0
        else:
            agree = lambda: QDesktopServices.openUrl(QUrl(access.SETTINGS))
        self.card = access.Card(kind, agree, quit_)
        self.card.open()

    def serial(self):
        self.last_key = getattr(self, "last_key", 0) + 1
        return f"i{self.last_key}"

    # --- сценки ---
    def measure(self):
        self.mind.tall, self.mind.half = props.size(self.mind.hero)

    def look_up(self, to):
        """Идёт поднимать файл: узнаём только размер и вырезаем картинку значка со стола."""
        row = next((n for n, (k, _) in enumerate(self.boxes) if k == to.key), None)
        if row is None:
            return
        self.mind.facts[to.key] = {"size": None, "shot": self.picture(to)}
        count, key = len(self.boxes), to.key

        def work():
            size = things.size_of(row, count)
            try:
                self.weighed.emit(key, size)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def learn(self, key, size):
        if key in self.mind.facts:
            self.mind.facts[key]["size"] = size

    def picture(self, to):
        """(значок, обои под ним) или None. На Mac не снимаем: система спросила бы про запись экрана."""
        m = self.mind
        if not things.WINDOWS or abs(m.x - to.x - to.w / 2) < to.w and -30 < m.y - to.y < to.h + 70:
            return None
        try:
            whole, box = self.area.geometry(), QRectF(to.x * self.k, to.y * self.k, to.w * self.k, to.h * self.k).toAlignedRect()
            k = self.area.devicePixelRatio()
            for at in (box.topLeft(), box.bottomRight(), box.center()):
                if things.hidden(whole.x() + (at.x() - whole.x()) * k, whole.y() + (at.y() - whole.y()) * k, os.getpid()):
                    return None
            paper = self.desk.paper.clear(self.area)
            if paper is None:
                return None
            shot = self.area.grabWindow(0, box.x() - whole.x(), box.y() - whole.y(), box.width(), box.height()).toImage()
            q = paper.width() / whole.width()
            part = QRectF((box.x() - whole.x()) * q, (box.y() - whole.y()) * q, box.width() * q, box.height() * q).toAlignedRect()
            return things.cut(shot, paper.copy(part))
        except Exception:
            return None

    def watch_hand(self):
        """Человек взял значок и потащил: персонажу есть за что уцепиться. Сам файл не трогаем."""
        m, down = self.mind, bool(self.boxes) and self.held is None and things.pressed()
        at = QPointF(QCursor.pos())
        if down and not self.down:
            box = next((b for _, b in self.boxes if QRectF(*b).contains(at)), None)
            ours = any(t.isVisible() and t.geometry().contains(at.toPoint()) for t in self.desk.tiles.values())
            self.grip = at if box and not ours and not self.covered and not self.buried() else None
        elif not down:
            if self.grip is not None and things.MAC:                    # отпустили значок: перечитать места сразу
                self.asked = -99.0
            self.grip = None
        self.down = down
        if self.grip is None:
            m.drag = None
        elif m.drag is not None or (at - self.grip).manhattanLength() > 12:
            m.drag = self.units(at.x(), at.y()) if QGuiApplication.screenAt(at.toPoint()) is self.area else None

    @staticmethod
    def buried():
        """Под курсором чужое окно, а не стол."""
        return things.WINDOWS and things.hidden(*things.hand(), os.getpid())

    def frame(self):
        """Какую часть стола показывает окошко: идёт за героем, а на время сценки обнимает её всю."""
        m = self.mind
        if m.scene is None:
            return QRectF(m.x - looks.FOOT_X, m.y - looks.FOOT_Y, looks.WIDE, looks.HIGH)
        spots = m.scene.points()
        a, b = min(x for x, _ in spots) - 92, min(y for _, y in spots) - m.tall - 66
        c, d = max(x for x, _ in spots) + 92, max(y for _, y in spots) + 26
        need = QRectF(a, b, c - a, d - b)
        if self.box.width() > looks.WIDE + 1 and self.box.contains(need.adjusted(26, 22, -26, -14)) and self.box.width() < need.width() + 160:
            return self.box
        return need.adjusted(-20, -20, 20, 6)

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
        slow = self.timer.interval() >= 60              # стоит или спит: шаг длиннее, ход времени тот же
        d, self.last = min(.1 if slow else .05, now - self.last), now
        m = self.mind
        if now - self.checked > (.4 if self.paused else .5):
            self.checked = now
            self.paused = self.full_screen() or ("idle" if quiet.resting() else "")
            if not self.paused:
                self.covered = self.held is None and self.is_covered()
                self.ask_icons(now)
        if self.paused and self.held is None and not self.leaving and not m.drag:
            return self.hold_still()
        if self.put_away:
            self.put_away = False
            self.show()
        self.look_around()
        self.watch_hand()
        if self.held is None:
            point = QCursor.pos()
            gone, self.point = point - self.point, point
            m.mouse = self.units(point.x(), point.y())
            m.rush = max(m.rush, math.hypot(gone.x(), gone.y()) / self.k * min(1.0, .032 / max(d, .001)))   # редкий кадр — не повод пугаться
        self.clock += d
        was = m.st
        m.step(d)
        ghostly = isinstance(m.scene, scenes.Hang) or m.drag is not None
        if ghostly != self.ghostly:
            self.ghostly = ghostly
            things.glassy(self, ghostly)
        if self.leaving and not m.puffs:
            self.timer.stop()
            self.hide()
            return self.deleteLater()
        lively = m.st in BUSY or m.words or m.drag or m.puffs or m.par or was != m.st
        wait = 120 if self.covered else self.quick if lively else 2 * self.quick if m.rush > 1 else 80   # стоит спокойно: хватит 12 кадров
        if self.timer.interval() != wait:
            self.timer.setInterval(wait)
        if not self.covered:
            self.follow()
            self.update()

    def full_screen(self):
        """Впереди программа на весь экран: "here" — на экране персонажа, "away" — на соседнем, "" — нет такой."""
        if not things.WINDOWS or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return ""
        from ..dock import win
        for screen in QGuiApplication.screens():
            area, k = screen.geometry(), screen.devicePixelRatio()
            if win.covered((round(area.left()), round(area.top()), round(area.width() * k), round(area.height() * k))):
                return "here" if screen.name() == self.area.name() else "away"
        return ""

    def hold_still(self):
        """Полная пауза: не думает и не рисуется, только дважды в секунду смотрит, не пора ли. С экрана фильма уходит."""
        if self.paused == "here" and self.isVisible():
            self.put_away = True
            self.hide()
        elif self.paused != "here" and self.put_away:
            self.put_away = False
            self.show()
        if self.timer.interval() != 500:
            self.timer.setInterval(500)

    def is_covered(self):
        """Над ним чужое окно: рисовать незачем. Живёт дальше, но почти ничего не тратит."""
        if things.MAC:
            handle = self.windowHandle()
            return bool(handle and self.isVisible() and not handle.isExposed())
        k, box = self.area.devicePixelRatio(), self.area.geometry()
        x, y = self.mind.x * self.k, (self.mind.y - 18) * self.k
        return things.hidden(box.x() + (x - box.x()) * k, box.y() + (y - box.y()) * k, os.getpid())

    def follow(self):
        """Окошко едет за персонажем, дробный остаток уходит в рисунок: так ход плавный."""
        self.box = self.frame()
        x, y = self.box.x() * self.k, self.box.y() * self.k
        to, size = QPoint(math.floor(x), math.floor(y)), QSize(math.ceil(self.box.width() * self.k), math.ceil(self.box.height() * self.k))
        self.slack = QPointF(x - to.x(), y - to.y())
        if size != self.size():
            self.setFixedSize(size)
        if to != self.pos():
            self.move(to)

    # --- мышь ---
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.leaving:
            return
        at = event.globalPosition()
        if math.hypot(at.x() / self.k - self.mind.x, at.y() / self.k - self.mind.y + self.mind.tall / 2) > 60:
            return                                                     # попали по верёвке или флагу, а не по нему
        self.held, self.trail = QPointF(self.mind.x * self.k - at.x(), self.mind.y * self.k - at.y()), [(time.monotonic(), at)]
        self.mind.grab()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.held is None:
            return
        at, m = event.globalPosition(), self.mind
        self.area = QGuiApplication.screenAt(at.toPoint()) or self.area
        self.trail = [*self.trail[-6:], (time.monotonic(), at)]
        self.look_around()
        m.x = body.clamp((at.x() + self.held.x()) / self.k, m.left + 18, m.right - 18)
        m.y = body.clamp((at.y() + self.held.y()) / self.k, m.top + 50, m.floor.y)

    def mouseReleaseEvent(self, event):
        if self.held is None:
            return
        self.held = None
        self.setCursor(Qt.OpenHandCursor)
        now, at = time.monotonic(), event.globalPosition()
        past = next(((t, p) for t, p in self.trail if now - t < .12), None)
        span = max(.016, now - past[0]) if past else 1
        speed = (at - past[1]) / span / self.k if past else QPointF()
        self.mind.throw(speed.x(), speed.y())
        self.point, self.mind.rush = QCursor.pos(), 0.0

    def contextMenuEvent(self, event):
        m = self.mind
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        step = lambda table, now: table[(table.index(now) + 1) % len(table)]
        free = bool((body.HEROES[m.hero].data or {}).get("free"))
        rows = [("Другой персонаж", lambda: self.desk.pet_set(who=step([h.key for h in body.HEROES], self.state["who"])), sign("tab:pet")),
                *([] if free else [("Другой стиль", lambda: self.desk.pet_set(look=step([k for k, _ in looks.LOOKS], self.state["look"])), sign("look:" + self.state["look"])),
                ("Другое лицо", lambda: self.desk.pet_set(face=step([k for k, _ in faces.KINDS], self.state["face"])), sign("face:" + self.state["face"]))]),
                *([("Другое телосложение", lambda: self.desk.pet_set(build=step([k for k, _ in builds.NAMES], self.state["build"])), sign("build:" + self.state["build"]))] if body.HEROES[self.mind.hero].data and not free else []),
                ("Другой размер", lambda: self.desk.pet_set(size=step(list(looks.SIZES), self.state["size"])), sign("size:" + self.state["size"])),
                *([("Показать фокус", m.trick, sign("wand"))] if m.on is not None and (scenes.lasso_for(m) or scenes.strong_for(m)) else []),
                ("Пусть поспит", self.mind.nap, sign("moon")),
                ("Настроить", self.desk.pet_open, sign("gear")),
                *([("Изменить", lambda: self.desk.pet_open(self.state["who"]), sign("edit"))] if self.state["who"].startswith("own-") else []),
                ("Спрятать", lambda: self.desk.pet_set(on=False), sign("x"))]
        if things.MAC:                                                 # на Mac значки можно выключить: для них нужен доступ к Finder
            on = self.state["folders"]
            rows.insert(5 if body.HEROES[self.mind.hero].data else 4, ("Не замечать значки" if on else "Ходить по значкам", lambda: self.desk.pet_set(folders=not on, finder=True), sign("grid")))
        self.menu = menu(self, rows)
        self.menu.popup(event.globalPos())

    # --- перемены ---
    def refresh(self):
        """Поменяли героя, стиль, характер или размер."""
        k = SIZE * looks.SIZES[self.state["size"]]
        if k != self.k and self.held is None:                   # стоит на том же месте экрана, просто подрос
            m, was, self.k = self.mind, self.k, k
            if m.on is None or m.on.kind == "floor":            # на значке место посчитает сам мир
                m.x = m.x * was / k
            m.y, m.scene, m.errand = m.y * was / k, None, None
            m.puffs.clear()
            self.look_around()
            m.sq, m.sv = .7, 7.0
            if m.on is not None:
                m.y = m.on.y
            self.follow()
        who = index(self.state["who"])
        if who != self.mind.hero:
            self.mind.hero, self.mind.sq, self.mind.sv = who, .6, 8.0
            self.mind.puff()
            self.measure()
            if self.mind.st.startswith("own"):
                self.mind.go("idle", .3)
        self.mind.mood = self.state["mood"]
        self.measure()                                          # другое сложение — другой рост
        if not self.state["folders"]:
            self.boxes, self.known, self.refused = [], None, False
            if self.card is not None:
                self.card.close()
        self.update()

    def farewell(self):
        """Спрятали: хлопок, и нет его."""
        if not self.leaving:
            self.leaving, self.mind.scene, self.mind.errand = True, None, None
            if self.card is not None:
                self.card.close()
            self.mind.puff()
            self.mind.go("poof", .2)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(looks.SMOOTH)
        m = self.mind
        p.translate(self.slack)
        p.scale(self.k, self.k)
        p.translate(-self.box.topLeft())
        look, k = self.state["look"], self.k * self.devicePixelRatioF()
        if m.scene is not None:
            props.act(p, m.scene, m.hero, self.clock, look, k, self.box)
        else:
            p.translate(m.x, m.y)
            if m.on is not None and m.st not in ("poof", "squish"):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 70))
                p.drawEllipse(QPointF(0, 1), 17 + 12 * m.slip, 3.4)
            p.save()
            looks.draw(p, m.hero, m.pose(), self.clock, look, k)
            p.restore()
            if m.words and m.st != "held":
                props.bubble(p, m.words[0], 0, -m.tall - 17, self.box.translated(-m.x, -m.y))
            p.translate(-m.x, -m.y)
        p.setPen(Qt.NoPen)
        for x, y, _, _, t, r in m.puffs:
            p.setBrush(QColor(255, 244, 230, round(255 * max(0.0, 1 - t / .6))))
            if look == "pixel":
                side = max(1, round(r * (1 - t) * .8)) * looks.GRAIN
                p.drawRect(QRectF(x, y, side, side))
            else:
                p.drawEllipse(QPointF(x, y), r * (1 + 1.5 * t), r * (1 + 1.5 * t))
