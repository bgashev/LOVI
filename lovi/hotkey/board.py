"""Полотно «Нити»: узлы сценария, провода между ними и бегущий сигнал. Плашки действий («То», «Потом») кладутся куда угодно; брошенная прямо на другую меняется с ней местами."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import art, ready, steps as nodes, system
from .hud import tinted

W, H, GAPX, GAPY = 178, 100, 58, 44
NEAR, OUT, BIG = 54, 36, 21        # с какого расстояния плашка зовёт плюс; как далеко он от края; его радиус
STEP, PACE = 46.0, 17.0            # точки на нити: расстояние между ними и сколько проходят за секунду


def blend(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


class Board(QWidget):
    chosen = Signal(int)            # -1 — чем запускать, 0… — шаг, None не бывает
    moved = Signal(int, int)        # шаг бросили на другой: меняются местами в цепочке
    placed = Signal()               # плашку передвинули по полю: пора сохранить
    add = Signal(int)               # плюс: каким по счёту встанет новый шаг
    remove = Signal(int)

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service, self.one, self.pick = service, None, None
        self.at, self.state, self.states = {}, {}, {}       # места узлов на экране; живое состояние
        self.over, self.held, self.grab = None, None, QPointF()
        self.live, self.done, self.bad, self.share = None, set(), None, 0.0
        self.target = None                                   # на какую плашку сейчас положат ту, что в руке
        self.scroll, self.pressed = 0.0, None
        self.plus, self.spot, self.grid = None, None, None      # где просится новый шаг: (каким встанет, место); где плюс сейчас
        self.setMouseTracking(True)
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.beat)
        self.changed_at = 0.0
        self.flowed = {}                                        # нить → (где сейчас точки, когда считали)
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
            self.plus = self.spot = None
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
        """Место узла: 0 — запуск, дальше шаги."""
        cols = self.columns()
        row, col = divmod(number, cols)
        col = cols - 1 - col if row % 2 else col
        left = (self.width() - cols * W - (cols - 1) * GAPX) / 2
        return QPointF(left + col * (W + GAPX), 34 + row * (H + GAPY) - self.scroll)

    # --- свои места: шаг помнит, куда его положили ([x от середины поля, y]) ---
    def fit(self, x, y):
        """Не дать плашке уехать за край: окно могли и сузить."""
        return QPointF(max(8.0, min(x, self.width() - W - 8.0)), max(8.0 - self.scroll, y))

    def own(self, number):
        spot = self.one["steps"][number - 1].get("at") if self.one is not None and 0 < number < self.count() else None
        return None if spot is None else self.fit(self.width() / 2 + spot[0], spot[1] - self.scroll)

    def keep_spot(self, number, at):
        self.one["steps"][number - 1]["at"] = [round(at.x() - self.width() / 2), round(at.y() + self.scroll)]

    def place(self, number):
        """Где узлу стоять: своё место, а без него змейкой, пока никто не сдвинут, иначе рядом с предыдущим и ни на кого не налезая."""
        mine = self.own(number)
        if mine is not None:
            return mine
        taken = [QRectF(at.x(), at.y(), W, H) for at in map(self.own, range(1, self.count())) if at is not None]
        at = self.slot(number)
        if not taken:
            return at
        if number and any(self.own(n) is not None for n in range(1, number)):
            before = self.place(number - 1)
            right = before.x() + W + GAPX
            at = QPointF(right, before.y()) if right + W + 8 <= self.width() else QPointF(before.x(), before.y() + H + GAPY)
        while any(QRectF(at.x(), at.y(), W, H).intersects(box) for box in taken):
            at += QPointF(0, H + 16)
        return at

    def ghost(self):
        """Место для первого «То»: пока действий нет, пустая плашка сама зовёт выбрать. None — уже есть."""
        if self.one is None or self.one["steps"] or self.live is not None:
            return None
        at = self.slot(1)
        return QRectF(at.x(), at.y(), W, H)

    def word(self, n):
        return nodes.link(self.one["steps"], n)

    def count(self):
        return 0 if self.one is None else len(self.one["steps"]) + 1

    def tall(self):
        low = max((self.place(n).y() + self.scroll + H for n in range(self.count())), default=0)
        return max(34 + math.ceil(self.count() / self.columns()) * (H + GAPY), low + GAPY) + 70

    def box(self, number):
        at = self.at[number] if number in self.at else self.place(number)
        return QRectF(at.x(), at.y(), W, H)

    def beat(self):
        moving = self.live is not None or self.held is not None
        for number in range(self.count()):
            if number == self.held:
                continue
            want, now = self.place(number), self.at.get(number)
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
        if self.plus is not None:                                   # плюс не прыгает за мышью, а подплывает
            goal = self.plus[1]
            gap = goal - self.spot
            self.spot = goal if reduced_motion() or gap.manhattanLength() < .4 else self.spot + gap * .2
            moving = moving or gap.manhattanLength() > .4
        if moving:
            return self.update()
        if self.count() < 2 or reduced_motion() or not self.window().isActiveWindow():
            self.clock.stop()
            return self.update()
        for n in range(1, self.count()):                            # покой: дальше живут только точки на нитях
            self.update(self.wire(self.box(n - 1), self.box(n)).boundingRect().adjusted(-6, -6, 6, 6).toAlignedRect())

    def event(self, event):
        if event.type() == event.Type.WindowActivate:
            self.wake()
        return super().event(event)

    # --- плюс: появляется у того края плашки, к которому подвели мышь ---
    def call(self, at):
        """(каким по счёту встанет новый шаг, где показать плюс) или None."""
        if self.one is None or not self.one["steps"] or self.held is not None or self.live is not None:       # без действий зовёт пустая плашка
            return None
        if self.plus is not None and (at - self.plus[1]).manhattanLength() < BIG + 16:
            return self.plus                                        # рука уже идёт к нему: не убегаем
        best = None
        for n in range(self.count()):
            box = self.box(n)
            dx, dy = max(box.left() - at.x(), 0, at.x() - box.right()), max(box.top() - at.y(), 0, at.y() - box.bottom())
            far = math.hypot(dx, dy)
            if far == 0:                                            # мышь на самой плашке: зовём только у кромки
                rim = min(at.x() - box.left(), box.right() - at.x(), at.y() - box.top(), box.bottom() - at.y())
                if rim > 12:
                    return None
            if far <= NEAR and (best is None or far < best[0]):
                best = far, n, box
        if best is None:
            return None
        _, n, box = best
        away = {"r": at.x() - box.right(), "l": box.left() - at.x(), "b": at.y() - box.bottom(), "t": box.top() - at.y()}
        side = max(away, key=away.get)
        along = lambda v, a, b: max(a + 26, min(b - 26, v))
        spot = {"r": QPointF(box.right() + OUT, along(at.y(), box.top(), box.bottom())), "l": QPointF(box.left() - OUT, along(at.y(), box.top(), box.bottom())),
                "b": QPointF(along(at.x(), box.left(), box.right()), box.bottom() + OUT), "t": QPointF(along(at.x(), box.left(), box.right()), box.top() - OUT)}[side]
        place = n                                                   # по умолчанию новый шаг встаёт после плашки
        for other, new in ((n + 1, n), (n - 1, n - 1)):             # а с той стороны, где уже есть нить, вклинивается в неё
            if 0 <= other < self.count():
                there = self.box(other).center() - box.center()
                if side == ("r" if there.x() > 0 else "l") if abs(there.y()) < H * .8 else side == ("b" if there.y() > 0 else "t"):
                    place, spot = new, self.wire(self.box(min(n, other)), self.box(max(n, other))).pointAtPercent(.5)
        if not QRectF(self.rect()).adjusted(BIG + 4, BIG + 4, -BIG - 4, -BIG - 4).contains(spot):
            return None
        return place, spot

    def make_room(self, n):
        """Встал новый узел: он вырастает из плюса, следующие отъезжают."""
        self.at = {k + (k >= n): v for k, v in self.at.items()}
        if self.spot is not None and self.state.get("plus", 0) > .3:
            self.at[n] = self.spot - QPointF(W / 2, H / 2)
        self.plus = None

    def close_up(self, n):
        """Узел убрали: остальные смыкаются."""
        self.at = {k - (k > n): v for k, v in self.at.items() if k != n}
        self.plus = None

    def lure(self, at):
        """Мышь двинулась: показать, переставить или спрятать плюс."""
        fresh = self.call(at) if at is not None else None
        if fresh is not None and (self.plus is None or self.spot is None or self.state.get("plus", 0) < .05):
            self.spot = fresh[1] + (self.box(fresh[0]).center() - fresh[1]) * .18        # выплывает из-за плашки
        if (fresh is None) != (self.plus is None) or fresh is not None and fresh != self.plus:
            if fresh is not None:
                self.shown_plus = fresh
            self.plus = fresh
            self.wake()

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
        if self.plus is not None and self.spot is not None and math.hypot(at.x() - self.spot.x(), at.y() - self.spot.y()) < BIG + 5:
            return "plus", self.plus[0]
        for number in range(self.count() - 1, -1, -1):
            box = self.box(number)
            if number and self.over == number and QRectF(box.right() - 30, box.top() + 4, 28, 28).contains(at):
                return "x", number
            elif box.contains(at):
                return "node", number
        ghost = self.ghost()
        if ghost is not None and ghost.contains(at):
            return "ghost", 0
        return None, None

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.pressed is not None and self.held is None and self.pressed[1] and (at - self.grab).manhattanLength() > 8 and self.pressed[0] == "node":
            self.held = self.pressed[1]
            self.shift = self.box(self.held).topLeft() - self.grab
            self.home = self.box(self.held).topLeft()
            for n in range(1, self.count()):                    # все остаются там, где стоят: двигается только взятая
                self.keep_spot(n, self.box(n).topLeft())
            self.plus = None
            self.setCursor(Qt.ClosedHandCursor)
        if self.held is not None:
            spot = at + self.shift
            spot = self.fit(spot.x(), min(spot.y(), self.height() - H - 8))
            self.at[self.held] = spot
            middle = spot + QPointF(W / 2, H / 2)
            self.target = next((n for n in range(1, self.count()) if n != self.held and self.box(n).contains(middle)), None)
            self.wake()
            return
        self.lure(at)
        what, number = self.hit(at)
        over = what if what in ("plus", "ghost") else number
        if over != self.over:
            self.over = over
            self.wake()
        self.setCursor(Qt.PointingHandCursor if number is not None else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.grab, self.pressed = event.position(), self.hit(event.position())

    def mouseReleaseEvent(self, event):
        was, self.pressed = self.pressed, None
        if self.held is not None:
            return self.drop()
        what, number = self.hit(event.position())
        if was is None or was != (what, number):
            return
        if what in ("plus", "ghost"):
            self.add.emit(number)
        elif what == "x":
            self.remove.emit(number - 1)
        elif what == "node":
            self.chosen.emit(number - 1)

    def drop(self):
        held, target = self.held, self.target
        self.held = self.target = None
        self.setCursor(Qt.PointingHandCursor)
        steps = self.one["steps"]
        if target is None:
            self.keep_spot(held, self.at[held])
            self.placed.emit()
        else:                                                   # бросили на плашку: меняются местами и в цепочке
            self.keep_spot(held, self.home)
            a, b = held - 1, target - 1
            steps[a]["at"], steps[b]["at"] = steps[b]["at"], steps[a]["at"]
            self.at[held], self.at[target] = self.box(target).topLeft(), self.box(held).topLeft()
            self.moved.emit(a, b)
        self.wake()

    def leaveEvent(self, _):
        self.over = None
        self.lure(None)
        self.wake()

    def wheelEvent(self, event):
        if self.coast is None:
            from ..coast import Coast
            self.coast = Coast(self, lambda: self.scroll, self.slide_to, lambda: (0, max(0, self.tall() - self.height())))
        self.coast.wheel(event)

    coast = None

    def slide_to(self, value):
        self.scroll = value
        self.lure(None)
        self.wake()

    # --- рисование ---
    def wire(self, a, b):
        """Провод от узла a к узлу b: из ближних сторон, мягкой дугой."""
        path = QPainterPath()
        aside = max(b.left() - a.right(), a.left() - b.right())
        above = max(b.top() - a.bottom(), a.top() - b.bottom())
        if aside > 20 and aside * 2 > above:
            right = b.center().x() > a.center().x()
            one = QPointF(a.right() if right else a.left(), a.center().y())
            two = QPointF(b.left() if right else b.right(), b.center().y())
            pull = max(30, abs(two.x() - one.x()) * .5) * (1 if right else -1)
            path.moveTo(one)
            path.cubicTo(one + QPointF(pull, 0), two - QPointF(pull, 0), two)
        else:
            down = b.center().y() >= a.center().y()
            one = QPointF(a.center().x(), a.bottom() if down else a.top())
            two = QPointF(b.center().x(), b.top() if down else b.bottom())
            pull = max(24, abs(two.y() - one.y()) * .5) * (1 if down else -1)
            path.moveTo(one)
            path.cubicTo(one + QPointF(0, pull), two - QPointF(0, pull), two)
        return path

    def flow(self, n, long, now):
        """Путь точек копим шагами. Считать от общего времени нельзя: чуть изменилась длина нити (плашку тянут),
        и точки перескакивают на полнити за кадр, будто замелькали."""
        at, was = self.flowed.get(n, (0.0, now))
        at = (at + min(.1, max(0.0, now - was)) * PACE / max(1.0, long)) % 1.0
        self.flowed[n] = at, now
        return at

    def paintEvent(self, _):
        p, now = QPainter(self), time.monotonic()
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        field = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(field, 26, 26)
        p.fillPath(shape, QColor(T["card"]))
        p.setClipPath(shape)
        k, tone = self.devicePixelRatioF(), QColor(T["fg"]).name()
        if self.grid is None or self.grid[0] != (k, tone):           # сетка из точек: одна плитка на всё полотно
            tile = QPixmap(round(22 * k), round(22 * k))
            tile.setDevicePixelRatio(k)
            tile.fill(Qt.transparent)
            q = QPainter(tile)
            q.setRenderHint(QPainter.Antialiasing)
            art.dot(q, 11, 11, 1.1, tinted(T["fg"], .07))
            q.end()
            self.grid = (k, tone), tile
        p.drawTiledPixmap(field, self.grid[1], QPointF(0, self.scroll % 22))
        if self.one is None:
            from ..voiceparts import nothing
            return nothing(p, field, "art:threads", "Собери первую нить", "Возьми готовый сценарий слева, создай свой", "или опиши словами внизу: соберу за тебя")
        count, age = self.count(), now - self.changed_at
        shown = lambda n: 1.0 if reduced_motion() else max(0.0, min(1.0, (age - n * .05) / .32))
        for n in range(1, count):
            path = self.wire(self.box(n - 1), self.box(n))
            hot = self.to(("w", n), 1.0 if n - 1 in self.done or self.live == n - 1 else 0.0)
            pen = QPen(blend(blend(T["card"], T["mu"], .5), T["ac"], hot), 2.4 + .4 * hot, Qt.SolidLine, Qt.RoundCap)
            p.setOpacity(shown(n))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if self.live is None and not reduced_motion():          # покой: точки не спеша плывут от плашки к плашке
                long = path.length()
                many = max(1, round(long / STEP))
                flow = self.flow(n, long, now)
                for i in range(many):
                    t = (flow + i / many + n * .37) % 1.0
                    force = math.sin(t * math.pi) ** .6              # рождаются и тают у самых плашек
                    spot = path.pointAtPercent(path.percentAtLength(t * long))
                    art.dot(p, spot.x(), spot.y(), 5.2 * force, tinted(T["ac"], .13 * force))
                    art.dot(p, spot.x(), spot.y(), 2.5 * force, blend(T["card"], T["ac"], .35 + .65 * force))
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
            self.paint_node(p, n, box, now)
            p.restore()
        self.paint_plus(p)
        if self.ghost() is not None:
            self.paint_ghost(p, shown(1))
        elif count < 3 and self.live is None:                         # первые шаги: подсказать, откуда берётся плюс
            p.setOpacity(shown(count) * (1 - self.state.get("plus", 0.0)))
            text(p, QRectF(0, field.bottom() - 46, field.width(), 24), "Подведи мышь к краю плашки, и там появится плюс", 12.5, T["mu"], 500)
            p.setOpacity(1)

    def paint_ghost(self, p, seen):
        """«То»: пунктирная плашка, куда встанет первое действие."""
        box, lit = self.ghost(), self.to(("l", "ghost"), 1.0 if self.over == "ghost" else 0.0)
        ink = blend(blend(T["card"], T["mu"], .75), T["ac"], .35 + .65 * lit)
        pen = QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap)
        pen.setDashPattern([3.2, 3.6])
        p.setOpacity(seen)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(self.wire(self.box(0), box))
        p.setBrush(tinted(T["ac"], .05 + .08 * lit))
        p.drawRoundedRect(box, 22, 22)
        disc = QRectF(box.left() + 12, box.top() + 12, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(disc, 11, 11)
        art.sign(p, "plus", art.around(disc, -8), T["on"], 2.4)
        self.paint_word(p, box, "То", True)
        text(p, QRectF(box.left() + 14, box.top() + 51, W - 26, 20), "Выбери действие", 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(box.left() + 14, box.top() + 70, W - 26, 18), "что сделать за тебя", 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setOpacity(1)

    @staticmethod
    def paint_word(p, box, words, main):
        """«Если», «То», «Потом» рядом со значком: цепочка читается вслух как фраза."""
        text(p, QRectF(box.left() + 56, box.top() + 12, 90, 34), words, 15, T["ac"] if main else T["mu"], 800, True, Qt.AlignLeft | Qt.AlignVCenter)

    def paint_plus(self, p):
        seen = self.to("plus", 0.0 if self.plus is None else 1.0)
        if seen < .02 or self.spot is None:
            return
        lit, c = self.to(("l", "plus"), 1.0 if self.over == "plus" else 0.0), self.spot
        place = (self.plus or self.shown_plus)[0]
        p.save()
        p.setOpacity(seen)
        if place == self.count() - 1 or self.plus is None:            # новый шаг будет последним: к плюсу тянется пунктир
            box = self.box(min(place, self.count() - 1))
            edge = QPointF(max(box.left(), min(box.right(), c.x())), max(box.top(), min(box.bottom(), c.y())))
            pen = QPen(blend(T["card"], T["mu"], .6), 2.2, Qt.SolidLine, Qt.RoundCap)
            pen.setDashPattern([.1, 2.6])
            p.setPen(pen)
            p.drawLine(edge, c)
        p.translate(c)
        p.scale(.6 + .4 * seen + .08 * lit, .6 + .4 * seen + .08 * lit)
        p.setPen(QPen(blend(T["mu"], T["ac"], .35 + .65 * lit), 1.8))
        p.setBrush(blend(T["card"], T["ac"], .10 + .16 * lit))
        p.drawEllipse(QPointF(0, 0), BIG, BIG)
        art.sign(p, "plus", QRectF(-10, -10, 20, 20), blend(T["fg"], T["ac"], lit))
        p.restore()

    def paint_node(self, p, n, box, now):
        step = None if n == 0 else self.one["steps"][n - 1]
        kind = None if n == 0 else nodes.STEPS[step["do"]]
        live, bad, done = n and self.live == n - 1, n and self.bad == n - 1, n and n - 1 in self.done
        lit = self.to(("l", n), 1.0 if self.over == n or self.held == n else 0.0)
        picked = self.to(("p", n), 1.0 if self.pick == n - 1 or self.target == n else 0.0)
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
        self.paint_word(p, box, self.word(n), n < 2 or self.word(n) != "Потом")
        if n == 0 and (when["kind"] == "keys" and not when["combo"] or when["kind"] == "app" and not when["app"]):
            head, note = ("Выбери, когда", "клавиши, время, программа") if when["kind"] == "keys" else ("Открылась программа", "выбери какая")
        if n and step["do"] == "waitapp" and step.get("what") == "close":
            who = step.get("app") or when.get("app") or ""
            head, note = "Закроется " + (nodes.Step_name(who.replace("\\", "/")) or "программа"), "жду, сколько понадобится"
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
