"""Лента загрузок: строки едут, появляются и уходят плавно, кнопки прямо на строке, порядок — мышью."""
import math
import time

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from .. import pace
from ..loader import card
from ..parts import font
from ..screenrec.tiles import icon as draw
from ..toolparts import painter
from ..widgets import T, reduced_motion
from . import kind_of
from .archive import weight

ROW = 80
BUSY = ("search", "meta", "wait", "check", "load")  # стадии, где полоса живая
SEARCH = "#6D7BD8"
LEFT = Qt.AlignLeft | Qt.AlignVCenter
RIGHT = Qt.AlignRight | Qt.AlignVCenter


def spell(seconds):
    """«4 мин», «1 ч 20 мин»; пусто — не посчитать."""
    if seconds is None or seconds > 30 * 86400:
        return ""
    seconds = int(seconds)
    if seconds >= 86400:
        return f"{seconds // 86400} д {seconds % 86400 // 3600} ч"
    if seconds >= 3600:
        return f"{seconds // 3600} ч {seconds % 3600 // 60} мин"
    return f"{-(-seconds // 60)} мин" if seconds > 90 else f"{max(1, seconds)} с"


def mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb(), b.getRgb())))


def clear(colour, alpha):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


def words(item, place=0):
    """(подпись, плохо ли). Одна мысль: что сейчас и сколько осталось."""
    if item.error:
        return item.error, True
    if item.held:
        return ("Выбери, что скачать" if item.has_info else "Жду список файлов"), False
    got = f"{weight(item.done)} из {weight(item.size)}" if item.has_info else ""
    if item.finished:
        parts = [weight(item.size)]
        if item.paused:
            parts.append("не раздаётся")
        elif item.up >= 1024:
            parts.append(f"раздаю {weight(item.up)}/с")
        return "  ·  ".join(parts), False
    if item.paused:
        return "  ·  ".join(x for x in ("Пауза", got) if x), False
    if item.queued:
        return "  ·  ".join(x for x in (f"В очереди, {place}-я" if place else "В очереди", got) if x), False
    if item.stage == "load":
        left = spell(item.eta)
        return "  ·  ".join(x for x in (f"Осталось {left}" if left else "Качаю", got) if x), False
    return {"check": f"Проверяю, что уже скачано  ·  {item.progress * 100:.0f}%", "search": "Ищу участников раздачи",
            "meta": "Узнаю, что внутри", "wait": f"Жду данные  ·  участников {item.peers}"}.get(item.stage, item.state), False


class Row:
    """Состояние одной строки на экране."""

    def __init__(self, item, y):
        self.item, self.y, self.goal = item, float(y), float(y)
        self.seen, self.hover, self.chosen, self.lift = 0.0, 0.0, 0.0, 0.0
        self.share, self.gone, self.party, self.place = item.progress, False, 0.0, 0


class Rows(QWidget):
    picked = Signal(str)            # выбрали одну
    many = Signal()                 # набор выбранных поменялся
    opened = Signal(str)
    menu = Signal(str, object)
    act = Signal(str, str)          # кнопка на строке: (что, ключ)
    moved = Signal(list)            # новый порядок ключей
    KEYS = 34

    def __init__(self):
        super().__init__()
        self.items, self.rows, self.chosen, self.anchor = [], {}, set(), ""
        self.current_ = ""
        self.note, self.coming = "", ""     # coming — строка, которую пока рисует «пыльца»
        self.movable, self.fresh = True, True
        self.over, self.key_over, self.pull, self.held = "", "", None, ""
        self.tip_lift, self.spot = 0, QRect()
        self.last = time.monotonic()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Загрузки")
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)

    # --- данные ---
    @property
    def current(self):
        return self.current_

    @current.setter
    def current(self, key):
        self.current_ = key
        self.chosen = {key} if key else set()
        self.anchor = key
        self.wake()

    def set(self, items):
        self.items = items
        keys = [i.key for i in items]
        waiting = [i.key for i in items if i.queued]
        for n, item in enumerate(items):
            row = self.rows.get(item.key)
            if row is None or row.gone:
                row = self.rows[item.key] = Row(item, n * ROW)
                row.seen = 1.0 if self.fresh or not self.isVisible() else 0.0
            elif item.finished and not row.item.finished and not reduced_motion():
                row.party = time.monotonic()
            row.item, row.goal = item, float(n * ROW)
            row.place = waiting.index(item.key) + 1 if item.queued else 0
        self.fresh = False
        for key, row in list(self.rows.items()):
            if key not in keys:
                row.gone = True
                if not self.isVisible() or reduced_motion():
                    del self.rows[key]
        self.chosen &= set(keys)
        self.setMinimumHeight(max(1, len(items) * ROW + 84))      # запас: последняя строка поднимается над кнопками
        self.wake()

    # --- движение ---
    def wake(self):
        if self.isVisible() and not self.clock.isActive():
            self.last = time.monotonic()
            self.clock.start()
        self.update()

    def step(self):
        now = time.monotonic()
        passed, self.last = min(.05, now - self.last), now
        still, moving = reduced_motion(), False
        near = lambda speed: 1.0 if still else 1 - math.exp(-passed * speed)
        for key, row in list(self.rows.items()):
            goals = (("y", row.goal, 14), ("seen", 0.0 if row.gone else 1.0, 11), ("hover", float(self.over == key and not row.gone), 18),
                     ("chosen", float(key in self.chosen), 18), ("lift", float(key == self.held), 18), ("share", row.item.progress, 5))
            for name, goal, speed in goals:
                if name == "y" and key == self.held:
                    continue
                now_ = getattr(row, name)
                if abs(goal - now_) > (.3 if name == "y" else .0008):
                    setattr(row, name, now_ + (goal - now_) * near(speed))
                    moving = True
                else:
                    setattr(row, name, goal)
            if row.gone and row.seen <= .02:
                del self.rows[key]
            moving |= bool(row.party and now - row.party < 1)
        if not moving and self.held == "" and not any(i.stage in BUSY and not i.held for i in self.items):
            self.clock.stop()
        self.update()

    def showEvent(self, _):
        self.wake()

    def hideEvent(self, _):
        self.clock.stop()

    # --- места ---
    def box(self, row):
        return QRectF(6, row.y + 3, self.width() - 12, ROW - 10)

    def at(self, y):
        n = int(y // ROW)
        return self.items[n] if 0 <= n < len(self.items) else None

    def keys_of(self, item):
        """Кнопки строки: [(что, значок, подсказка)]."""
        if item.held:
            first = ("files", "check", "Выбрать файлы")
        elif item.finished:
            first = ("open", "play" if kind_of(item.name) == "player" else "right", "Открыть")
        elif item.paused or item.error:
            first = ("resume", "play", "Продолжить")
        else:
            first = ("pause", "pause", "Пауза")
        return [first, ("folder", "folder", "Показать в папке"), ("remove", "trash", "Убрать")]

    def key_box(self, row, n):
        box = self.box(row)
        return QRectF(box.right() - 14 - 3 * self.KEYS - 4 + n * (self.KEYS + 2), box.center().y() - self.KEYS / 2, self.KEYS, self.KEYS)

    def button_at(self, at):
        row = self.rows.get(self.over)
        if row:
            for n, (what, _, tip) in enumerate(self.keys_of(row.item)):
                if self.key_box(row, n).adjusted(-1, -4, 1, 4).contains(at):
                    return what, tip, self.key_box(row, n)
        return "", "", QRectF()

    def tip_rect(self):
        return self.spot

    # --- мышь ---
    def mouseMoveEvent(self, event):
        at = event.position()
        if self.pull and not self.held and event.buttons() & Qt.LeftButton and self.movable and len(self.items) > 1:
            if (at - self.pull[1]).manhattanLength() > QApplication.startDragDistance():
                item = next((i for i in self.items if i.key == self.pull[0]), None)
                if item and not item.finished:
                    self.held = self.pull[0]
                    self.setCursor(Qt.ClosedHandCursor)
        if self.held:
            row = self.rows[self.held]
            row.y = max(-10.0, min((len(self.items) - 1) * ROW + 10.0, at.y() - self.pull[2]))
            here, order = self.items.index(row.item), list(self.items)
            open_ = sum(not i.finished for i in order)
            to = max(0, min(open_ - 1, round(row.y / ROW)))
            if to != here:
                order.insert(to, order.pop(here))
                self.items = order
                for n, item in enumerate(order):
                    self.rows[item.key].goal = float(n * ROW)
            return self.wake()
        item = self.at(at.y())
        over = item.key if item else ""
        if over != self.over:
            self.over = over
            self.wake()
        what, tip, box = self.button_at(at)
        if what != self.key_over:
            self.key_over = what
            self.setToolTip(tip)
            self.spot = box.toRect()
            self.tip_lift = self.height() - self.spot.bottom()
            self.setCursor(Qt.PointingHandCursor if what else Qt.ArrowCursor)
            self.wake()

    def leaveEvent(self, _):
        if not self.held:
            self.over = self.key_over = ""
            self.wake()

    def mousePressEvent(self, event):
        self.setFocus()
        at, item = event.position(), self.at(event.position().y())
        if not item:
            if self.chosen:
                self.current = ""
                self.many.emit()
            return
        if self.button_at(at)[0] and event.button() == Qt.LeftButton:
            return
        marks = event.modifiers()
        if event.button() == Qt.RightButton:
            if item.key not in self.chosen:
                self.current = item.key
                self.picked.emit(item.key)
            return self.menu.emit(item.key, event.globalPosition().toPoint())
        if marks & Qt.ShiftModifier and self.anchor:
            keys = [i.key for i in self.items]
            a, b = sorted((keys.index(self.anchor) if self.anchor in keys else 0, keys.index(item.key)))
            self.chosen, self.current_ = set(keys[a:b + 1]), item.key
            self.many.emit()
        elif marks & (Qt.ControlModifier | Qt.MetaModifier):
            self.chosen ^= {item.key}
            self.current_ = item.key if item.key in self.chosen else next(iter(self.chosen), "")
            self.anchor = item.key
            self.many.emit()
        else:
            self.pull = item.key, at, at.y() - self.rows[item.key].y
            self.current = item.key
            self.picked.emit(item.key)
        self.wake()

    def mouseReleaseEvent(self, event):
        held, self.held, self.pull = self.held, "", None
        if held:
            self.setCursor(Qt.ArrowCursor)
            self.moved.emit([i.key for i in self.items if not i.finished])
            return self.wake()
        if event.button() == Qt.LeftButton:
            what = self.button_at(event.position())[0]
            if what:
                self.act.emit(what, self.over)

    def mouseDoubleClickEvent(self, event):
        item = self.at(event.position().y())
        if item and not self.button_at(event.position())[0]:
            self.opened.emit(item.key)

    def keyPressEvent(self, event):
        keys = [i.key for i in self.items]
        if event.key() in (Qt.Key_Up, Qt.Key_Down) and keys:
            here = keys.index(self.current_) if self.current_ in keys else -1
            to = max(0, min(len(keys) - 1, here + (1 if event.key() == Qt.Key_Down else -1)))
            self.current = keys[to]
            return self.picked.emit(keys[to])
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.current_:
            return self.opened.emit(self.current_)
        if event.key() == Qt.Key_A and event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            self.chosen = set(keys)
            self.current_ = self.current_ or (keys[0] if keys else "")
            self.many.emit()
            return self.wake()
        if event.key() == Qt.Key_Escape and self.chosen:
            self.current = ""
            return self.many.emit()
        super().keyPressEvent(event)

    # --- рисование ---
    def paintEvent(self, event):
        p, seen = painter(self), QRectF(event.rect()).adjusted(0, -20, 0, 20)
        if not self.items and not self.rows:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(13, False))
            return p.drawText(QRectF(0, 0, self.width(), 90), Qt.AlignCenter, self.note)
        for key, row in sorted(self.rows.items(), key=lambda one: (one[0] == self.held, one[1].gone is False)):
            if key != self.coming and self.box(row).intersects(seen):
                p.save()
                p.setOpacity(row.seen)
                if row.seen < 1:
                    middle, k = self.box(row).center(), .96 + .04 * row.seen
                    p.translate(middle)
                    p.scale(k, k)
                    p.translate(-middle)
                self.paint_row(p, row, self.box(row))
                p.restore()

    def paint_row(self, p, row, box):
        item = row.item
        if row.lift > .01:
            p.setPen(Qt.NoPen)
            for grow in (16, 11, 6):
                p.setBrush(QColor(0, 0, 0, round(16 * row.lift)))
                p.drawRoundedRect(box.adjusted(-grow, -grow + 6, grow, grow + 6), 20 + grow, 20 + grow)
        card(p, box, 20)
        glow = max(row.hover * .045, row.lift * .07)
        if glow > .002:
            p.setPen(Qt.NoPen)
            p.setBrush(clear(T["fg"], glow))
            p.drawRoundedRect(box, 20, 20)
        if row.chosen > .02:                    # эталон: тонкий контур вполсилы, без заливки
            p.setPen(QPen(clear(T["ac"], .58 * row.chosen), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.8, .8, -.8, -.8), 19.2, 19.2)
        idle = item.paused or item.queued or item.held
        mark = "close" if item.error else "check" if item.finished else "timer" if item.queued else "pause" if idle else \
            "probe" if item.stage in ("search", "meta", "check") else "arrow_down"
        colour = QColor(T["bad"] if item.error else T["ok"] if item.finished else T["mu"] if idle else SEARCH if mark == "probe" else T["ac"])
        tile = QRectF(box.left() + 14, box.center().y() - 20, 40, 40)
        party = time.monotonic() - row.party if row.party else 9
        if party < .9:                          # докачалось: от значка расходится круг
            t = party / .9
            p.setPen(Qt.NoPen)
            p.setBrush(clear(T["ok"], .34 * (1 - t) ** 2))
            grow = 26 * (1 - (1 - t) ** 3)
            p.drawRoundedRect(tile.adjusted(-grow, -grow, grow, grow), 13 + grow, 13 + grow)
        p.setPen(Qt.NoPen)
        p.setBrush(clear(colour, .17))
        p.drawRoundedRect(tile, 13, 13)
        pop = 1 + .35 * math.sin(min(1.0, party / .45) * math.pi) if party < .45 else 1
        draw(p, mark, tile.center(), colour, 20 * pop)
        side, keys = 104, 3 * self.KEYS + 20
        room = box.width() - 66 - 18 - (side + (keys - side + 14) * row.hover)
        left, bar = box.left() + 66, not item.finished
        top = box.top() + (12 if bar else 16)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(left, top, room, 20), LEFT, p.fontMetrics().elidedText(item.name, Qt.ElideMiddle, int(room)))
        line, bad = words(item, row.place)
        p.setPen(QColor(T["bad" if bad else "mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(left, top + 20, room, 16), LEFT, p.fontMetrics().elidedText(line, Qt.ElideRight, int(room)))
        if bar:
            track = QRectF(left, box.bottom() - 17, room, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(track, 2.5, 2.5)
            filled = QRectF(track.left(), track.top(), max(5.0, track.width() * row.share), 5)
            if row.share > 0:
                p.setBrush(QColor(T["mu" if idle else "bad" if item.error else "ac"]))
                p.drawRoundedRect(filled, 2.5, 2.5)
            if not idle and not item.error:
                self.paint_stage(p, item.stage, track, filled)
        right = QRectF(box.right() - side - 16, top - 1, side, 22)
        if row.hover < .98:
            p.save()
            p.setOpacity(p.opacity() * (1 - row.hover))
            p.translate(-10 * row.hover, 0)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(15))
            if item.finished:
                p.setPen(QColor(T["ok"]))
                p.setFont(font(12))
                p.drawText(QRectF(right.left(), box.top(), side, box.height()), RIGHT, "Готово")
            elif item.has_info:
                p.drawText(right, RIGHT, f"{int(row.share * 100)}%")
                if item.stage == "load" and not idle:
                    p.setPen(QColor(T["mu"]))
                    p.setFont(font(11, False))
                    p.drawText(right.translated(0, 21), RIGHT, f"{weight(item.down)}/с")
            p.restore()
        if row.hover > .02:
            for n, (what, sign, _) in enumerate(self.keys_of(item)):
                show = max(0.0, min(1.0, row.hover * 1.5 - n * .16))
                spot = self.key_box(row, n).translated(12 * (1 - show), 0)
                hot = self.key_over == what and self.over == item.key
                p.save()
                p.setOpacity(p.opacity() * show)
                p.setPen(Qt.NoPen)
                p.setBrush(mix(T["soft"], T["bad"] if what == "remove" else T["ac"], .24 if hot else 0))
                p.drawEllipse(spot)
                draw(p, sign, spot.center(), T["bad"] if hot and what == "remove" else T["ac"] if hot else T["fg"], 17)
                p.restore()

    def paint_stage(self, p, stage, track, filled):
        """Ищу — бегунок ходит туда-сюда; жду — полоса дышит; качаю — по скачанному бежит блик;
        проверяю — луч проходит всю дорожку слева направо."""
        if stage not in BUSY or reduced_motion():
            return
        now, high = time.monotonic(), track.height()
        p.save()
        p.setPen(Qt.NoPen)
        if stage in ("search", "meta", "check"):
            swing = now * .55 % 2
            share = (now * .6) % 1 if stage == "check" else .5 - .5 * math.cos(swing * math.pi)
            wide = track.width() * .18
            left = track.left() + (track.width() - wide) * share
            fade = QLinearGradient(left, 0, left + wide, 0)
            for stop, alpha in ((0, 0), (.5, 1), (1, 0)):
                fade.setColorAt(stop, clear(SEARCH, alpha))
            p.setBrush(fade)
            p.drawRoundedRect(QRectF(left, track.top(), wide, high), 2.5, 2.5)
        elif stage == "wait":
            p.setBrush(clear(T["ac"], .12 + .2 * (.5 - .5 * math.cos(now * 3))))
            p.drawRoundedRect(track, 2.5, 2.5)
        else:
            clip = QPainterPath()
            clip.addRoundedRect(filled, 2.5, 2.5)
            p.setClipPath(clip, Qt.IntersectClip)
            x = filled.left() - 80 + (now / 1.9 % 1) * (filled.width() + 80)
            light = QLinearGradient(x, 0, x + 80, 0)
            for stop, alpha in ((0, 0), (.5, .5), (1, 0)):
                light.setColorAt(stop, QColor(255, 255, 255, round(255 * alpha)))
            p.fillRect(QRectF(x, filled.top(), 80, high), light)
        p.restore()
