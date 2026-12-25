"""Полотно аудиоредактора: лента из кусков или две дорожки, «Голос» и «Музыка»."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..studio import text
from ..toolparts import painter, stamp
from ..voiceparts import fill
from ..widgets import T
from . import model

RULER = (.1, .2, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800)
LEFT = Qt.AlignLeft | Qt.AlignVCenter
TOP, FOOT, EDGE, BAR, ROUND = 32, 26, 12, 4, 18
CLOSEST = .5                    # с: ближе не приближаем


def bluish():
    """Голос другим цветом, чем музыка: их не спутать."""
    return QColor("#8FB8FF" if QColor(T["bg"]).lightness() < 128 else "#3E74D8")


class Board(QWidget):
    picked = Signal(int)            # выбрали кусок; -1 — ничего
    edited = Signal()               # правка идёт под рукой
    settled = Signal()              # отпустили: можно запоминать для отмены
    seeked = Signal(float, bool)    # полоску поставили; отпустили ли мышь
    asked = Signal(str)             # пустая дорожка просит звук: "tape" или "music"

    def __init__(self, parent):
        super().__init__(parent)
        self.state, self.duo, self.sel = model.blank(), False, -1
        self.base_of, self.name_of = lambda src, noise=None: None, lambda src: ""
        self.head, self.range = 0.0, None
        self.left, self.right, self.long = 0.0, 1.0, 0.0
        self.held, self.hover, self.locked, self.ghost = None, None, False, 0.0
        self.tops = {}                  # дорожка → самое громкое место: тихая запись тоже видна во всю высоту
        self.version, self.made, self.line = 0, None, None      # made: (ключ, полотно, играющее полотно)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Волна: щелчок ставит полоску, стрелки двигают её")

    # --- что показываем ---
    def touch(self):
        """Правка поменялась: перерисовать волну и держать приближение в границах."""
        self.version += 1
        self.line = None
        self.tops = {}
        now = model.total(self.state, self.duo)
        if self.held is None or self.held["k"] in ("head", "range"):
            whole = self.right - self.left >= self.long - .01 or self.long == 0
            self.long = now
            self.look(0.0, now) if whole else self.look(self.left, self.right)
        else:
            self.long = now
        self.update()

    def foot(self):
        """Под лентой подписи кусков, под дорожками только полоска приближения."""
        return 12 if self.duo else FOOT

    def lanes(self):
        """[(что, верх, высота)]"""
        room = self.height() - TOP - self.foot()
        if not self.duo:
            return [("tape", TOP, room)]
        one = (room - 12) * .46
        return [("tape", TOP, one), ("music", TOP + one + 12, room - 12 - one)]

    def x(self, second):
        return EDGE + (self.width() - 2 * EDGE) * (second - self.left) / max(self.right - self.left, 1e-6)

    def value(self, x):
        return self.left + (x - EDGE) / max(1, self.width() - 2 * EDGE) * (self.right - self.left)

    def scale(self):
        return (self.width() - 2 * EDGE) / max(self.right - self.left, 1e-6)

    def zoomed(self):
        return self.right - self.left < self.long - .01

    def look(self, left, right):
        most = max(self.long, .2)
        span = min(max(right - left, min(CLOSEST, most)), most)
        left = min(max(left, 0.0), most - span)
        if (left, left + span) != (self.left, self.right):
            self.left, self.right = left, left + span
            self.update()

    def zoom(self, factor, x=None):
        """Приблизить; точка под мышкой или полоска остаётся на месте."""
        at = self.value(x) if x is not None else self.head if self.left <= self.head <= self.right else (self.left + self.right) / 2
        span = min(max((self.right - self.left) / factor, CLOSEST), max(self.long, .2))
        share = (at - self.left) / max(self.right - self.left, 1e-6)
        self.look(at - share * span, at - share * span + span)

    def whole(self):
        self.look(0.0, self.long)

    def follow(self):
        """Приближено, а полоска ушла за край: перелистнуть, как страницу."""
        if self.zoomed() and not self.held and not self.left <= self.head <= self.right:
            span = self.right - self.left
            self.look(self.head - span * .06, self.head - span * .06 + span)

    def blocks(self):
        """[(дорожка, номер, кусок, начало, рамка)]"""
        out = []
        for lane, y, h in self.lanes():
            if lane == "tape":
                for n, (at, p) in enumerate(model.starts(self.state, self.duo)):
                    out.append((lane, n, p, at, QRectF(self.x(at) + 1.2, y, max(2.0, model.long(p) * self.scale() - 2.4), h)))
            elif self.state["music"]:
                p = self.state["music"]
                out.append((lane, 0, p, p["at"], QRectF(self.x(p["at"]) + 1.2, y, max(2.0, model.long(p) * self.scale() - 2.4), h)))
        return out

    # --- за что берёмся ---
    def knobs(self, p, box):
        fi, fo = model.fades(p)
        k = self.scale()
        return (QPointF(min(max(box.left() + fi * k, box.left() + 13), box.right() - 13), box.top() + 13),
                QPointF(max(min(box.right() - fo * k, box.right() - 13), box.left() + 13), box.top() + 13))

    def gain_y(self, p, box):
        return box.bottom() - box.height() * min(1.0, p["g"] / model.LOUDEST)

    def under(self, at):
        if at.y() < TOP - 2:
            return {"k": "head"}
        if self.zoomed() and at.y() > self.height() - 9:
            return {"k": "map"}
        found = [b for b in self.blocks() if b[4].adjusted(-1.3, 0, 1.3, 0).contains(at)]
        if not found:
            empty = next((lane for lane, y, h in self.lanes() if y <= at.y() <= y + h and not self.state[lane]), None) if self.duo else None
            return {"k": "ask", "of": empty} if empty else {"k": "head"}
        lane, n, p, _, box = found[0]
        chosen = lane == "music" or not self.duo and n == self.sel
        if chosen and box.width() > 44:
            for name, spot in zip(("fi", "fo"), self.knobs(p, box)):
                if abs(at.x() - spot.x()) < 11 and abs(at.y() - spot.y()) < 12:
                    return {"k": name, "lane": lane, "n": n}
        if chosen and at.x() - box.left() < 9:
            return {"k": "a", "lane": lane, "n": n}
        if chosen and box.right() - at.x() < 9:
            return {"k": "b", "lane": lane, "n": n}
        if chosen and not self.duo and abs(at.y() - self.gain_y(p, box)) < 8 and box.width() > 90:
            return {"k": "g", "lane": lane, "n": n}
        return {"k": "body", "lane": lane, "n": n}

    CURSORS = {"fi": Qt.SizeHorCursor, "fo": Qt.SizeHorCursor, "a": Qt.SizeHorCursor, "b": Qt.SizeHorCursor, "g": Qt.SizeVerCursor, "map": Qt.OpenHandCursor, "ask": Qt.PointingHandCursor}
    HINTS = {"fi": "Плавный вход", "fo": "Плавный выход", "g": "Громкость куска", "body": "", "a": "Начало куска", "b": "Конец куска"}

    def piece(self, spot):
        return self.state["music"] if spot["lane"] == "music" else self.state["tape"][spot["n"]]

    def mousePressEvent(self, event):
        if self.locked or event.button() != Qt.LeftButton:
            return
        self.setFocus()
        at = event.position()
        spot = self.under(at)
        if spot["k"] == "ask":
            return self.asked.emit(spot["of"])
        self.held = {**spot, "at": at, "moved": False, "scale": self.scale(), "value": self.value(at.x())}
        if spot["k"] == "body" and not self.duo and (len(self.state["tape"]) == 1 or event.modifiers() & Qt.ShiftModifier):
            self.held["k"] = "range"            # один кусок таскать некуда: рукой выделяют отрезок
        if "lane" in spot:
            self.held["was"] = dict(self.piece(spot))
            self.held["lead"] = self.state["lead"]
        if self.held["k"] == "head":
            self.put_head(self.value(at.x()), False)
        elif self.held["k"] == "map":
            self.slide_map(at.x())

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.held is None:
            self.hover = self.under(at)
            busy = self.duo and self.hover["k"] == "body"
            self.setCursor(self.CURSORS.get(self.hover["k"], Qt.OpenHandCursor if busy else Qt.ArrowCursor))
            self.setToolTip(self.HINTS.get(self.hover["k"], ""))
            return
        held = self.held
        if held["k"] == "head":
            return self.put_head(self.value(at.x()), False)
        if held["k"] == "map":
            return self.slide_map(at.x())
        dx, dy = at.x() - held["at"].x(), at.y() - held["at"].y()
        if not held["moved"] and abs(dx) + abs(dy) < 5:
            return
        held["moved"] = True
        by = dx / held["scale"]
        if held["k"] == "range":
            a, b = sorted((held["value"], self.value(at.x())))
            self.range = max(0.0, a), min(self.long, b)
            return self.update()
        p, was = self.piece(held), held["was"]
        wide = self.wide(p)
        if held["k"] == "fi":
            p["fi"] = min(max(was["fi"] + by, 0.0), model.long(p) - p["fo"])
        elif held["k"] == "fo":
            p["fo"] = min(max(was["fo"] - by, 0.0), model.long(p) - p["fi"])
        elif held["k"] == "g":
            box = next(b[4] for b in self.blocks() if b[1] == held["n"] and b[0] == held["lane"])
            p["g"] = round(min(max((box.bottom() - at.y()) / box.height() * model.LOUDEST, 0.0), model.LOUDEST), 2)
            if abs(p["g"] - 1) < .03:
                p["g"] = 1.0
        elif held["k"] == "a":
            p["a"] = min(max(was["a"] + by, 0.0), p["b"] - model.LEAST)
            if held["lane"] == "music":              # правый край музыки стоит на месте
                p["at"] = max(0.0, was["at"] + p["a"] - was["a"])
        elif held["k"] == "b":
            p["b"] = max(min(was["b"] + by, wide), p["a"] + model.LEAST)
        elif self.duo:
            if held["lane"] == "music":
                p["at"] = max(0.0, was["at"] + by)
            else:
                self.state["lead"] = max(0.0, held["lead"] + by)
        else:
            self.carry(dx)
        self.range = None
        self.touch()
        self.edited.emit()

    def wide(self, p):
        """До какой секунды исходника можно растянуть кусок. Тишину можно тянуть сколько угодно."""
        base = self.base_of(p["src"]) if p["src"] else None
        return 600.0 if not p["src"] else len(base.sound) / model.RATE if base else p["b"]

    def carry(self, dx):
        """Кусок едет за рукой, соседи расступаются."""
        held, tape = self.held, self.state["tape"]
        self.ghost = dx
        n = held["n"]
        boxes = [b[4] for b in self.blocks()]
        middle = boxes[n].center().x() + dx
        to = sum(1 for k, box in enumerate(boxes) if k != n and box.center().x() < middle)
        if to != n:
            before = boxes[n].left()
            tape.insert(to, tape.pop(n))
            held["n"] = self.sel = to
            shift = self.blocks()[to][4].left() - before
            held["at"] = QPointF(held["at"].x() + shift, held["at"].y())
            self.ghost = dx - shift

    def mouseReleaseEvent(self, event):
        held, self.held, self.ghost = self.held, None, 0.0
        if held is None:
            return
        second = self.value(event.position().x())
        if held["k"] in ("head", "map"):
            if held["k"] == "head":
                self.put_head(second, True)
            return
        if held["moved"]:
            if held["k"] == "range":
                if self.range and self.range[1] - self.range[0] < .02:
                    self.range = None
                self.put_head(self.range[0] if self.range else second, True)
                self.picked.emit(self.sel)
            else:
                self.touch()
                self.picked.emit(self.sel)
                self.settled.emit()
            return
        self.range = None
        if not self.duo:
            self.sel = held["n"]
        self.put_head(second, True)
        self.picked.emit(self.sel)
        self.update()

    def mouseDoubleClickEvent(self, event):
        if event.position().y() < TOP:
            self.whole()

    def wheelEvent(self, event):
        turn = event.angleDelta()
        if event.modifiers() & Qt.ShiftModifier or abs(turn.x()) > abs(turn.y()):
            shift = -(turn.x() or turn.y()) / 120 * (self.right - self.left) * .12
            self.look(self.left + shift, self.right + shift)
        else:
            self.zoom(1.25 ** (turn.y() / 120), event.position().x())
        event.accept()

    def leaveEvent(self, _):
        self.hover = None

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step or self.locked:
            return super().keyPressEvent(event)
        self.put_head(self.head + step * (1.0 if event.modifiers() & Qt.ControlModifier else .1), True)
        self.follow()

    def put_head(self, second, done):
        self.head = min(max(second, 0.0), self.long)
        self.update()
        self.seeked.emit(self.head, done)

    def slide_map(self, x):
        middle = (x - EDGE) / max(1, self.width() - 2 * EDGE) * self.long
        span = self.right - self.left
        self.look(middle - span / 2, middle + span / 2)

    # --- вид ---
    def curve(self):
        """Громкость музыки под голосом; считается один раз на правку."""
        if self.line is None:
            self.line = model.duck_line(self.state, lambda src: self.base_of(src))
        return self.line

    def top(self, music):
        if music not in self.tops:
            pieces = [self.state["music"]] if music else self.state["tape"]
            bases = [self.base_of(p["src"], False) for p in pieces if p["src"]]
            self.tops[music] = max([float(np.quantile(b.peak[::7], .998)) for b in bases if b and b.peak is not None], default=1.0)
        return min(max(self.tops[music], .12), 1.0)

    def bars(self, p, at, box, clip):
        """Столбики волны внутри видимого: (x первого, высоты 0…1)."""
        first = max(0, int((clip[0] - box.left() - 4) // BAR))
        last = min(int((box.width() - 6) // BAR), int((clip[1] - box.left()) // BAR) + 1)
        if last <= first:
            return box.left(), np.zeros(0)
        per = BAR / self.scale()
        t = first * per
        base = self.base_of(p["src"], False if p is self.state["music"] else None)
        part = {**p, "a": p["a"] + t, "b": min(p["b"], p["a"] + last * per)}
        high = model.levels(base, part, last - first)
        when = (np.arange(first, last) + .5) * per
        high = high * model.envelope(p, when)
        if self.state["even"] and base is not None:
            high = np.minimum(1.0, high * model.lift(base, p))
        if self.duo:
            high = high * self.state["level" if p is self.state["music"] else "voice"]
            if p is self.state["music"] and self.state["ducks"]:
                line = self.curve()
                high = high * np.interp((when + at) * model.STEP, np.arange(len(line)), line)
        if not self.state["even"]:
            high = high / self.top(p is self.state["music"])
        return box.left() + 4 + first * BAR, np.minimum(1.0, high * .92)

    def canvas(self):
        """Волна всех кусков двумя картинками: обычная и цветом «уже сыграло». Перерисовываются только после правки."""
        ratio = self.devicePixelRatioF()
        key = (self.version, self.width(), self.height(), ratio, self.left, self.right, self.duo, T["bg"], T["ac"], T["card"], self.held["n"] if self.ghost and self.held else -1)
        if self.made and self.made[0] == key:
            return self.made[1:]
        size = self.size() * ratio
        images = []
        for _ in range(2):
            image = QImage(size, QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(ratio)
            image.fill(Qt.transparent)
            images.append(image)
        plain, hot = QPainter(images[0]), QPainter(images[1])
        for p_ in (plain, hot):
            p_.setRenderHint(QPainter.Antialiasing)
            p_.setPen(Qt.NoPen)
        for lane, n, p, at, box in self.blocks():
            if box.right() < 0 or box.left() > self.width() or self.ghost and self.held and self.held["n"] == n:
                continue
            self.paint_block(plain, hot, lane, p, at, box)
        plain.end()
        hot.end()
        self.made = (key, *images)
        return images

    def paint_block(self, plain, hot, lane, p, at, box):
        plain.setBrush(fill())
        plain.drawRoundedRect(box, min(ROUND, box.width() / 2), ROUND)
        middle, room = box.center().y(), box.height() / 2 - 8
        if not p["src"]:
            plain.setBrush(QColor(T["mu"]))
            if box.width() > 16:
                plain.drawRoundedRect(QRectF(box.left() + 8, middle - 1, box.width() - 16, 2), 1, 1)
            return
        x, high = self.bars(p, at, box, (0, self.width()))
        ink = bluish() if self.duo and lane == "tape" else QColor(T["fg"])
        for brush, colour in ((plain, ink), (hot, QColor(T["ac"]))):
            path = QPainterPath()
            for n, level in enumerate(high):
                size = max(1.2, float(level) * room)
                path.addRoundedRect(QRectF(x + n * BAR, middle - size, 2.6, size * 2), 1.3, 1.3)
            brush.fillPath(path, colour)

    def paintEvent(self, _):
        p = painter(self)
        self.paint_ruler(p)
        plain, hot = self.canvas()
        p.drawImage(0, 0, plain)
        edge = self.x(self.head)
        p.save()
        p.setClipRect(QRectF(0, 0, edge, self.height()))
        p.drawImage(0, 0, hot)
        p.restore()
        if self.duo:
            self.paint_duo(p)
        blocks = self.blocks()
        for lane, n, one, _, box in blocks:
            if self.ghost and self.held and self.held["n"] == n:
                continue
            self.paint_marks(p, lane, n, one, box)
        if self.range and not self.duo:
            a, b = self.x(self.range[0]), self.x(self.range[1])
            colour = QColor(T["ac"])
            colour.setAlphaF(.2)
            p.setPen(QPen(QColor(T["ac"]), 1.8))
            p.setBrush(colour)
            _, y, h = self.lanes()[0]
            p.drawRoundedRect(QRectF(a, y, max(2.0, b - a), h), 12, 12)
        if self.ghost and self.held:
            lane, n, one, at, box = blocks[self.held["n"]]
            moved = box.translated(self.ghost, 0)
            p.setPen(Qt.NoPen)
            for grow, alpha in ((10, 14), (5, 20)):
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(moved.adjusted(-grow, -grow + 6, grow, grow + 6), ROUND + grow, ROUND + grow)
            p.setPen(Qt.NoPen)
            self.paint_block(p, p, lane, one, at, moved)
            self.paint_marks(p, lane, n, one, moved)
        self.paint_head(p, edge)
        if self.zoomed():
            track = QRectF(EDGE, self.height() - 6, self.width() - 2 * EDGE, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(QColor(T["mu"]))
            p.drawRoundedRect(QRectF(track.left() + track.width() * self.left / self.long, track.top(), max(14.0, track.width() * (self.right - self.left) / self.long), 4), 2, 2)

    def paint_marks(self, p, lane, n, one, box):
        """Плавные края, рамка выбранного, громкость и подпись."""
        if box.right() < 0 or box.left() > self.width():
            return
        fi, fo = model.fades(one)
        k = self.scale()
        if fi or fo:
            veil = QColor(T["card"])
            veil.setAlphaF(.5)
            p.save()
            inside = QPainterPath()
            inside.addRoundedRect(box, min(ROUND, box.width() / 2), ROUND)
            p.setClipPath(inside, Qt.IntersectClip)
            for a, b in (((box.left(), box.left() + fi * k),) if fi else ()) + (((box.right(), box.right() - fo * k),) if fo else ()):
                shade = QPainterPath(QPointF(a, box.top()))
                shade.lineTo(b, box.top())
                shade.lineTo(a, box.bottom())
                p.fillPath(shade, veil)
            p.restore()
        chosen = not self.duo and n == self.sel
        if (chosen or self.duo and lane == "music") and box.width() > 24:
            if chosen:
                p.setPen(QPen(blend(T["card"], T["ac"], .8), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box, min(ROUND, box.width() / 2), ROUND)
            if box.width() > 44:
                for spot in self.knobs(one, box):
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(T["ac"]))
                    p.drawEllipse(spot, 7.5, 7.5)
                    p.setBrush(QColor("#FFFFFF"))
                    p.drawEllipse(spot, 2.6, 2.6)
            if chosen and box.width() > 90 and one["src"]:
                y = self.gain_y(one, box)
                p.setPen(QPen(QColor(T["ac"]), 1.8, Qt.DashLine, Qt.RoundCap))
                p.drawLine(QPointF(box.left() + 12, y), QPointF(box.right() - 12, y))
                tag = QRectF(min(max(box.center().x(), 40), self.width() - 40) - 26, y - 12, 52, 24)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(tag, 12, 12)
                text(p, tag, f"{one['g'] * 100:.0f}%", 11.5, T["on"], 700)
        if not self.duo and box.width() > 70:
            words = self.name_of(one["src"]) if one["src"] else "Тишина"
            left = max(box.left() + 8, 8)
            text(p, QRectF(left, box.bottom() + 5, max(10, min(box.right(), self.width()) - left - 6), 18), f"{words}  " + f"{model.long(one):.1f}".replace(".", ",") + " с", 11.5, T["mu"], 600, align=LEFT, elide=True)

    def paint_duo(self, p):
        for lane, y, h in self.lanes():
            sign, words = ("mic", "Голос") if lane == "tape" else ("music", "Музыка")
            tag = QRectF(EDGE + 8, y + h - 34, 92, 26)
            if not self.state[lane]:
                zone = QRectF(EDGE, y, self.width() - 2 * EDGE, h)
                p.setPen(QPen(QColor(T["mu"]), 1.8, Qt.DashLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(zone.adjusted(1, 1, -1, -1), ROUND, ROUND)
                c = zone.center()
                art.sign(p, sign, QRectF(c.x() - 12, c.y() - 27, 24, 24), T["ac"])
                text(p, QRectF(zone.left(), c.y() + 3, zone.width(), 22), "Добавить музыку" if lane == "music" else "Добавить голос", 14, T["fg"], 700)
                continue
            ground = QColor(T["card"])
            p.setPen(Qt.NoPen)
            p.setBrush(ground)
            p.drawRoundedRect(tag, 13, 13)
            art.sign(p, sign, QRectF(tag.left() + 10, tag.top() + 5, 16, 16), T["fg"])
            text(p, tag.adjusted(32, 0, -4, 0), words, 12, T["fg"], 700, align=LEFT)
        music = self.state["music"]
        if music and self.state["ducks"] and self.state["tape"]:
            box = next(b[4] for b in self.blocks() if b[0] == "music")
            line = self.curve()
            xs = np.arange(max(0.0, box.left()), min(self.width(), box.right()), 3.0)
            when = self.left + (xs - EDGE) / self.scale()
            high = np.interp(when * model.STEP, np.arange(len(line)), line)
            path = QPainterPath()
            for n, (x, level) in enumerate(zip(xs, high)):
                at = QPointF(x, box.bottom() - 8 - (box.height() - 22) * float(level))
                path.lineTo(at) if n else path.moveTo(at)
            p.setBrush(Qt.NoBrush)
            for ink, wide in ((T["card"], 6), (T["ac"], 2)):      # ободок отделяет линию от волны того же цвета
                p.setPen(QPen(QColor(ink), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)

    def paint_ruler(self, p):
        span = self.right - self.left
        step = next((s for s in RULER if s / max(span, 1e-6) * self.width() >= 74), RULER[-1])
        first = int(self.left / step)
        for n in range(first, int(self.right / step) + 2):
            x = self.x(n * step)
            if not EDGE - 2 <= x <= self.width() - EDGE + 2:
                continue
            p.setPen(QPen(QColor(T["mu"]), 1.2))
            p.drawLine(QPointF(x, TOP - 9), QPointF(x, TOP - 5))
            words = stamp(n * step)
            wide = 60
            text(p, QRectF(min(max(x - wide / 2, 0), self.width() - wide), 2, wide, 18), words if step < 1 else words[:-2], 11, T["mu"], 600)

    def paint_head(self, p, x):
        if not -8 <= x <= self.width() + 8:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(x - 1, TOP - 12, 2, self.height() - TOP - self.foot() + 14), 1, 1)
        p.drawEllipse(QPointF(x, TOP - 12), 6, 6)
