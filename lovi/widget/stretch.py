"""Размер виджета тянут за край или выбирают из списка. Пока размер меняется, виджет рисует одно прозрачное окно на весь
экран, а настоящее ждёт под ним невидимым: ни рамка, ни содержимое не отстают друг от друга и не дрожат."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..pace import tune
from ..pet import things
from ..smart import halt
from ..toolparts import painter
from ..widgets import animate
from . import shelf

SIDE, CORNER = 8, 24            # за что тянуть: полоска у края и угол
MIX = .22                       # секунд старая раскладка тает в новой
STIFF, CALM = 300.0, 30.0       # пружина: быстро, с едва заметным перелётом
CURSORS = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
           "lt": Qt.SizeFDiagCursor, "rb": Qt.SizeFDiagCursor, "rt": Qt.SizeBDiagCursor, "lb": Qt.SizeBDiagCursor}


class Rim(QWidget):
    """Край или угол виджета: под мышью на нём проступает скоба, за неё и тянут."""

    def __init__(self, tile, edges):
        super().__init__(tile)
        self.tile, self.edges, self.t, self.anim = tile, edges, 0.0, None
        self.setCursor(CURSORS[edges])

    def lay(self):
        w, h, e = self.tile.width(), self.tile.height(), self.edges
        if len(e) == 2:
            return self.setGeometry(0 if "l" in e else w - CORNER, 0 if "t" in e else h - CORNER, CORNER, CORNER)
        if e in "lr":
            return self.setGeometry(0 if e == "l" else w - SIDE, CORNER, SIDE, h - 2 * CORNER)
        self.setGeometry(CORNER, 0 if e == "t" else h - SIDE, w - 2 * CORNER, SIDE)

    def glow(self, on):
        halt(self.anim)
        self.anim = animate(self, self.t, float(on), 160, self.go, QEasingCurve.OutCubic)

    def go(self, value):
        self.t = value
        self.update()

    def enterEvent(self, _):
        self.tile.handles.appear(True)
        self.glow(True)

    def leaveEvent(self, _):
        if not self.tile.desk.stretching(self.tile):
            self.glow(False)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.tile.desk.pull(self.tile, self.edges, event.globalPosition())

    def mouseMoveEvent(self, event):
        self.tile.desk.pulled(self.tile, event.globalPosition())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.tile.desk.let_go(self.tile)
            if not self.rect().contains(event.position().toPoint()):
                self.glow(False)

    def paintEvent(self, _):
        if self.t < .01:
            return
        p, e = painter(self), self.edges
        look = self.tile.look()
        ink = QColor(look.fg)
        ink.setAlphaF(.75 * self.t)
        p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap))
        if len(e) == 2:                                # дуга вдоль скругления
            gap = 5.0
            r = max(14.0, self.tile.corner_of(QRectF(self.tile.rect())) - gap)
            spot = QRectF(gap if "l" in e else CORNER - gap - 2 * r, gap if "t" in e else CORNER - gap - 2 * r, 2 * r, 2 * r)
            start = {"lt": 90, "rt": 0, "rb": 270, "lb": 180}[e]
            p.drawArc(spot, round((start + 45 - 34 * self.t) * 16), round(68 * self.t * 16))
        else:
            c, half = QRectF(self.rect()).center(), 15 * self.t
            way = QPointF(0, half) if e in "lr" else QPointF(half, 0)
            p.drawLine(c - way, c + way)


class Stretch(QWidget):
    """Одно изменение размера от начала до конца."""

    def __init__(self, tile, done):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.tile, self.done, self.held = tile, done, ""
        area = tile.screen().geometry()
        self.setGeometry(area)
        self.shift = QPointF(area.topLeft())
        start = QRectF(tile.geometry()).translated(-self.shift)
        self.now = [start.left(), start.top(), start.right(), start.bottom()]
        self.goal, self.speed, self.pull = list(self.now), [0.0] * 4, list(self.now)
        self.asked, self.more = tile.size(), 0
        self.lost = 0                                   # сколько кадров подряд кнопка уже не нажата, а край всё «в руке»
        self.felt = False                               # система хоть раз подтвердила нажатие: только тогда ей и верим
        self.shots = []                                 # свой виджет: снимки страницы [(снимок, когда)]
        self.plans = []                                 # готовый: раскладки [(имя, когда)]
        self.fields = {name: item.grab() for name, item in tile.inputs.items()}
        self.was = tile.k
        self.last, self.dirty = time.monotonic(), QRectF()
        self.late = QTimer(self)
        self.late.setSingleShot(True)
        self.late.setInterval(90)
        self.late.timeout.connect(self.shoot)
        if tile.view is not None:
            self.shoot()
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.tick)

    def start(self):
        self.show()
        self.repaint()
        QTimer.singleShot(34, self, self.hide_tile)     # Windows показывает новое окно не мигом: спрячь виджет сразу, и он мигнёт
        self.last = time.monotonic()
        self.timer.start()

    def hide_tile(self):
        if self.done is not None:
            try:
                self.tile.setWindowOpacity(0.0)
            except RuntimeError:
                pass

    def dropped(self):
        """Кнопку уже отпустили, а программа об этом не узнала (переключили окно, увело захват мыши)."""
        down = (things.WINDOWS or things.MAC) and things.pressed()
        if down:
            self.felt, self.lost = True, 0
        if down or not self.felt:
            return False
        self.lost += 1
        return self.lost > 12

    # --- куда ---
    def box(self):
        return QRectF(QPointF(self.now[0], self.now[1]), QPointF(self.now[2], self.now[3]))

    def screen_box(self):
        return self.box().translated(self.shift).toAlignedRect()

    def aim(self, rect, pull=None):
        """rect — где виджет встанет. pull — куда тянут сами края."""
        box = QRectF(rect).translated(-self.shift)
        self.goal = [box.left(), box.top(), box.right(), box.bottom()]
        if pull is not None:
            self.pull = [a - b for a, b in zip(pull, (self.shift.x(), self.shift.y()) * 2)]
        if self.tile.view is not None and self.tile.size() != self.asked:
            self.asked, self.more = self.tile.size(), 1
            if not self.late.isActive():
                self.late.start()

    def shoot(self):
        """Настоящая страница уже разложилась под новый размер: снимаем, и новый вид проступает поверх старого."""
        shot = self.tile.view.grab()
        if not shot.isNull():
            self.shots = [*self.shots[-1:], (shot, time.monotonic())]
        if self.more and self.shots:                    # страница раскладывается не мигом: через кадр-другой снимем ещё раз, уже начисто
            self.more -= 1
            self.late.start()
        self.update()

    def tick(self):
        now = time.monotonic()
        passed, self.last = min(.05, now - self.last), now
        steps = max(1, math.ceil(passed / .008))
        dt = passed / steps
        if self.held and self.dropped():               # иначе сетка и виджет так и застынут на столе
            self.tile.desk.let_go(self.tile)
            self.held = ""
        for n, side in enumerate("ltrb"):
            if side in self.held:                       # край под рукой: идёт ровно за мышью
                self.now[n], self.speed[n] = self.pull[n], 0.0
                continue
            x, v, to = self.now[n], self.speed[n], self.goal[n]
            for _ in range(steps):
                v += ((to - x) * STIFF - v * CALM) * dt
                x += v * dt
            self.now[n], self.speed[n] = x, v
        spot = self.box().adjusted(-4, -4, 4, 4)
        self.update(spot.united(self.dirty).toAlignedRect())
        self.dirty = spot
        mixing = any(now - at < MIX for _, at in (self.shots or self.plans)[-1:])
        if not self.held and not mixing and not self.late.isActive() and all(abs(a - b) < .3 and abs(v) < 6 for a, b, v in zip(self.now, self.goal, self.speed)):
            self.finish()

    def finish(self):
        """Настоящий виджет уже стоит на месте: показываем его и только потом убираемся."""
        if self.done is None:
            return
        self.timer.stop()
        self.late.stop()
        done, self.done = self.done, None
        try:
            self.tile.setWindowOpacity(1.0)
            self.tile.repaint()
            if self.tile.geometry().contains(self.cursor().pos()):
                self.tile.handles.appear(True)
        except RuntimeError:                            # виджет успели убрать
            pass
        done()
        QTimer.singleShot(50, self, lambda: (self.hide(), self.deleteLater()))

    # --- вид ---
    def paintEvent(self, event):
        p = painter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(event.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        box, tile, now = self.box(), self.tile, time.monotonic()
        look = tile.look()
        tile.plate(p, box, look, box.topLeft() + self.shift)
        clip = QPainterPath()
        clip.addRoundedRect(box, tile.corner_of(box), tile.corner_of(box))
        p.setClipPath(clip)
        if tile.view is not None:
            for n, (shot, at) in enumerate(self.shots):
                share = 1.0 if n == 0 else self.ease((now - at) / MIX)
                p.setOpacity(share)
                p.drawPixmap(box, shot, QRectF(shot.rect()))
            return
        name, k = shelf.plan(tile.kind.sizes, box.width(), box.height())
        if not self.plans or self.plans[-1][0] != name:
            self.plans = [*self.plans[-1:], (name, now if self.plans else 0.0)]
        part = (now - self.plans[-1][1]) / MIX           # прежние слова гаснут раньше, чем проступят новые: каша не нужна
        for n, (name, _) in enumerate(self.plans):
            power = self.ease((part - .3) / .7) if n == len(self.plans) - 1 else 1 - self.ease(part * 1.9)
            if power <= .01:
                continue
            a, b = shelf.SIZES[name]
            k = min(box.width() / a, box.height() / b)
            p.save()
            p.setOpacity(power)
            p.translate(box.topLeft())
            p.scale(k, k)
            inside = QRectF(0, 0, box.width() / k, box.height() / k)
            tile.kind.paint(p, inside, name, look)
            for field, place, *_ in tile.kind.fields(inside, name, tile.desk.state["style"]):
                shot = self.fields.get(field)
                if shot is not None:                    # набранный текст не пропадает, а едет вместе с виджетом
                    d = shot.devicePixelRatio() * self.was
                    p.setClipRect(place, Qt.IntersectClip)
                    p.drawPixmap(QRectF(place.topLeft(), shot.size() / d), shot, QRectF(shot.rect()))
            p.restore()

    @staticmethod
    def ease(v):
        v = max(0.0, min(1.0, v))
        return v * v * (3 - 2 * v)


class Sizes(QWidget):
    """Список размеров: выпадает из капсулы, когда мышь остановилась на размере."""
    ROW, WIDE, PAD = 38, 176, 6

    def __init__(self, handles):
        super().__init__(handles, Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.handles, self.tile = handles, handles.tile
        self.t, self.anim, self.on, self.hot, self.lens, self.glide_, self.up = 0.0, None, False, -1, 0.0, None, False
        self.rows, self.can = [], {}
        self.wait = QTimer(self)                       # мышь просто проходила мимо: не выскакиваем
        self.wait.setSingleShot(True)
        self.wait.setInterval(110)
        self.wait.timeout.connect(self.drop)

    def ask(self, on):
        if on:
            return None if self.on else self.wait.start()
        self.wait.stop()
        if self.on:
            self.appear(False)

    def drop(self):
        self.rows = list(self.tile.sizes())
        self.can = {name: self.tile.desk.place(self.tile, shelf.cells(name)) is not None for name in self.rows}
        now = self.tile.preset()
        self.hot, self.lens = -1, float(self.rows.index(now)) if now in self.rows else 0.0
        high, cell = len(self.rows) * self.ROW + 2 * self.PAD, self.handles.cells()["size"]
        top, area = self.handles.geometry(), self.tile.screen().availableGeometry()
        x = max(area.left() + 4, min(area.right() - 4 - self.WIDE, round(top.x() + cell.center().x() - self.WIDE / 2)))
        below = top.bottom() + 5
        self.up = below + high > area.bottom()
        self.setGeometry(x, top.top() - 4 - high if self.up else below, self.WIDE, high)
        self.show()
        self.raise_()
        self.appear(True)

    def appear(self, on):
        self.on = on
        halt(self.anim)
        self.anim = animate(self, self.t, float(on), 220 if on else 140, self.go, QEasingCurve.OutQuint if on else QEasingCurve.OutCubic, None if on else self.hide)

    def go(self, value):
        self.t = value
        self.update()

    def near(self, at):
        """Мышь на списке или в просвете между ним и капсулой."""
        return self.isVisible() and self.on and self.geometry().adjusted(-4, -9, 4, 9).contains(at)

    def row(self, y):
        n = int((y - self.PAD) // self.ROW)
        return n if 0 <= n < len(self.rows) and self.can[self.rows[n]] else -1

    def mouseMoveEvent(self, event):
        hot = self.row(event.position().y())
        if hot != self.hot:
            if hot >= 0:
                halt(self.glide_)
                if self.hot < 0:
                    self.lens = float(hot)
                self.glide_ = animate(self, self.lens, float(hot), 170, self.slide, QEasingCurve.OutCubic)
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot >= 0 else Qt.ArrowCursor)
            self.update()

    def slide(self, value):
        self.lens = value
        self.update()

    def enterEvent(self, _):
        self.handles.later.stop()

    def leaveEvent(self, _):
        self.hot = -1
        self.update()
        self.handles.later.start()

    def mouseReleaseEvent(self, event):
        n = self.row(event.position().y())
        if event.button() == Qt.LeftButton and n >= 0:
            self.appear(False)
            self.tile.desk.resize(self.tile, self.rows[n])

    def hideEvent(self, _):
        self.wait.stop()
        self.on, self.t = False, 0.0

    def paintEvent(self, _):
        from ..hotkey import art
        from ..hotkey.panel import LEFT
        from ..studio import text
        p = painter(self)
        whole = QRectF(self.rect())
        open_ = whole.height() * (.35 + .65 * self.t)
        box = QRectF(0, whole.height() - open_ if self.up else 0, whole.width(), open_)
        clip = QPainterPath()
        clip.addRoundedRect(box, 17, 17)
        p.setOpacity(min(1.0, self.t * 1.6))
        p.fillPath(clip, QColor("#0B0B0C"))
        p.setClipPath(clip)
        line = lambda n: QRectF(self.PAD, self.PAD + n * self.ROW, whole.width() - 2 * self.PAD, self.ROW)
        if self.hot >= 0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 38))
            p.drawRoundedRect(line(self.lens).adjusted(0, 1, 0, -1), 12, 12)
        now = self.tile.preset()
        for n, name in enumerate(self.rows):
            row = line(n)
            seen = max(0.0, min(1.0, self.t * (1.6 + .25 * len(self.rows)) - n * .25))         # строки проступают одна за другой
            p.setOpacity(seen * (1.0 if self.can[name] else .34))
            w, h = shelf.SIZES[name]
            k = min(26 / 670, 18 / 330) * (1 if name in "TX" else 1.35)
            spot = QRectF(0, 0, w * k, h * k)
            spot.moveCenter(QPointF(row.left() + 25, row.center().y()))
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.setBrush(QColor(255, 255, 255, 70) if name == now else Qt.NoBrush)
            p.drawRoundedRect(spot, 2.8, 2.8)
            text(p, row.adjusted(50, 0, -30, 0), shelf.TITLES[name], 12.5, "#FFFFFF", 600, align=LEFT)
            if name == now:
                art.sign(p, "ok", QRectF(row.right() - 24, row.center().y() - 7, 14, 14), "#FFFFFF", 2.2)
