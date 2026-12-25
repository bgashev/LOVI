"""Полотно «Нити»: узлы сценария, провода между ними и бегущий сигнал. Узел можно перетащить на другое место."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import art, ready, steps as nodes, system
from .hud import tinted

W, H, GAPX, GAPY = 178, 100, 58, 44


def blend(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


class Board(QWidget):
    chosen = Signal(int)            # -1 — чем запускать, 0… — шаг, None не бывает
    moved = Signal(int, int)        # шаг перетащили на другое место
    add = Signal(int)               # плюс после шага
    remove = Signal(int)

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service, self.one, self.pick = service, None, None
        self.at, self.state, self.states = {}, {}, {}       # места узлов на экране; живое состояние
        self.over, self.held, self.grab = None, None, QPointF()
        self.live, self.done, self.bad, self.share = None, set(), None, 0.0
        self.scroll, self.pressed = 0.0, None
        self.setMouseTracking(True)
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.beat)
        self.changed_at = 0.0
        service.began.connect(lambda name: self.run(name, None))
        service.stepped.connect(self.run)
        service.share.connect(self.portion)
        service.ended.connect(self.end)

    # --- что показываем ---
    def show_one(self, one, fresh=True):
        same = self.one is not None and one is not None and self.one["id"] == one["id"]
        self.one = one
        if not same:
            self.pick, self.live, self.bad, self.done, self.scroll = None, None, None, set(), 0.0
            if fresh:
                self.at = {}
            self.changed_at = time.monotonic()
        self.wake()

    def wake(self):
        if self.isVisible():
            self.clock.start()
        self.update()

    def showEvent(self, _):
        self.wake()

    def hideEvent(self, _):
        self.clock.stop()

    def run(self, name, number):
        if self.one is None or name != self.one["id"]:
            return
        if number is None:
            self.done, self.bad, self.live = set(), None, None
        else:
            self.done = set(range(number))
            self.live, self.share, self.lit_at = number, 0.0, time.monotonic()
        self.wake()

    def portion(self, name, share, _):
        if self.one is not None and name == self.one["id"]:
            self.share = share

    def end(self, name, line, good):
        if self.one is None or name != self.one["id"]:
            return
        if good:
            self.done = set(range(len(self.one["steps"]))) if not line or line == "Готово" else self.done
        else:
            self.bad = self.live
        self.live = None
        QTimer.singleShot(2600, self, self.calm)
        self.wake()

    def calm(self):
        if self.live is None:
            self.done, self.bad = set(), None
            self.wake()

    # --- раскладка: змейкой, чтобы провод не возвращался через всё полотно ---
    def columns(self):
        return max(1, min(4, int((self.width() - 60 + GAPX) // (W + GAPX))))

    def slot(self, number):
        """Место узла: 0 — запуск, дальше шаги, последним — плюс."""
        cols = self.columns()
        row, col = divmod(number, cols)
        col = cols - 1 - col if row % 2 else col
        left = (self.width() - cols * W - (cols - 1) * GAPX) / 2
        return QPointF(left + col * (W + GAPX), 34 + row * (H + GAPY) - self.scroll)

    def count(self):
        return 0 if self.one is None else len(self.one["steps"]) + 2

    def tall(self):
        return 34 + math.ceil(self.count() / self.columns()) * (H + GAPY) + 60

    def box(self, number):
        at = self.at.get(number, self.slot(number))
        return QRectF(at.x(), at.y(), W, H)

    def beat(self):
        moving = self.live is not None or self.held is not None
        for number in range(self.count()):
            if number == self.held:
                continue
            want, now = self.slot(number), self.at.get(number)
            if now is None:
                self.at[number] = want
            elif (want - now).manhattanLength() > .4:
                self.at[number] = want if reduced_motion() else now + (want - now) * .24
                moving = True
            else:
                self.at[number] = want
        for key, goal in self.states.items():
            now = self.state.get(key, goal)
            if abs(goal - now) > .01:
                self.state[key] = now + (goal - now) * .25
                moving = True
            else:
                self.state[key] = goal
        if time.monotonic() - self.changed_at < .8:
            moving = True
        if not moving:
            self.clock.stop()
        self.update()

    def to(self, key, goal):
        """Плавная величина."""
        if self.states.get(key) != goal:
            self.states[key] = goal
            self.state.setdefault(key, goal)
            if self.isVisible():
                self.clock.start()
        return self.state.get(key, goal)

    # --- мышь ---
    def hit(self, at):
        """(что, номер): "x" — убрать, "node", "plus", или (None, None)."""
        for number in range(self.count() - 1, -1, -1):
            box = self.box(number)
            if number == self.count() - 1:
                if art.around(QRectF(box.center().x() - 26, box.center().y() - 26, 52, 52), 4).contains(at):
                    return "plus", number
            elif number and self.over == number and QRectF(box.right() - 30, box.top() + 4, 28, 28).contains(at):
                return "x", number
            elif box.contains(at):
                return "node", number
        return None, None

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.pressed is not None and self.held is None and self.pressed[1] and (at - self.grab).manhattanLength() > 8 and self.pressed[0] == "node":
            self.held = self.pressed[1]
            self.shift = self.box(self.held).topLeft() - self.grab
        if self.held is not None:
            self.at[self.held] = at + self.shift
            steps = len(self.one["steps"])
            near = min(range(1, steps + 1), key=lambda n: (self.slot(n) - self.at[self.held]).manhattanLength())
            if near != self.held:               # соседи раздвигаются, пока узел в руке
                here = self.at.pop(self.held)
                order = [n for n in range(1, steps + 1) if n != self.held]
                order.insert(near - 1, self.held)
                old = dict(self.at)
                old[self.held] = here
                for new, was in enumerate(order, 1):
                    self.at[new] = old.get(was, self.slot(new))
                self.moved.emit(self.held - 1, near - 1)
                self.held = near
            self.wake()
            return
        _, number = self.hit(at)
        if number != self.over:
            self.over = number
            self.wake()
        self.setCursor(Qt.PointingHandCursor if number is not None else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.grab, self.pressed = event.position(), self.hit(event.position())

    def mouseReleaseEvent(self, event):
        was, self.pressed = self.pressed, None
        if self.held is not None:
            self.held = None
            return self.wake()
        what, number = self.hit(event.position())
        if was is None or was != (what, number):
            return
        if what == "plus":
            self.add.emit(len(self.one["steps"]))
        elif what == "x":
            self.remove.emit(number - 1)
        elif what == "node":
            self.chosen.emit(number - 1)

    def leaveEvent(self, _):
        self.over = None
        self.wake()

    def wheelEvent(self, event):
        most = max(0, self.tall() - self.height())
        self.scroll = max(0, min(most, self.scroll - event.angleDelta().y() * .6))
        self.wake()

    # --- рисование ---
    def wire(self, a, b):
        """Провод от узла a к узлу b: из ближних сторон, мягкой дугой."""
        path = QPainterPath()
        if abs(a.center().y() - b.center().y()) < H * .8:
            right = b.center().x() > a.center().x()
            one = QPointF(a.right() if right else a.left(), a.center().y())
            two = QPointF(b.left() if right else b.right(), b.center().y())
            pull = max(30, abs(two.x() - one.x()) * .5) * (1 if right else -1)
            path.moveTo(one)
            path.cubicTo(one + QPointF(pull, 0), two - QPointF(pull, 0), two)
        else:
            one, two = QPointF(a.center().x(), a.bottom()), QPointF(b.center().x(), b.top())
            pull = max(24, abs(two.y() - one.y()) * .5)
            path.moveTo(one)
            path.cubicTo(one + QPointF(0, pull), two - QPointF(0, pull), two)
        return path

    def paintEvent(self, _):
        p, now = QPainter(self), time.monotonic()
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        field = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(field, 26, 26)
        p.fillPath(shape, QColor(T["card"]))
        p.setClipPath(shape)
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(T["fg"], .07))
        shift = self.scroll % 22
        for y in range(int(field.height() // 22) + 2):
            for x in range(int(field.width() // 22) + 1):
                p.drawEllipse(QPointF(11 + x * 22, 11 + y * 22 - shift), 1.1, 1.1)
        if self.one is None:
            from ..voiceparts import nothing
            return nothing(p, field, "art:threads", "Собери первую нить", "Возьми готовый сценарий слева, создай свой", "или опиши словами внизу: соберу за тебя")
        count, age = self.count(), now - self.changed_at
        shown = lambda n: 1.0 if reduced_motion() else max(0.0, min(1.0, (age - n * .05) / .32))
        for n in range(1, count):
            path = self.wire(self.box(n - 1), self.box(n))
            hot = self.to(("w", n), 1.0 if n - 1 in self.done or self.live == n - 1 else 0.0)
            pen = QPen(blend(blend(T["card"], T["mu"], .5), T["ac"], hot), 2.4 + .4 * hot, Qt.SolidLine, Qt.RoundCap)
            if n == count - 1:
                pen.setDashPattern([.1, 3.2])
            p.setOpacity(shown(n))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if self.live == n - 1 and not reduced_motion():         # сигнал бежит к узлу, который работает
                for tail in range(7):
                    t = (now * .9 - tail * .022) % 1.0
                    spot = path.pointAtPercent(max(0.0, min(1.0, t)))
                    art.dot(p, spot.x(), spot.y(), 5 - tail * .55, tinted(T["ac"], 1 - tail * .14))
        p.setOpacity(1)
        for n in sorted(range(count), key=lambda one: one == self.held):
            grow = shown(n)
            box = self.box(n)
            p.save()
            p.setOpacity(grow)
            p.translate(box.center())
            p.scale(.92 + .08 * grow, .92 + .08 * grow)
            p.translate(-box.center())
            (self.paint_plus if n == count - 1 else self.paint_node)(p, n, box, now)
            p.restore()

    def paint_plus(self, p, n, box, _):
        lit = self.to(("l", "plus"), 1.0 if self.over == n else 0.0)
        r = 23 + 3 * lit
        p.setPen(QPen(blend(T["mu"], T["ac"], lit), 2, Qt.DashLine if lit < .5 else Qt.SolidLine))
        p.setBrush(tinted(T["ac"], .16 * lit))
        p.drawEllipse(box.center(), r, r)
        art.sign(p, "plus", QRectF(box.center().x() - 11, box.center().y() - 11, 22, 22), blend(T["mu"], T["ac"], lit))

    def paint_node(self, p, n, box, now):
        step = None if n == 0 else self.one["steps"][n - 1]
        kind = None if n == 0 else nodes.STEPS[step["do"]]
        live, bad, done = n and self.live == n - 1, n and self.bad == n - 1, n and n - 1 in self.done
        lit = self.to(("l", n), 1.0 if self.over == n or self.held == n else 0.0)
        picked = self.to(("p", n), 1.0 if self.pick == n - 1 else 0.0)
        glow = self.to(("g", n), 1.0 if live else 0.0)
        tone = QColor(T["bad"] if bad else T["ok"] if done else T["ac"])
        for grow, dark in ((12, 5), (7, 9), (3, 14)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, round(dark * (1 + lit))))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 4, grow, grow + 4), 22 + grow, 22 + grow)
        if glow > .01:
            beat = .7 + .3 * math.sin(now * 5)
            for grow, share in ((16, .06), (10, .10), (5, .18)):
                p.setBrush(tinted(T["ac"], share * glow * beat))
                p.drawRoundedRect(art.around(box, grow), 22 + grow, 22 + grow)
        p.setBrush(blend(T["bg"], T["soft"], .25 + .25 * lit))
        edge = blend(blend(T["soft"], T["mu"], .25), tone if live or bad else T["ac"], max(picked * .7, glow, 1.0 if bad else 0.0))
        p.setPen(QPen(edge, 1.6))
        p.drawRoundedRect(box, 22, 22)
        disc = QRectF(box.left() + 12, box.top() + 12, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(tone, .18) if n == 0 or live or done or bad else QColor(T["soft"]))
        p.drawRoundedRect(disc, 11, 11)
        when = self.one["when"]
        icon = {"keys": "key", "time": "clock", "file": "dir", "app": "app", "words": "ai"}[when["kind"]] if n == 0 else "ok" if done and not live else kind.icon
        art.sign(p, icon, art.around(disc, -8), tone if n == 0 or live or done or bad else T["fg"])
        head = ready.when_text(when) if n == 0 else kind.title
        note = {"keys": "нажатие клавиш", "time": "по часам", "file": "новый файл в папке", "app": "программа открылась", "words": "скажи название"}[when["kind"]] if n == 0 else kind.note(step)
        if n == 0 and self.one["id"] in self.service.taken:
            note = "клавиши уже заняты"
        if n and kind.windows and not system.WINDOWS:
            note = "на Mac пропустит" if system.MAC else "только в Windows"
        text(p, QRectF(box.left() + 14, box.top() + 51, W - 26, 20), head, 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(box.left() + 14, box.top() + 70, W - 26, 18), note, 11, T["bad"] if note.startswith("клавиши уже") else T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        if n and lit > .05 and self.held is None:
            p.setOpacity(p.opacity() * lit)
            art.sign(p, "x", QRectF(box.right() - 28, box.top() + 11, 16, 16), T["mu"])
        elif live and self.share > 0:
            text(p, QRectF(box.right() - 54, box.top() + 18, 42, 20), f"{round(self.share * 100)}%", 11, T["ac"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
