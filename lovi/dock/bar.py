"""Сам док: прозрачная полоса у края экрана. Значки растут под мышью, прыгают при запуске, принимают файлы и ярлыки."""
import os
import re
import threading
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import quiet
from ..hotkey import art, system
from ..smart import halt
from ..studio import face, menu, text
from ..toolparts import painter
from ..widgets import T, animate, reduced_motion
from . import faces, life, redraw, shelf, wild, win
from .extra import FLAGS, Fan, Ghost, Preview, float_
from .row import THIN, Row, drop, ease, hop, squish
from .. import journal

TAKES = {"hop": .9, "drop": .82, "ring": 1.0, "echo": 1.15}


def echoes(p, box, t, tone):
    """«Эхо»: от значка расходятся два его контура и тают. t — доля 0…1."""
    p.setBrush(Qt.NoBrush)
    for late in (0.0, .26):
        v = (t - late) / (1 - late)
        if 0 < v < 1:
            grow, c = box.width() * .42 * (1 - (1 - v) ** 3), QColor(tone)
            c.setAlphaF(.9 * (1 - v) ** 1.6)
            p.setPen(QPen(c, 2.6 - 1.4 * v))
            r = box.width() * .27 + grow * .8
            p.drawRoundedRect(box.adjusted(-grow, -grow, grow, grow), r, r)
    p.setPen(Qt.NoPen)

# что умеет LOVI с файлом: расширения → [(слово, значок, инструмент)]
DEEDS = (((".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp"), (("Убрать фон", "wand", "cutout"), ("Увеличить", "up", "upscale"), ("Сжать", "crop", "compress"))),
         ((".pdf",), (("Открыть в PDF", "file", "viewpdf"),)),
         ((".mp4", ".mov", ".mkv", ".avi", ".webm"), (("Обрезать", "scissors", "video"), ("Сжать", "crop", "compress"))),
         ((".mp3", ".wav", ".flac", ".m4a", ".ogg"), (("Обрезать", "scissors", "audio"), ("Аккорды", "music", "analysis"))))


def row_step(low, goal, dt):
    """Отступ догоняет панель задач."""
    low += (goal - low) * ease(dt, 14)
    return float(goal) if abs(low - goal) < .3 else low


def deeds(path):
    ext = os.path.splitext(path)[1].lower()
    return [d for kinds, rows in DEEDS if ext in kinds for d in rows] + [("На телефон", "phone", "bridge"), ("В корзину", "bin", "")]


class Bar(QWidget):
    heard = Signal(list)

    def __init__(self, dock, greet=True):
        super().__init__(None, FLAGS)
        float_(self)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setWindowTitle("LOVI Dock")
        self.setAccessibleName("Dock")
        self.dock, self.row, self.album = dock, Row(), faces.Album()
        self.ghost, self.preview, self.fan = Ghost(), Preview(), Fan()
        self.run, self.front, self.others, self.tops = {}, 0, [], []             # значок → [(окно, заголовок)]; прочие открытые программы
        self.jumps, self.alarm = {}, set()
        self.press_, self.drag, self.keep, self.menu_ = None, None, False, None
        self.coming, self.deeds, self.deed = None, [], -1        # что несут снаружи; кнопки «Действия»; над какой кнопкой
        self.deed_t, self.deed_anim = 0.0, None
        self.last, self.clock, self.moving, self.level, self.full = time.monotonic(), 0.0, True, 0.0, False
        self.shown, self.hidden_by, self.dwell, self.dwell_at = True, "", None, 0.0       # hidden_by: "full" — фильм или игра, "mode" — так просили в настройках
        self.over, self.sight = True, "desk"                                              # поверх окон ли сейчас; что на экране
        self.scene, self.mood, self.places, self.hits, self.pointer, self.pace_ = None, "", {}, {}, None, 0.0      # необычный док: сцена, места значков, щелчки, мышь и её скорость
        self.sheet, self.meter, self.panel = None, win.Meter(), self.taskbar_()
        self.life, self.real, self.looked = life.Life(), 0.0, 0.0                          # этапы дока; честные секунды: clock на простое отстаёт
        self.low, self.guess, self.bared, self.down = float(self.panel), "", False, False  # отступ под панель задач, догоняет её плавно; что увидели на экране впервые; подняты над «показанным столом»; нажата ли мышь
        self.far_since, self.desk_ = None, self.deskkey()                                  # с какой секунды мышь не у веера; размеры экрана
        self.heard.connect(self.windows)
        self.preview.picked.connect(self.raise_window)
        self.preview.closed.connect(lambda w: system.close(w) if win.WINDOWS else None)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.turner, self.redrawn = redraw.Turner(), float(bool(self.state["sign"]))      # превращения значков; насколько перерисованы живые блоки
        self.timer.setTimerType(Qt.PreciseTimer)
        self.quick = 8 if (self.screen_().refreshRate() or 60) > 90 else 16
        self.dozing = False                                        # полный экран или человека нет: всё реже
        self.eye = threading.Thread(target=self.watch, daemon=True)
        self.alive = True
        self.hidden_by = self.guess = self.survey()               # сразу знаем, быть ли доку: запуск не выбрасывает его поверх развёрнутого окна
        self.restyle()
        if greet:
            self.life.greet(self.real)
        self.shown = self.life.step(self.real, self.rests(), self.hidden_by == "full")
        self.row.settle(self.state, self.length(), self.shown)
        self.timer.start(self.quick)
        self.eye.start()

    # --- стол ---
    @property
    def state(self):
        return self.dock.state

    def screen_(self):
        name = self.state["screen"]
        return next((s for s in QGuiApplication.screens() if s.name() == name), None) or QGuiApplication.primaryScreen()

    def deskkey(self):
        screen = self.screen_()
        return screen.name(), screen.geometry(), screen.devicePixelRatio()

    def upright(self):
        return self.state["pos"] in ("l", "r")

    def taskbar_(self):
        """Панель задач Windows у того же края, что и док."""
        return win.panel(self.screen_(), self.state["pos"] == "t")

    def length(self):
        area = self.screen_().geometry()
        return float(area.height() if self.upright() else area.width())

    def deep(self):
        """Высота полосы: место под выросший значок, подпись и кнопки действий."""
        return round(self.state["size"] * (3.3 if self.odd() else 2.2) + 150 + self.state["rise"] + (0 if self.upright() else max(self.panel, self.low)))

    @property
    def pad(self):
        """Воздух внутри подложки."""
        return self.state["pad"]

    def odd(self):
        """Сцена необычного дока или None. Они живут снизу и сверху."""
        want = "" if self.upright() else self.state["wild"]
        if want != self.mood:
            self.mood, self.scene = want, wild.SCENES[want]() if want else None
            self.places = {}
        return self.scene

    def thick(self, size=None):
        """Высота самого дока без отступа от края."""
        size = self.row.size if size is None else size
        return size * self.odd().tall + 14 if self.odd() else size + 2 * self.pad

    def light(self):
        """Светлая ли подложка."""
        return shelf.light(self.state)

    def away(self):
        """Сколько от края экрана до подложки: высота из настроек, а снизу ещё и панель задач Windows."""
        return self.state["rise"] + (0 if self.upright() else self.low)

    def aside(self):
        """Сдвиг вдоль края: 0 — по центру. Док всегда остаётся на экране целиком."""
        icons = sum(k[0] != "|" for k in self.row.keys)
        long = icons * (self.state["size"] + self.state["gap"]) + (len(self.row.keys) - icons) * (THIN + self.state["gap"]) + 2 * self.pad
        return round((self.state["along"] - 50) / 100 * max(0.0, self.length() - long - 40))

    def stand(self):
        """Окно дока на своё место. Вдоль края едет оно само, поэтому подписи и миниатюры едут следом."""
        area, deep, pos, by = self.screen_().geometry(), self.deep(), self.state["pos"], self.aside()
        wide = max(deep, 300 + round(self.away())) if self.upright() else deep          # подписи сбоку длиннее
        box = (QRect(area.left() + by, area.bottom() + 1 - deep, area.width(), deep) if pos == "b" else QRect(area.left() + by, area.top(), area.width(), deep) if pos == "t" else
               QRect(area.left() if pos == "l" else area.right() + 1 - wide, area.top() + by, wide, area.height()))
        if box != self.geometry():
            self.setGeometry(box)
            self.sheet, self.moving = None, True

    def restyle(self):
        """Поменяли вид, место или состав."""
        self.sheet = None
        self.odd()
        self.compose()
        self.moving = True
        self.show()
        self.rank(self.state["top"], True)

    def compose(self):
        """Порядок значков: закреплённые, открытые, живые блоки."""
        keys, gaps = [], 0
        for item in self.state["items"]:
            if item["k"] == "gap":
                if keys and keys[-1][0] != "|":
                    keys.append("|" + item["id"])
                continue
            keys.append(item["id"])
        extra = [one["id"] for one in self.others] if self.state["others"] else []
        blocks = ["@" + b for b in shelf.BLOCKS if self.state[b]]
        for part in (extra, blocks):
            if part:
                gaps += 1
                keys += (["|+" + str(gaps)] if keys and keys[-1][0] != "|" else []) + part
        while keys and keys[-1][0] == "|":
            keys.pop()
        self.row.put(keys)
        self.stand()
        self.moving = True

    def item(self, key):
        return next((i for i in (*self.state["items"], *self.others) if i["id"] == key), None)

    def name(self, key):
        if key[0] == "@":
            return time.strftime("%H:%M, %d.%m") if key == "@clock" else faces.BLOCKS[key]
        item = self.item(key)
        return item["name"] if item else ""

    # --- открытые окна: смотрим в стороне, чтобы док не вздрагивал ---
    def watch(self):
        while self.alive:
            try:
                self.heard.emit(win.opened())
            except RuntimeError:
                return
            except Exception:
                journal.note()
            waited = 0.0
            while self.alive and waited < (3.0 if self.dozing else .8):   # проснулся — ждать долгую паузу незачем
                time.sleep(.2)
                waited += .2

    @staticmethod
    def belongs(item, road):
        """Окно этой программы? У Discord и подобных ярлык ведёт на Update.exe, а окно открывает сосед по папке."""
        mine, road = os.path.normcase(item["target"] or item["path"]).lower(), os.path.normcase(road).lower()
        if mine == road:
            return True
        return os.path.basename(mine) == "update.exe" and road.startswith(os.path.dirname(mine) + os.sep)

    def windows(self, rows):
        run, rest, self.tops = {}, {}, [w for w, _, _ in rows]
        for window, title, road in rows:
            owner = next((i["id"] for i in self.state["items"] if i["k"] == "app" and self.belongs(i, road)), None)
            if owner is None:
                owner = "x:" + os.path.normcase(road)
                rest.setdefault(owner, road)
            run.setdefault(owner, []).append((window, title))
        for key in run:
            if key not in self.run and key in self.jumps and self.jumps[key][0] == "ring":
                self.jumps[key] = ("squish", self.clock)                 # программа открылась: кольцо закончило круг
        old = [o["id"] for o in self.others]
        keep = [o for o in self.others if o["id"] in rest]                # порядок не скачет
        fresh = [{"id": k, "k": "app", "path": r, "target": r, "args": "", "name": self.nice(r)} for k, r in rest.items() if k not in old]
        changed = run != self.run
        self.run, self.others = run, keep + fresh
        if [o["id"] for o in self.others] != old:
            self.compose()
        if self.preview.isVisible() and self.preview.key and not run.get(self.preview.key):
            self.preview.shut()
        if self.state["bin"]:
            full = win.bin_full()
            changed, self.full = changed or full != self.full, full
        if changed:
            self.moving = True

    @staticmethod
    def nice(road):
        """Имя программы, как его пишут люди."""
        stem = os.path.splitext(os.path.basename(road))[0]
        known = {"explorer": "Проводник", "msedge": "Edge", "chrome": "Chrome", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "mspaint": "Paint", "coreldrw": "CorelDRAW", "applicationframehost": "Windows"}
        return known.get(stem.lower(), stem[:1].upper() + stem[1:])

    # --- места ---
    def base(self):
        """Насколько подложка ушла за край."""
        return self.away() - (1 - self.row.shown) * (self.thick() + self.away() + 6)

    def spot(self, along, depth, size, other=None):
        """Прямоугольник по месту вдоль края и высоте над ним."""
        w, h, tall = self.width(), self.height(), size if other is None else other
        pos = self.state["pos"]
        if pos == "b":
            return QRectF(along, h - depth - tall, size, tall)
        if pos == "t":
            return QRectF(along, depth, size, tall)
        return QRectF(depth if pos == "l" else w - depth - tall, along, tall, size)

    def footprint(self):
        """Где на экране стоит сам док (точки Qt) или None, если его не видно. Нужно персонажу на столе."""
        if not self.isVisible() or self.row.shown < .9 or self.state["pos"] == "t":
            return None
        boxes = [self.cell_box(key) for key in self.row.keys if self.row.cells[key].at is not None]
        if not boxes:
            return None
        all_, pos, deep = boxes[0], self.state["pos"], self.base() + self.thick()
        for box in boxes[1:]:
            all_ = all_.united(box)
        if pos == "b":
            slab = QRectF(all_.left() - self.pad, self.height() - deep, all_.width() + 2 * self.pad, self.thick())
        else:
            slab = QRectF(deep - self.thick() if pos == "l" else self.width() - deep, all_.top() - self.pad, self.thick(), all_.height() + 2 * self.pad)
        return slab.translated(QPointF(self.pos()))

    def cell_box(self, key):
        cell = self.row.cells[key]
        if self.scene and not cell.gap and key in self.places:
            place, size = self.places[key]
            return QRectF(place.x() - size / 2, place.y() - size / 2, size, size)
        up = cell.lift + self.leap(key)[0] * self.row.size
        if cell.gap:
            long = self.row.size * .62
            return self.spot((cell.at or 0) + cell.size / 2 - 1, self.base() + self.pad + (self.row.size - long) / 2, 2, long)
        return self.spot(cell.at or 0, self.base() + self.pad + up, cell.size)

    def under(self, at):
        """Кто под точкой вдоль края. В необычном доке значки стоят не строго по ряду: берём ближайший нарисованный."""
        if not self.scene:
            return self.row.under(at)
        found = min(((abs(place.x() - at) - size / 2, key) for key, (place, size) in self.places.items() if key in self.row.cells), default=(99, None))
        return found[1] if found[0] <= self.row.gap / 2 + 1 else None

    def leap(self, key):
        """(подъём, приплюснутость) от прыжка."""
        if key not in self.jumps:
            return 0.0, 0.0
        kind, since = self.jumps[key]
        t = (self.clock - since) / (TAKES.get(kind, .46))
        if t >= 1:
            if kind != "ring" or self.clock - since > 9:
                del self.jumps[key]
            return 0.0, 0.0
        return {"hop": hop, "drop": drop, "squish": squish, "echo": lambda t: (.07 * math.sin(min(1.0, t * 2.4) * math.pi), 0.0)}.get(kind, lambda _: (0.0, 0.0))(max(0.0, t))

    def along(self, at):
        return at.y() if self.upright() else at.x()

    def depth(self, at):
        pos = self.state["pos"]
        return self.height() - at.y() if pos == "b" else at.y() if pos == "t" else at.x() if pos == "l" else self.width() - at.x()

    # --- кадр ---
    def tick(self):
        now = time.monotonic()
        gone = max(0.0, now - self.last)
        dt, self.last = min(.05, gone), now
        self.clock += dt
        self.real += min(1.0, gone)
        at = QPointF(self.mapFromGlobal(QCursor.pos()))
        along, depth, row = self.along(at), self.depth(at), self.row
        settling = self.low != self.panel                         # панель задач появилась или ушла: док переезжает, а не скачет
        if settling:
            self.low = row_step(self.low, self.panel, dt)
        away, tall = self.away(), self.thick()
        touch = row.start - 40 < along < row.end + 40 and away - 12 <= depth < (tall if self.scene else row.size * (1.9 if row.hot > .3 else 1.0) + 2 * self.pad) + away
        strip, hold, seen = life.zones(along, depth, start=row.start, end=row.end, length=self.length(), size=row.size, tall=tall, away=away, panel=0 if self.upright() else self.panel, rise=self.state["rise"], visible=self.base() + tall)
        self.clicked(strip or hold)
        busy = bool(self.drag or self.coming or self.menu_ or self.preview.isVisible() or self.fan.isVisible())
        rest = self.rests()
        if not self.over:                                         # под чужим окном мышь работает с ним, а не с доком
            hold = seen = False
        self.shown = self.life.step(self.real, rest, self.hidden_by == "full", strip and (self.life.called or not win.hauling()),
                                    hold and (self.life.called or rest) or seen and row.shown > 0, busy, self.state["anyway"] or self.hidden_by != "mode" or self.life.called)    # режим не даёт звать спрятанный; тот, что уже под мышью, ждёт, пока она уйдёт
        if not self.state["top"]:                                 # живёт под окнами, а к мыши у края поднимается; уезжая, под окна не проваливается
            self.rank(self.life.called or self.bared or self.over and not rest and row.shown > 0)
        hot = along if touch and row.shown > .6 and not self.drag and not self.coming and not self.menu_ and self.shown and (self.over or win.under_hand(self)) else None
        view = self.state
        if self.scene:                                            # сцена двигает значки сама, от ряда ей нужны места и близость мыши
            view = {**view, "hover": "zoom", "power": view["power"] * self.scene.zoom}
            self.pace_ += (((along - self.pointer) / dt if self.pointer is not None and dt > 0 else 0.0) - self.pace_) * .4
            self.pointer = along
        moving = row.step(dt, view, self.length(), hot, self.shown) or settling
        self.mouse_ = at
        self.dwell_on(self.under(hot) if hot is not None else None)
        ready = self.album.work()
        goal = float(bool(self.state["sign"]))
        if self.redrawn != goal:
            self.redrawn = goal if reduced_motion() else max(goal - 1, min(goal, self.redrawn + dt / .5)) if goal else max(0.0, self.redrawn - dt / .5)
        level = self.meter.now() if self.state["media"] and row.shown > .1 else 0.0
        self.level += (level - self.level) * .35
        if self.scene and row.shown > .02 and (self.over or self.sight not in ("big", "full")):       # под чужим окном сцена спит
            moving = True
        alive = moving or ready or self.turner.busy() or self.redrawn != goal or self.jumps or self.drag or self.coming or self.moving or self.level > .01 or self.state["clock"] and row.shown > .05
        self.moving = False
        want = self.quick if alive and not (self.state["clock"] and not moving and not self.jumps and not self.drag and not self.turner.busy() and self.redrawn == goal) else 40 if row.shown <= 0 else 100 if self.state["clock"] else 70       # спрятанный слушает край чаще
        if self.scene and want == self.quick and row.hot < .02 and not any(self.clock - t < 2 for t in self.hits.values()):
            want = max(want, 16)                                  # сцена просто живёт: 120 кадров в секунду ей ни к чему
        film = self.hidden_by == "full" and row.shown <= 0 and not self.drag and not self.menu_     # фильм или игра
        empty = not moving and not self.drag and self.level <= .01 and quiet.resting()               # никого нет
        self.dozing = bool(film or empty)
        if self.dozing:
            want = 200 if film else 500
        if self.timer.interval() != want:
            self.timer.setInterval(want)
        if alive and not (self.dozing and film):
            self.refresh_()
        self.slow()

    def refresh_(self):
        """Перерисовать только полосу дока: окно прозрачное, и каждый лишний кусок Windows складывает заново."""
        if not self.scene or self.coming or self.drag or self.upright():
            return self.update()
        row, tall = self.row, self.away() + self.thick() + 64
        box = self.spot(row.start - row.size * 2, 0, row.end - row.start + row.size * 4, tall)
        box = box.toAlignedRect()
        self.update(box.united(getattr(self, "drawn", box)))          # и то место, откуда док только что ушёл
        self.drawn = box

    def rests(self):
        """Виден ли док сам, без мыши."""
        return not self.state["hide"] and not self.hidden_by

    def phase(self):
        """Этап: спрятан, появляется, показан, держится у мыши, прячется."""
        return self.life.phase(self.row.shown)

    def clicked(self, home):
        """Меню и веер фокус не забирают, поэтому сами не узнают, что человек ушёл: щёлкнул в другое место или увёл мышь."""
        down, was = win.pressed(), self.down
        self.down = down
        fresh, at = down and not was, QCursor.pos()
        if self.menu_ is not None and fresh and self.menu_.isVisible() and not self.menu_.geometry().contains(at):
            self.menu_.close()
        if not self.fan.isVisible() or self.fan.carrying or home or self.fan.geometry().contains(at):
            self.far_since = None
            return
        self.far_since = self.real if self.far_since is None else self.far_since
        if fresh or self.real - self.far_since > 1.2:
            self.far_since = None
            self.fan.shut()

    def survey(self):
        """Что на экране велит доку: "full" — фильм или игра, "mode" — так просили в настройках, "" — ничего."""
        area, k = self.screen_().geometry(), self.screen_().devicePixelRatio()
        spot = round(area.left()), round(area.top()), round(area.width() * k), round(area.height() * k)
        self.sight = win.look(spot, self.tops, self.sight) or self.sight
        return "full" if self.sight == "full" or win.covered(spot) else self.asked()

    def slow(self):
        """Четыре раза в секунду: полный экран, передний план, панель задач."""
        if self.real - self.looked < .25:
            return
        self.looked = self.real
        desk = self.deskkey()
        if desk != self.desk_:                                    # сменили разрешение или масштаб: край теперь в другом месте
            self.desk_ = desk
            self.stand()
            self.dock.reserve()
        panel = self.taskbar_()
        if panel != self.panel:                                   # панель задач появилась, спряталась или сменила размер
            self.panel = panel
            if self.row.shown <= 0:
                self.low = float(panel)
            self.stand()
            self.dock.reserve()
        hidden, self.guess, before = self.survey(), self.hidden_by, self.guess
        if hidden != self.hidden_by:                              # верим, когда увидели дважды: окна мелькают, пока открываются и сворачиваются
            if hidden != before:
                self.guess = hidden
            else:
                self.hidden_by = self.guess = hidden
                self.moving = True
                if hidden == "full":
                    self.shut()
        front = int(system.user.GetForegroundWindow() or 0) if win.WINDOWS else 0
        if front != self.front:
            self.front, self.moving, self.bared = front, True, False
            if front and not self.preview.isVisible():
                self.rank(self.over, True)
        if not self.state["top"] and not self.over and win.buried(self):
            self.bared = True
        self.dock.mind_taskbar()

    def asked(self):
        """Просили ли прятаться при том, что сейчас на экране."""
        show = self.state["show"]
        return "mode" if show == "desk" and self.sight != "desk" or show == "big" and self.sight in ("big", "full") else ""

    def rank(self, over, again=False):
        """Поверх окон или под ними."""
        over = bool(over) or self.state["top"]
        if over != self.over or again:
            self.over = over
            win.top(self) if over else win.low(self)

    def dwell_on(self, key):
        """Мышь задержалась на значке: показать его окна."""
        if key != self.dwell:
            self.dwell, self.dwell_at = key, self.clock
            self.moving = True
            if self.preview.isVisible() and key and key != self.preview.key:
                self.dwell_at -= .42                       # миниатюры уже открыты: к соседу переходим быстрее
            return
        if key and self.preview.isVisible() and self.preview.away.isActive() and key == self.preview.key:
            self.preview.away.stop()                       # соскользнул со значка и вернулся: миниатюры не мигают
        elif key and self.preview.isVisible() and key != self.preview.key and not self.run.get(key) and not self.preview.away.isActive():
            self.preview.away.start()                      # у соседа окон нет: чужие миниатюры над ним не висят
        if key and self.state["prev"] and self.run.get(key) and key != self.preview.key and not self.press_ and not self.fan.isVisible() and self.clock - self.dwell_at > .5:
            box = self.cell_box(key)
            self.preview.open(key, self.run[key], QRectF(QPointF(self.mapToGlobal(box.topLeft().toPoint())), box.size()), self.state["pos"], self.screen_().geometry())
        elif not key and self.preview.isVisible() and not self.preview.away.isActive() and not self.preview.geometry().adjusted(-20, -30, 20, 30).contains(QCursor.pos()):
            self.preview.away.start()

    def shut(self):
        self.preview.shut()
        self.fan.shut()

    # --- щелчок ---
    def jump(self, key, kind=None):
        if key in self.row.cells and not reduced_motion():
            self.hits[key] = self.clock
            if self.scene is None:
                self.jumps[key] = kind or "squish", self.clock
            self.moving = True

    def raise_window(self, window):
        if win.WINDOWS:
            system.focus(window)

    def press(self, key, fresh=False):
        """Нажали значок: показать, спрятать или запустить."""
        self.preview.shut()
        if key[0] == "@":
            return self.block(key)
        item, mine = self.item(key), self.run.get(key, [])
        if item is None:
            return
        if mine and not fresh:
            windows = [w for w, _ in mine]
            if self.front in windows:
                if len(windows) == 1:
                    system.user.ShowWindow(windows[0], 6)
                else:                                                      # несколько окон: следующее по кругу
                    self.raise_window(windows[-1])
            else:
                self.raise_window(windows[0])
            return self.jump(key)
        self.jump(key, self.state["launch"])
        self.dock.launch(item)

    def block(self, key):
        self.jump(key)
        if key == "@down":
            if self.fan.isVisible():
                return self.fan.shut()
            box = self.cell_box(key)
            self.fan.open(QRectF(QPointF(self.mapToGlobal(box.topLeft().toPoint())), box.size()), self.state["pos"], self.screen_().geometry())
        elif key == "@media":
            self.media_key(0xB3)
        elif key == "@bin":
            self.dock.launch(shelf.one("app", "shell:RecycleBinFolder", "Корзина"))

    @staticmethod
    def media_key(code):
        if win.WINDOWS:
            system.user.keybd_event(code, 0, 1, 0)
            system.user.keybd_event(code, 0, 3, 0)

    # --- мышь ---
    def mousePressEvent(self, event):
        key = self.under(self.along(event.position())) if self.depth(event.position()) < max(self.row.size * 2.3 + 40, self.thick() + self.away()) else None
        if event.button() == Qt.LeftButton:
            if self.fan.isVisible() and key != "@down":
                self.fan.shut()
            self.press_ = (key, event.position()) if key else None
        elif event.button() == Qt.MiddleButton and key and key[0] != "@":
            self.press(key, True)

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.press_ and not self.drag and (at - self.press_[1]).manhattanLength() > 7:
            key = self.press_[0]
            self.shut()
            size = self.row.size
            self.drag = {"key": key, "far": False, "item": self.item(key), "size": size}
            self.ghost.carry(self.face(key), size, event.globalPosition())
        if not self.drag:
            return
        far = self.depth(at) > max(self.row.size * 2.3, self.thick() + self.away() + 24)
        self.drag["far"] = far
        self.ghost.follow(event.globalPosition(), far)
        key = self.drag["key"]
        if not far and key[0] != "@":
            keys = [i["id"] for i in self.state["items"] if i["id"] != key]
            place = sum(self.middle(k) < self.along(at) for k in keys)
            ids = [i["id"] for i in self.state["items"]]
            goal = keys[:place] + [key] + keys[place:]
            if key.startswith("x:"):                                       # открытая программа: положили рядом — закрепили
                self.drag["place"] = place
            elif goal != ids:
                table = {i["id"]: i for i in self.state["items"]}
                self.state["items"] = [table[k] for k in goal]
                self.compose()
        self.moving = True

    def middle(self, key):
        cell = self.row.cells.get(key) or self.row.cells.get("|" + key)
        return (cell.at or 0) + cell.size / 2 if cell else 0.0

    def mouseReleaseEvent(self, event):
        press, self.press_ = self.press_, None
        if event.button() != Qt.LeftButton:
            return
        if self.drag:
            drag, self.drag = self.drag, None
            key = drag["key"]
            if drag["far"]:
                self.ghost.poof()
                self.remove(key)
            else:
                self.ghost.hide()
                if key.startswith("x:") and drag["item"] and "place" in drag:
                    self.dock.pin(shelf.one("app", drag["item"]["path"], drag["item"]["name"], drag["item"]["target"]), drag["place"])
                else:
                    self.dock.keep()
                self.jump(key)
            self.moving = True
            return
        if press and self.under(self.along(event.position())) == press[0]:
            self.press(press[0], bool(event.modifiers() & Qt.ShiftModifier))

    def remove(self, key):
        """Убрать из дока. Открытую программу убрать нельзя: её просто закрывают."""
        from ..haze import puff
        if not key.startswith("x:") and key in self.row.cells:
            puff(self, self.cell_box(key), quick=True, above=True)
        if key[0] == "@":
            self.dock.set(**{key[1:]: False})
        elif not key.startswith("x:"):
            self.dock.unpin(key)

    def contextMenuEvent(self, event):
        key = self.under(self.along(QPointF(event.pos())))
        self.shut()
        sign = lambda name: lambda p, box, ink: art.sign(p, name, box, ink)
        rows = []
        if key and key[0] == "@":
            if key == "@bin":
                rows += [("Открыть", lambda: self.block(key), sign("app")), ("Очистить", self.dock.empty_bin, sign("broom"))]
            elif key == "@media":
                rows += [("Играть, пауза", lambda: self.media_key(0xB3), sign("play")), ("Следующий", lambda: self.media_key(0xB0), sign("next2")), ("Предыдущий", lambda: self.media_key(0xB1), sign("back2"))]
            rows.append(("Убрать из дока", lambda: self.remove(key), sign("x")))
        elif key and self.item(key):
            item, mine = self.item(key), self.run.get(key, [])
            rows.append(("Показать" if mine else "Открыть", lambda: self.press(key), sign("app")))
            if mine and item["k"] == "app":
                rows.append(("Новое окно", lambda: self.press(key, True), sign("plus")))
            if item["k"] != "site" and item["k"] != "tool":
                rows.append(("Показать в папке", lambda: system.reveal(item["target"] or item["path"]), sign("dir")))
            if mine:
                rows.append(("Закрыть окна" if len(mine) > 1 else "Закрыть окно", lambda: [system.close(w) for w, _ in mine], sign("x")))
            if key.startswith("x:"):
                rows.append(("Закрепить", lambda: self.dock.pin(shelf.one("app", item["path"], item["name"], item["target"])), sign("pin")))
            else:
                place = [i["id"] for i in self.state["items"]].index(key)
                if self.state["sign"]:
                    rows.append(("Другой знак", lambda: self.dock.resign(key), sign("edit")))
                rows += [("Разделитель справа" if not self.upright() else "Разделитель ниже", lambda: self.dock.pin(shelf.one("gap"), place + 1), sign("even")), ("Убрать из дока", lambda: self.remove(key), sign("bin"))]
        rows.append(("Настроить Dock", self.dock.open_page, sign("cog")))
        self.menu_ = menu(self, rows)
        self.menu_.aboutToHide.connect(lambda: QTimer.singleShot(60, self, self.menu_gone))
        self.menu_.popup(event.globalPos())

    def menu_gone(self):
        self.menu_, self.moving = None, True

    # --- то, что несут из других программ ---
    @staticmethod
    def brought(data):
        """Пути и ссылки из того, что тянут."""
        found = []
        if data.hasUrls():
            for url in data.urls():
                found.append(url.toLocalFile() if url.isLocalFile() else url.toString())
        elif data.hasText() and re.match(r"https?://\S+$", data.text().strip()):
            found.append(data.text().strip())
        return [f for f in found if f][:12]

    def dragEnterEvent(self, event):
        paths = self.brought(event.mimeData())
        if not paths:
            return event.ignore()
        self.shut()
        self.coming = {"paths": paths, "item": None}
        made = {"id": "~", "k": "file" if os.path.isfile(paths[0]) else "folder" if os.path.isdir(paths[0]) else "site", "path": paths[0], "target": "", "name": os.path.basename(paths[0]) or paths[0], "args": ""}
        if paths[0].lower().endswith(".lnk"):
            made.update(k="app", target=win.resolve(paths[0]))
        from PySide6.QtGui import QPixmap
        self.coming["pixmap"] = QPixmap.fromImage(faces.picture(made))
        self.deeds = deeds(paths[0]) if self.state["file"] and len(paths) == 1 and os.path.isfile(paths[0]) and not paths[0].lower().endswith((".lnk", ".url", ".exe")) else []
        self.deed = -1
        event.setDropAction(self.gentle(event))
        event.accept()
        self.moving = True

    @staticmethod
    def gentle(event):
        """Файл никуда не переезжает: просим «ссылку», а если так нельзя, «копию». Перенос не предлагаем никогда."""
        can = event.possibleActions()
        return Qt.LinkAction if can & Qt.LinkAction else Qt.CopyAction

    def dragMoveEvent(self, event):
        at = event.position()
        was = self.deed
        self.deed = next((n for n, box in enumerate(self.deed_boxes()) if box.contains(at)), -1)
        if self.deed >= 0:
            self.row.hole = None
            if not self.deed_t and self.deed == 0 or was < 0:
                self.open_deeds(True)
        else:
            items = [i for i in self.state["items"]]
            place = sum(self.middle(i["id"]) < self.along(at) for i in items)
            self.coming["place"] = place
            keys = self.row.keys
            after = next((n for n, k in enumerate(keys) if items[place:] and k.lstrip("|") == items[place]["id"]), None)
            count = sum(k.lstrip("|") in {i["id"] for i in items} for k in keys)
            self.row.hole = after if after is not None else count
            if self.depth(at) < self.thick() + self.away():
                self.open_deeds(False)
        event.setDropAction(self.gentle(event))
        event.accept()
        self.moving = True

    def open_deeds(self, on):
        if on == getattr(self, "deed_open", False):
            return
        self.deed_open = on
        halt(self.deed_anim)
        self.deed_anim = animate(self, self.deed_t, float(on), 240, self.deed_go, QEasingCurve.OutCubic)

    def deed_go(self, value):
        self.deed_t, self.moving = value, True
        self.update()

    def dragLeaveEvent(self, _):
        self.calm()

    def calm(self):
        self.coming, self.row.hole, self.deeds, self.deed, self.deed_open, self.deed_t = None, None, [], -1, False, 0.0
        self.moving = True

    def dropEvent(self, event):
        coming, deed, rows = self.coming, self.deed, self.deeds
        event.setDropAction(self.gentle(event))
        event.accept()
        if coming is None:
            return
        self.calm()
        if deed >= 0 and rows:
            if self.deed_t > .5 or len(rows):
                self.dock.do(rows[min(deed, len(rows) - 1)], coming["paths"][0])
            return
        self.dock.pin_paths(coming["paths"], coming.get("place"))

    def deed_boxes(self):
        """Свёрнуто — одна кнопка «Действия» над доком, под рукой раскрывается в ряд."""
        if not self.deeds:
            return []
        size, up = QFontMetricsF(face(12.5, 700)), self.base() + self.thick() + 16
        rest = size.horizontalAdvance("Действия") + 52
        if self.deed_t < .05:
            return [self.spot((self.length() - (rest if not self.upright() else 38)) / 2, up, rest if not self.upright() else 38, 38 if not self.upright() else rest)]
        if self.upright():
            total = len(self.deeds) * 46
            return [self.spot((self.length() - total) / 2 + n * 46, up, 40, 150) for n in range(len(self.deeds))]
        wides = [size.horizontalAdvance(w) + 50 for w, _, _ in self.deeds]
        x, out = (self.length() - sum(wides) - 8 * (len(wides) - 1)) / 2, []
        for wide in wides:
            out.append(self.spot(x, up, wide, 42))
            x += wide + 8
        return out

    # --- вид ---
    def face(self, key):
        item = self.item(key)
        return self.turner.look(self.album, item, self.kind())[0] if item else self.block_face(key)

    def kind(self, bare=False):
        """Какими сейчас рисуем значки. bare — без подложки, прямо на обоях."""
        look = self.state["sign"]
        if not look:
            return self.state["mono"]
        bare = bare or self.state["style"] == "line" or self.state["style"] != "black" and self.state["clear"] > 78
        return "sign", look, "#FFFFFF" if bare else self.inked(255).name(), bare

    def block_face(self, key):
        from PySide6.QtGui import QPixmap
        image = faces.blank()
        p = faces.brush(image)
        self.block_paint(p, QRectF(0, 0, faces.SIDE, faces.SIDE), key)
        p.end()
        return QPixmap.fromImage(image)

    def block_paint(self, p, box, key):
        q = self.redrawn if self.state["sign"] != "tile" else 0.0
        if q < 1:
            p.save()
            p.setOpacity(p.opacity() * (1 - q))
            self.block_plain(p, box, key)
            p.restore()
        if q > 0:                                                # рядом с линиями и живой блок линией
            p.save()
            p.setOpacity(p.opacity() * q)
            faces.block_line(p, box, key, self.inked(255), self.level, self.clock)
            p.restore()

    def block_plain(self, p, box, key):
        if key == "@clock":
            faces.clock(p, box)
        elif key == "@media":
            faces.media(p, box, self.level, self.clock)
        elif key == "@down":
            faces.down(p, box)
        else:
            faces.trash(p, box, self.full)

    def slabs(self):
        """Куски подложки в координатах окна."""
        row = self.row
        if not row.keys and row.hole is None:                    # пустой док: приглашение
            wide = 340.0
            return [self.spot((self.length() - wide) / 2, self.base(), wide, row.size + 2 * self.pad)]
        parts = row.islands() if self.state["style"] == "isles" and row.hole is None and self.drag is None else [[row.start, row.end]]
        return [self.spot(a - self.pad, self.base(), b - a + 2 * self.pad, row.size + 2 * self.pad) for a, b in parts]

    def ground(self, p, box):
        style = self.state["style"]
        r = shelf.radius(self.state, box.width(), box.height())
        path = QPainterPath()
        path.addRoundedRect(box, r, r)
        if style == "line":
            p.fillPath(path, QColor(0, 0, 0, 1))                 # невидимо, но ловит мышь
            return
        light, base, edge = self.light(), shelf.slab(self.state), self.state["edge"] / 100
        if self.state["shade"]:                                  # мягкая тень слоями
            much = self.state["shade"] / 100
            p.setPen(Qt.NoPen)
            hole = QPainterPath()
            hole.addRect(QRectF(self.rect()))
            p.save()
            p.setClipPath(hole.subtracted(path))
            for grow in range(2, 23, 2):
                p.setBrush(QColor(0, 0, 0, round(9 * much * (1.4 - grow / 22))))
                p.drawRoundedRect(box.adjusted(-grow, -grow + 4, grow, grow + 4), r + grow, r + grow)
            p.restore()
        if style in ("glass", "isles"):
            paper = self.dock.paper(self.screen_())
            if paper is not None:
                area = self.screen_().geometry()
                k, m = paper.width() / area.width(), paper.height() / area.height()
                at = QPointF(self.geometry().topLeft() - area.topLeft()) + box.topLeft()
                p.save()
                p.setClipPath(path)
                p.drawImage(box, paper, QRectF(at.x() * k, at.y() * m, box.width() * k, box.height() * m))
                p.restore()
            fill, clear = QColor(base), 1 - self.state["clear"] / 100
            fill.setAlphaF(max(.02, clear if paper is not None else max(clear, .8)))
            p.fillPath(path, fill)
            shine = QLinearGradient(box.topLeft(), box.bottomLeft())
            shine.setColorAt(0, QColor(255, 255, 255, round(255 * min(1, edge * (1.6 if light else 1)))))
            shine.setColorAt(1, QColor(255, 255, 255, round(255 * edge * (.8 if light else .27))))
            p.setPen(QPen(shine, 1.2) if edge else Qt.NoPen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.6, .6, -.6, -.6), r, r)
        else:
            p.fillPath(path, base)
            if edge > .40:                                        # чёрному кромка по умолчанию не нужна
                p.setPen(QPen(QColor(255, 255, 255, round(150 * (edge - .38))) if not light else QColor(0, 0, 0, round(90 * (edge - .38))), 1.2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(.6, .6, -.6, -.6), r, r)

    def ray(self, p):
        """Стиль «Линия»: под значками светится черта, под мышью ярче."""
        row = self.row
        a, b = row.start - 14, row.end + 14
        at = self.along(QPointF(self.mapFromGlobal(QCursor.pos()))) if row.hot > .02 else (a + b) / 2
        tone, soft = QColor("#FFFFFF"), QColor(255, 255, 255, 70)
        off, low = (1 - row.shown) * (12 + self.away()), self.away() - 8
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawRoundedRect(self.spot(a, low - off, b - a, 3), 1.5, 1.5)
        fill = QLinearGradient(QPointF(0, at - 90) if self.upright() else QPointF(at - 90, 0), QPointF(0, at + 90) if self.upright() else QPointF(at + 90, 0))
        clear = QColor(tone)
        clear.setAlpha(0)
        for stop, c in ((0, clear), (.5, tone), (1, clear)):
            fill.setColorAt(stop, c)
        p.setBrush(fill)
        p.drawRoundedRect(self.spot(max(a, at - 90), low - off, min(b, at + 90) - max(a, at - 90), 3), 1.5, 1.5)

    def paintEvent(self, _):
        p, row, state = painter(self), self.row, self.state
        if row.shown <= 0:
            return
        if self.scene and row.keys:
            return self.stage(p)
        for box in self.slabs():
            self.ground(p, box)
        if state["style"] == "line":
            self.ray(p)
        if not row.keys and row.hole is None:
            box = self.slabs()[0]
            p.save()
            p.translate(box.center())
            if self.upright():
                p.rotate(-90 if state["pos"] == "l" else 90)
            text(p, QRectF(-170, -20, 340, 40), "Перетащи сюда программу или файл", 13.5, self.inked(255), 600)
            p.restore()
        if row.hole is not None:
            self.gap(p)
        held = self.drag["key"] if self.drag else None
        for key in row.keys:
            cell = row.cells[key]
            box = self.cell_box(key)
            if cell.gap:
                if state["style"] not in ("isles",):
                    p.setPen(Qt.NoPen)
                    p.setBrush(self.inked(56))
                    p.drawRoundedRect(box, 1, 1)
                continue
            if key == held:
                continue
            self.icon(p, key, cell, box)
        self.caption(p)
        self.deed_paint(p)

    def inked(self, alpha):
        """Знаки на подложке: белые на тёмной, тёмные на светлой."""
        c = QColor("#2A2622" if self.light() and self.state["style"] != "line" else "#FFFFFF")
        c.setAlpha(alpha)
        return c

    # --- необычный док ---
    def view(self):
        row = self.row
        v = wild.View(self.width(), 0, row.size, row.gap)
        held = self.drag["key"] if self.drag else None
        for key in row.keys:
            cell = row.cells[key]
            if not cell.gap and cell.at is not None and key != held:
                v.keys.append(key)
                v.x[key], v.big[key], v.near[key] = cell.at + cell.size / 2, cell.size * (cell.born * (2 - cell.born) or .01), cell.near
        v.hot, v.t, v.lava = row.hot, self.clock, self.state["lava"]
        v.dt = max(.001, min(.05, self.clock - getattr(self, "staged", self.clock - .016)))
        v.speed = self.pace_ if row.hot > .3 else 0.0
        if row.hot > .02 and hasattr(self, "mouse_"):
            v.mouse = self.mouse_.x(), self.mouse_.y()
        v.hits, v.open, v.pic = {k: self.clock - t for k, t in self.hits.items() if self.clock - t < 3}, set(self.run), self.portrait
        return v

    def middle_(self):
        """Середина значков сцены над краем подложки."""
        far = self.scene.middle(self.view())
        return far if self.state["pos"] == "b" or self.mood in wild.MIRROR else self.thick() - far

    def portrait(self, key, kind):
        look = self.state["sign"]
        if key[0] == "@":
            if kind == "ink":
                if key not in self.album.kept:
                    self.album.kept[key] = wild.block_ink(key)
                return self.album.kept[key]
            stamp = int(self.clock * 30) if key == "@clock" or key == "@media" and self.level > .02 else self.full
            if self.album.kept.get((key, "live"), (None,))[0] != stamp:
                self.album.kept[key, "live"] = stamp, self.block_face(key)
            return self.album.kept[key, "live"][1]
        item = self.item(key)
        if not item or kind == "real":
            return self.album.get(item, False) if item else None
        if kind == "ink":
            return self.turner.flat(self.album, item, ("sign", "line", "#FFFFFF", False) if look else "ink", "ink")
        return self.turner.flat(self.album, item, self.kind(True))

    def stage(self, p):
        v = self.view()
        self.staged = self.clock
        net = self.spot(v.left - 20, self.base(), v.right - v.left + 40, self.thick())
        p.fillRect(net, QColor(0, 0, 0, 1))                      # невидимо, но ловит мышь: щелчок мимо значка не проваливается в окно под доком
        top = self.state["pos"] == "t"
        self.places = wild.stage(p, self.mood, self.scene, v, self.height(), self.base(), self.thick(), top)
        p.setOpacity(1)
        if self.row.hole is not None:
            self.gap(p)
        for key in v.keys:
            if key not in self.places:
                continue
            place, size = self.places[key]
            mine = self.run.get(key, [])
            if mine and self.mood != "dots":
                on = self.front in [w for w, _ in mine]
                p.setPen(QPen(QColor(0, 0, 0, 70), 1))
                p.setBrush(QColor(255, 255, 255, 255 if on else 165))
                wide = 12 if on else 4.6
                p.drawRoundedRect(QRectF(place.x() - wide / 2, max(place.y() - size / 2 - 7.6, self.base() + 1) if self.scene.flip else min(place.y() + size / 2 + 3, (self.base() + self.thick() if top else self.height() - self.base()) - 6), wide, 4.6), 2.3, 2.3)
            if mine and self.state["badge"]:
                self.badge(p, self.cell_box(key), mine)
        self.caption(p)
        self.deed_paint(p)

    def badge(self, p, box, mine):
        count = sum(win.count_in(title) for _, title in mine)
        if count:
            words = str(count) if count < 100 else "99+"
            wide = max(18.0, QFontMetricsF(face(11, 800)).horizontalAdvance(words) + 10)
            spot = QRectF(box.right() - wide * .72, box.top() - 5, wide, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#E5484D"))
            p.drawRoundedRect(spot, 9, 9)
            text(p, spot, words, 11, "#FFFFFF", 800)

    def gap(self, p):
        """Место, куда ляжет то, что несут."""
        row = self.row
        if row.hole < len(row.keys):
            left = (row.cells[row.keys[row.hole]].at or 0) - row.hole_size
        elif row.keys:
            last = row.cells[row.keys[-1]]
            left = (last.at or 0) + last.size + row.gap
        else:
            left = (self.length() - row.size) / 2
        k = min(1.0, row.hole_size / max(1.0, row.size + row.gap))
        box = self.spot(left, self.base() + (self.middle_() - row.size / 2 if self.scene else self.pad), row.size)
        box = box.adjusted(*(row.size * (1 - k) / 2 * s for s in (1, 1, -1, -1)))
        p.save()
        p.setOpacity(k)
        pen = QPen(QColor("#FFFFFF"), 1.8, Qt.CustomDashLine, Qt.RoundCap)
        pen.setDashPattern([3, 3.4])
        pen.setDashOffset(-self.clock * 9)
        p.setPen(pen)
        p.setBrush(QColor(255, 255, 255, 30))
        r = box.width() * .25
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), r, r)
        if self.coming:
            p.setOpacity(k * .55)
            pix = self.coming["pixmap"]
            p.drawPixmap(box.adjusted(5, 5, -5, -5), pix, QRectF(pix.rect()))
        p.restore()

    def icon(self, p, key, cell, box):
        state, power = self.state, self.state["power"] / 100
        up, flat = self.leap(key)
        p.save()
        born = cell.born * (2 - cell.born)
        foot = {"b": QPointF(box.center().x(), box.bottom()), "t": QPointF(box.center().x(), box.top()), "l": QPointF(box.left(), box.center().y()), "r": QPointF(box.right(), box.center().y())}[state["pos"]]
        a, b = (1 + flat) * born, (1 - flat) * born
        p.translate(foot)
        p.scale(*((b, a) if self.upright() else (a, b)))
        p.translate(-foot)
        if state["hover"] == "glow" and cell.near > .01:
            glow = QColor(255, 255, 255, round(70 * cell.near * power))
            p.setPen(Qt.NoPen)
            for grow in (9, 5, 2):
                p.setBrush(QColor(glow.red(), glow.green(), glow.blue(), glow.alpha() // 3))
                p.drawRoundedRect(box.adjusted(-grow, -grow, grow, grow), box.width() * .3, box.width() * .3)
        if key[0] == "@":
            if state["mono"]:
                p.setOpacity(.85)
            self.block_paint(p, box, key)
        else:
            pix, turn = self.turner.look(self.album, self.item(key), self.kind()) if self.item(key) else (None, None)
            if turn is not None and pix is not None:
                redraw.paint(p, box, pix, turn, self.devicePixelRatioF())
            elif pix is None:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 34))
                p.drawRoundedRect(box.adjusted(3, 3, -3, -3), box.width() * .25, box.width() * .25)
            else:
                pix = wild.fit(pix, box.width() * self.devicePixelRatioF())
                p.drawPixmap(box, pix, QRectF(pix.rect()))
        p.restore()
        if key in self.jumps and self.jumps[key][0] == "ring":
            t = min(1.0, (self.clock - self.jumps[key][1]) / 2.4)
            arc = box.adjusted(-4, -4, 4, 4)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 50), 3))
            p.drawEllipse(arc)
            p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(arc, 90 * 16, -round((1 - (1 - t) ** 2) * .96 * 360 * 16))
        if key in self.jumps and self.jumps[key][0] == "echo":
            echoes(p, box, (self.clock - self.jumps[key][1]) / TAKES["echo"], T["ac"])
        mine = self.run.get(key, [])
        if mine:
            self.mark(p, key, cell, mine)
        if state["badge"] and mine:
            self.badge(p, box, mine)

    def mark(self, p, key, cell, mine):
        """Что открыто: точка, черта или свечение у края. Окно впереди отмечено ярче."""
        kind, on = self.state["mark"], self.front in [w for w, _ in mine]
        middle, low = (cell.at or 0) + cell.size / 2, self.base() + 3
        tone = self.inked(255 if on else 150)
        p.setPen(Qt.NoPen)
        if kind == "glow":
            for wide, tall, share in ((.70, 7, .16), (.56, 5, .26), (.44, 3, 1.0)):
                c = QColor(T["ac"] if on else "#FFFFFF")
                c.setAlphaF(share * (1.0 if on else .55))
                p.setBrush(c)
                long = cell.size * wide
                p.drawRoundedRect(self.spot(middle - long / 2, low + (5 - tall) / 2, long, tall), tall / 2, tall / 2)
            return
        if kind == "frame":                                     # тонкий контур вокруг значка, у окна впереди цветной
            box, c = self.cell_box(key).adjusted(-2.5, -2.5, 2.5, 2.5), QColor(T["ac"]) if on else self.inked(120)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(c, 2.2 if on else 1.5))
            p.drawRoundedRect(box, box.width() * .29, box.width() * .29)
            p.setPen(Qt.NoPen)
            return
        p.setBrush(tone)
        if kind == "bar":
            long = cell.size * (.38 if on else .2)
            p.drawRoundedRect(self.spot(middle - long / 2, low + .5, long, 3.6), 1.8, 1.8)
        else:
            count = min(3, len(mine))
            for n in range(count):
                p.drawEllipse(self.spot(middle - 2.3 + (n - (count - 1) / 2) * 7, low, 4.6))

    def caption(self, p):
        key = self.dwell
        if not key or not self.state["name"] or self.drag or self.preview.isVisible() and self.preview.key == key or self.row.hot < .3:
            return
        words = self.name(key)
        if not words:
            return
        size = QFontMetricsF(face(13, 600))
        words = size.elidedText(words, Qt.ElideRight, 200)
        wide, box = size.horizontalAdvance(words) + 26, self.cell_box(key)
        pos = self.state["pos"]
        pill = QRectF(box.center().x() - wide / 2, box.top() - 42, wide, 30) if pos == "b" else QRectF(box.center().x() - wide / 2, box.bottom() + 12, wide, 30) if pos == "t" else QRectF(box.right() + 12 if pos == "l" else box.left() - 12 - wide, box.center().y() - 15, wide, 30)
        pill.moveLeft(max(4.0, min(self.width() - wide - 4, pill.left())))
        p.setOpacity(self.row.hot)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 19, 22, 232))
        p.drawRoundedRect(pill, 15, 15)
        text(p, pill, words, 13, "#FFFFFF", 600)
        p.setOpacity(1)

    def deed_paint(self, p):
        if not self.deeds or not self.coming:
            return
        boxes = self.deed_boxes()
        rows = self.deeds if len(boxes) > 1 or self.deed_t >= .05 else [("Действия", "wand", "")]
        for n, (box, (words, icon, _)) in enumerate(zip(boxes, rows)):
            hot = n == self.deed
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if hot else QColor(20, 19, 22, 235))
            p.drawRoundedRect(box, min(box.width(), box.height()) / 2, min(box.width(), box.height()) / 2)
            ink = T["on"] if hot else "#FFFFFF"
            art.sign(p, icon, QRectF(box.left() + 14, box.center().y() - 8.5, 17, 17), ink)
            text(p, box.adjusted(38, 0, -8, 0), words, 12.5, ink, 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)

    def farewell(self):
        self.alive = False
        self.timer.stop()
        for one in (self.preview, self.fan, self.ghost, self):
            one.hide()
            one.deleteLater()
