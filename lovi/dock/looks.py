"""Живые образцы необычных доков и выбор цвета для настроек Dock."""
import math
import time

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..pace import tune
from ..studio import text
from ..toolparts import painter
from ..voiceparts import cool
from ..widget.shop import scene as desk
from ..widgets import T, reduced_motion
from . import shelf, wild
from .row import Row

NOTES = {"lava": "Капли сливаются и тянутся к мыши", "rope": "Значки на прищепках, качаются", "water": "Плавают, а рядом рыбки", "space": "Дрейфуют над планетой", "neon": "Вывеска ночного бара",
         "horizon": "Программы восходят из-за черты", "dots": "Точка вырастает в программу", "lens": "Под стеклом знак оживает", "string": "Заденешь, и бежит волна",
         "light": "Мышь светит, значки дают тень", "fold": "Бумажная гармошка", "arc": "Шкала, что крутится за мышью", "focus": "Уголки наводятся на значок",
         "notch": "Полка растёт из края экрана", "sharp": "Резкое только под мышью", "negative": "Кружок переворачивает цвета",
         "capsule": "Пилюля с точками раскрывается", "slider": "Плашка переезжает за мышью", "outline": "Круг обводится и заливается"}
LAVAS = ("#000000", "#FFFFFF", "#F0703F", "#E0457B", "#8A5CF0", "#2F7DE8", "#18A98C", "#8CC63F", "#F2B632")
TINTS = ("", "#7B6CF0", "#2F7DE8", "#18A98C", "#8CC63F", "#F2B632", "#F0703F", "#E0457B")


class Demo:
    """Один необычный док в маленьком окошке: своя сцена, свой ряд, мышь гуляет сама или настоящая."""

    def __init__(self, name):
        self.name, self.scene, self.row, self.t, self.last, self.hits, self.was, self.wide = name, wild.SCENES[name](), Row(), 0.0, None, {}, None, 0
        self.t = 1.7 * (sum(map(ord, name)) % 7)                 # соседние образцы не ходят в ногу

    def step(self, dt, wide, size, gap, power, keys, mouse=None):
        self.t += 0 if reduced_motion() else dt
        self.dt, self.wide = dt, wide
        self.row.put(keys)
        if mouse is None:
            half = (self.row.end - self.row.start) * .46
            inside = math.sin(self.t * .42) > -.55 and not reduced_motion()
            self.at = wide / 2 + math.sin(self.t * .95) * half if inside else None
        else:
            self.at = mouse
        self.speed = (self.at - self.was) / dt if self.at is not None and self.was is not None and dt > 0 else 0.0
        self.was = self.at
        self.row.step(dt, {"size": size, "gap": gap, "hover": "zoom", "power": power * self.scene.zoom}, wide, self.at, True)

    def paint(self, p, high, edge, pic, lava, shift=0.0, top=False):
        row, v = self.row, wild.View(self.wide, 0, self.row.size, self.row.gap)
        for key in row.keys:
            cell = row.cells[key]
            if cell.at is not None:
                v.keys.append(key)
                v.x[key], v.big[key], v.near[key] = cell.at + cell.size / 2, cell.size, cell.near
        v.hot, v.t, v.dt, v.speed, v.lava, v.pic = row.hot, self.t, max(.001, min(.05, self.dt)), self.speed, lava, pic
        if self.at is not None:
            v.mouse = self.at, edge + row.size * .8 if top else high - edge - row.size * .8
        v.hits, v.open = {k: self.t - t for k, t in self.hits.items()}, set(v.keys[::2])
        p.save()
        p.translate(shift, 0)
        wild.stage(p, self.name, self.scene, v, high, edge, row.size * self.scene.tall + 14, top)
        p.restore()


class Wilds(QWidget):
    """Плитки с живыми доками. Нажал — встал на место, нажал ещё раз — вернулся обычный."""
    picked = Signal(str)
    HIGH, MIN = 188, 250

    def __init__(self, page, names):
        super().__init__()
        self.page, self.names, self.kind, self.value = page, names, "wild", page.dock.state["wild"]
        self.demos, self.hot, self.mouse, self.beat = [Demo(n) for n in names], None, None, time.monotonic()
        self.setMouseTracking(True)
        self.setAccessibleName("Необычные доки")
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def showEvent(self, _):
        self.beat = time.monotonic()
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def columns(self):
        return max(1, self.width() // self.MIN)

    def resizeEvent(self, _):
        rows = -(-len(self.names) // self.columns())
        self.setFixedHeight(rows * (self.HIGH + 10) - 10)

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * 10) / c
        return QRectF(n % c * (w + 10), n // c * (self.HIGH + 10), w, self.HIGH)

    def pane(self, n):
        return self.cell(n).adjusted(7, 7, -7, -60)

    def live(self):
        now = time.monotonic()
        dt, self.beat = min(.05, now - self.beat), now
        if self.window().isMinimized() or getattr(self.page, "gliding", None) is not None:
            return
        port = QRectF(self.visibleRegion().boundingRect())
        if port.isEmpty():
            return
        keys = self.page.sample()
        for n, demo in enumerate(self.demos):
            pane = self.pane(n)
            if pane.intersects(port):
                size = min(36.0, (pane.width() - 70) / (len(keys) * 1.24))
                demo.step(dt, pane.width(), size, size * .24, 60, keys, self.mouse.x() - pane.left() if self.hot == n and self.mouse is not None and pane.contains(self.mouse) else None)
                self.update(pane.toAlignedRect())
        self.page.album.work()

    def mouseMoveEvent(self, event):
        self.mouse = event.position()
        hot = next((n for n in range(len(self.names)) if self.cell(n).contains(self.mouse)), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = self.mouse = None
        self.update()

    def mousePressEvent(self, event):
        if self.hot is None:
            return
        name = self.names[self.hot]
        demo = self.demos[self.hot]
        key = demo.row.under(event.position().x() - self.pane(self.hot).left())
        if key:
            demo.hits[key] = demo.t
        self.value = "" if name == self.value else name
        self.update()
        self.picked.emit(self.value)

    def paintEvent(self, event):
        p, seen, titles = painter(self), QRectF(event.rect()), dict(shelf.WILDS)
        rest = event.region()                                    # что просят кроме самих картинок: подписи каждый кадр не трогаем
        for n in range(len(self.names)):
            rest = rest.subtracted(QRegion(self.pane(n).toAlignedRect()))
        for n, (name, demo) in enumerate(zip(self.names, self.demos)):
            box = self.cell(n)
            if not box.intersects(seen):
                continue
            on, pane = name == self.value, self.pane(n)
            if rest.intersects(box.toAlignedRect()):
                p.setPen(QPen(QColor(T["ac"]), 1.8) if on else Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .07 if self.hot == n else 0))
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 22, 22)
                text(p, QRectF(box.left() + 18, box.bottom() - 51, box.width() - 60, 22), titles[name], 14.5, T["fg"], 700, align=LEFT)
                text(p, QRectF(box.left() + 18, box.bottom() - 30, box.width() - 30, 18), NOTES[name], 12, T["mu"], 500, align=LEFT, elide=True)
                if on:
                    art.sign(p, "ok", QRectF(box.right() - 34, box.bottom() - 48, 16, 16), T["ac"], 2.4)
            p.save()
            path = QPainterPath()
            path.addRoundedRect(pane, 16, 16)
            p.setClipPath(path)
            desk(p, pane, self.page.clear_paper(), 16)
            if demo.wide:
                p.translate(pane.topLeft())
                demo.paint(p, pane.height(), 8, self.page.portrait, self.page.dock.state["lava"])
            p.restore()


class Fade(QWidget):
    """Мягкий край прокрутки: две полоски цвета фона поверх. Рисуются только они, раздел под ними не переснимаем."""

    def __init__(self, area, deep):
        super().__init__(area)
        self.area, self.deep, self.bar = area, deep, area.verticalScrollBar()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.bar.valueChanged.connect(self.touch)
        self.bar.rangeChanged.connect(self.touch)
        area.viewport().installEventFilter(self)
        self.fit()

    def eventFilter(self, _, event):
        if event.type() == QEvent.Resize:
            self.fit()
        return False

    def fit(self):
        port = self.area.viewport().geometry()
        self.setGeometry(port)
        self.setMask(QRegion(0, 0, port.width(), self.deep).united(QRegion(0, port.height() - self.deep, port.width(), self.deep)))
        self.raise_()

    def touch(self, *_):
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        for much, first, last in ((self.bar.value() - self.bar.minimum(), 0, self.deep), (self.bar.maximum() - self.bar.value(), self.height(), self.height() - self.deep)):
            share = min(1.0, max(0, much) / 40)
            if share <= 0:
                continue
            fill = QLinearGradient(0, first, 0, last)
            for k in range(7):
                t = k / 6
                c = QColor(T["bg"])
                c.setAlphaF(share * (1 - t * t * (3 - 2 * t)))
                fill.setColorAt(t, c)
            p.fillRect(QRectF(0, min(first, last), self.width(), self.deep), fill)


class Tones(QWidget):
    """Цвет: готовые кружки, полоска оттенков и, если нужно, полоска светлоты от чисто чёрного до белого."""
    picked = Signal(str)

    def __init__(self, key, value, tones, light=False):
        super().__init__()
        self.key, self.value, self.tones, self.light, self.held = key, value, tones, light, None
        self.setFixedHeight(46 + 40 * (2 if light else 1))
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Цвет")
        c = QColor(value or "#7B6CF0")
        self.hue, self.level = max(0.0, c.hslHueF()), c.lightnessF()

    def dot(self, n):
        step = min(42.0, (self.width() - 36) / max(1, len(self.tones) - 1))
        return QRectF(1 + n * step, 2, 34, 34)

    def strip(self, n):
        return QRectF(0, 48 + n * 40, self.width(), 26)

    def made(self):
        level = self.level if self.light else .55
        return QColor.fromHslF(self.hue, .86, level).name()

    def take(self, value, own=False):
        self.value = value
        if value and not own:
            c = QColor(value)
            if c.hslSaturationF() > .05:
                self.hue = max(0.0, c.hslHueF())
            self.level = c.lightnessF()
        self.update()
        self.picked.emit(value)

    def drag(self, x):
        share = max(0.0, min(1.0, (x - 19) / max(1, self.width() - 38)))
        if self.held == 0:
            self.hue = min(.999, share)
            if self.light and not .12 < self.level < .92:         # у чёрного и белого оттенка нет: сразу показываем цвет
                self.level = .55
        else:
            self.level = share
        self.take(self.made(), True)

    def mousePressEvent(self, event):
        at = event.position()
        for n, one in enumerate(self.tones):
            if self.dot(n).contains(at):
                return self.take(one)
        self.held = next((n for n in range(2 if self.light else 1) if self.strip(n).adjusted(0, -6, 0, 6).contains(at)), None)
        if self.held is not None:
            self.drag(at.x())

    def mouseMoveEvent(self, event):
        if self.held is not None:
            self.drag(event.position().x())

    def mouseReleaseEvent(self, _):
        self.held = None

    def paintEvent(self, _):
        p = painter(self)
        for n, one in enumerate(self.tones):
            box, on = self.dot(n), one.lower() == self.value.lower()
            if on:
                p.setPen(QPen(QColor(T["ac"]), 2.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(box)
            p.setPen(QPen(blend(T["card"], T["fg"], .22), 1))
            p.setBrush(QColor(one) if one else cool())
            inner = box.adjusted(4.5, 4.5, -4.5, -4.5)
            p.drawEllipse(inner)
            if not one:
                art.sign(p, "x", inner.adjusted(7, 7, -7, -7), T["mu"], 2)
        for n in range(2 if self.light else 1):
            box = self.strip(n)
            fill = QLinearGradient(box.left() + 19, 0, box.right() - 19, 0)
            for k in range(13):
                fill.setColorAt(k / 12, QColor.fromHslF(min(.999, k / 12), .86, .58) if n == 0 else QColor.fromHslF(self.hue, .86, k / 12))
            p.setPen(QPen(blend(T["card"], T["fg"], .14), 1))
            p.setBrush(fill)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 13, 13)
            if n == 0 and not self.value:
                continue
            x = box.left() + 19 + (box.width() - 38) * (self.hue if n == 0 else self.level)
            p.setPen(QPen(QColor(0, 0, 0, 70), 1))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(x - 13, box.top() + 3, 26, 20), 10, 10)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor.fromHslF(self.hue, .86, .58) if n == 0 else QColor(self.made()))
            p.drawRoundedRect(QRectF(x - 8.5, box.top() + 7.5, 17, 11), 5.5, 5.5)
