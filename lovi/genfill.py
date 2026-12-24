"""Заливка в «Фоторедакторе»: выделил область — на фото появился остров, нажал — предмет рассыпался
на точки и появилась заплатка. Сейчас «Убрать» работает на LaMa (та же нейросеть, что у ластика), остальное — позже."""
import math
import os
import random

import numpy as np
from PIL import Image, ImageFilter
from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBitmap, QColor, QConicalGradient, QFontMetricsF, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QRegion,
                           QTransform)
from PySide6.QtWidgets import QLineEdit, QWidget

from . import heavy, stats, store, toolwork
from .llm import lens
from .neural import erasenet, inpaint
from .parts import font
from .widgets import T
from .viewers import sheet

OUT = QEasingCurve(QEasingCurve.OutBack)
SOFT = QEasingCurve(QEasingCurve.InOutCubic)


def ease(x, curve=SOFT):
    return curve.valueForProgress(max(0.0, min(1.0, x)))


def shades():
    """Переливы цвета программы: от него к белому и обратно."""
    base = QColor(T["ac"])
    mix = lambda k: QColor(*(round(a + (255 - a) * k) for a in base.getRgb()[:3]))
    return [mix(k) for k in (0, .15, .75, .2, 0, .1, 0)]


def swirl(angle, alpha=1.0):
    """Конус переливов, который крутится по кругу."""
    grad = QConicalGradient(0, 0, angle)
    for i, name in enumerate(shades()):
        colour = QColor(name)
        colour.setAlphaF(alpha)
        grad.setColorAt(i / (7 - 1), colour)
    return grad


def gray(image):
    """QImage Grayscale8 → numpy (высота, ширина) без хвостов строки."""
    image = image.convertToFormat(QImage.Format_Grayscale8)
    rows = np.asarray(image.constBits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, :image.width()].copy()


class FillLayer(QWidget):
    """Прозрачный слой над фото: рисует выделение, свечение, ход работы и проявление заплатки."""
    selected = Signal(bool)      # есть ли что заливать
    finished = Signal(object)    # проявление закончилось: заплатка легла на фото
    sized = Signal(int)          # колесом изменили кисть

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.tool, self.size, self.rubber = "lasso", 36, False   # rubber: убирать из выделения
        self.mask = None                 # QImage Grayscale8 размером с превью
        self.inside = None               # numpy bool: что выделено
        self.bounds = None               # (x0, y0, x1, y1) в точках превью
        self.phase = "idle"              # idle | busy | reveal
        self.start, self.result_at, self.patch, self.payload = 0.0, 0.0, None, None
        self.trail, self.origin, self.here, self.drawing = [], None, QPointF(), False
        self.stamp, self.born = 0, 0.0   # номер выделения; когда оно появилось
        self.ready = (None, None, [])    # выделение на экране: (ключ, путь, [(кольцо, длина)])
        self.grid = (None, [], 1.0)      # точки внутри него
        self.strong = False              # работает сильная сеть: ей можно куски больше
        self.heavy = False               # выделено больше, чем нейросеть дорисует прилично
        self.shape = QPainterPath()      # выделение векторами в точках превью: чёткое при любом зуме
        self.stroke = []                 # точки текущего мазка кисти (в точках превью)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.hide()

    # --- состояние ---
    def open(self, size):
        """size — размер превью в точках."""
        self.mask = QImage(size[0], size[1], QImage.Format_Grayscale8)
        self.mask.fill(0)
        self.inside = self.bounds = None
        self.shape = QPainterPath()
        self.phase, self.patch = "idle", None
        self.setGeometry(self.view.rect())
        self.show()
        self.raise_()
        self.clock.start(16)

    def close_layer(self):
        self.clock.stop()
        self.hide()
        self.mask = None

    def has(self):
        return self.mask is not None and self.bounds is not None

    def clear(self):
        if self.mask is not None:
            self.mask.fill(0)
        self.shape = QPainterPath()
        self.inside = self.bounds = None
        self.selected.emit(False)
        self.update()

    def set_mask(self, picture):
        """Выделение целиком из PIL-маски (L) размером с превью, например найденное словами."""
        data = np.ascontiguousarray(np.asarray(picture.convert("L").resize(
            (self.mask.width(), self.mask.height()), Image.BILINEAR), np.uint8))
        self.mask = QImage(data.data, data.shape[1], data.shape[0], data.shape[1],
                           QImage.Format_Grayscale8).copy()
        self.shape = outline_of(data > 110)
        self.measure()

    def clear_quiet(self):
        """Снять выделение, не трогая остров (после заливки он показывает «Готово»)."""
        if self.mask is not None:
            self.mask.fill(0)
        self.shape = QPainterPath()
        self.inside = self.bounds = None
        self.update()

    def full_mask(self, size):
        """Выделение в размере исходного фото: белое — стереть. Рисуем векторы сразу в полный
        размер, поэтому край маски чёткий, а не растянутый из превью."""
        if self.shape.isEmpty():
            small = Image.fromarray(gray(self.mask), "L")
            return small.resize(size, Image.BILINEAR)
        big = QImage(size[0], size[1], QImage.Format_Grayscale8)
        big.fill(0)
        paint = QPainter(big)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.scale(size[0] / self.mask.width(), size[1] / self.mask.height())
        paint.fillPath(self.shape, QColor(255, 255, 255))
        paint.end()
        return Image.fromarray(gray(big), "L")

    # --- перевод координат ---
    def frame(self):
        return self.view.area()

    def to_image(self, point):
        area = self.frame()
        if area.isEmpty() or self.mask is None:
            return QPointF()
        k = self.mask.width() / area.width()
        return QPointF((point.x() - area.left()) * k, (point.y() - area.top()) * k)

    # --- мышь ---
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return event.ignore()     # правая и средняя кнопки двигают приближенное фото
        if self.phase != "idle" or self.mask is None:
            return
        self.drawing, self.here = True, event.position()
        self.origin, self.trail = event.position(), [event.position()]
        self.stroke = []
        if self.tool == "brush":
            self.dab(event.position())
        self.update()

    def mouseMoveEvent(self, event):
        if event.buttons() & (Qt.MiddleButton | Qt.RightButton):
            return event.ignore()
        self.here = event.position()
        if self.drawing:
            if self.tool == "lasso":
                self.trail.append(event.position())
            elif self.tool == "brush":
                self.dab(event.position())
        self.update()

    def mouseReleaseEvent(self, event):
        if not self.drawing:
            return event.ignore()
        self.drawing = False
        paint = QPainter(self.mask)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.setPen(Qt.NoPen)
        paint.setBrush(QColor(0, 0, 0) if self.rubber else QColor(255, 255, 255))
        piece = QPainterPath()
        if self.tool == "lasso" and len(self.trail) > 3:
            k = self.mask.width() / max(1.0, self.frame().width())
            piece = smooth_loop([self.to_image(p) for p in self.trail], k)
        elif self.tool == "rect":
            a, b = self.to_image(self.origin), self.to_image(event.position())
            box = QRectF(a, b).normalized()
            if box.width() > 6 and box.height() > 6:
                piece.addRoundedRect(box, 5, 5)
        elif self.tool == "brush" and self.stroke:
            piece = brush_path(steady(self.stroke, 5 * self.mask.width() / max(1.0, self.frame().width())), self.size * self.mask.width() / max(1.0, self.frame().width()))
        if not piece.isEmpty() and self.tool != "brush":
            paint.drawPath(piece)
        paint.end()
        if not piece.isEmpty():
            self.shape = (self.shape.subtracted(piece) if self.rubber else self.shape.united(piece)).simplified()
        self.trail, self.origin, self.stroke = [], None, []
        if self.rubber and not (gray(self.mask) > 0).any():
            return self.clear()
        self.measure()

    def dab(self, point):
        """Мазок кисти сразу в маску."""
        area = self.frame()
        paint = QPainter(self.mask)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.setPen(Qt.NoPen)
        paint.setBrush(QColor(0, 0, 0) if self.rubber else QColor(255, 255, 255))
        k = self.mask.width() / max(1.0, area.width())
        centre = self.to_image(point)
        if self.stroke:      # между событиями мыши — сплошная полоса, а не бусы из кругов
            paint.setPen(QPen(paint.brush().color(), self.size * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            paint.drawLine(self.stroke[-1], centre)
            paint.setPen(Qt.NoPen)
        paint.drawEllipse(centre, self.size * k / 2, self.size * k / 2)
        paint.end()
        self.stroke.append(centre)

    def wheelEvent(self, event):
        if self.tool == "brush" and event.modifiers() & Qt.AltModifier:
            self.size = max(10, min(120, self.size + (4 if event.angleDelta().y() > 0 else -4)))
            self.sized.emit(self.size)
            self.update()
        else:
            event.ignore()      # колесо приближает фото под слоем

    # --- обсчёт выделения ---
    def measure(self):
        """После каждого мазка: рамка и не великовато ли."""
        data = gray(self.mask) > 0
        if not data.any():
            return self.clear()
        ys, xs = np.where(data)
        self.bounds = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        self.inside = data
        self.weigh()
        self.stamp += 1
        self.born = _now()
        self.selected.emit(True)
        self.update()

    def weigh(self):
        """Не великовато ли выделение: у быстрой и сильной сети разные пределы."""
        if self.inside is not None:
            self.heavy = inpaint.too_big(self.inside, *((erasenet.SPOT, erasenet.TOTAL) if self.strong else ()))

    # --- ход работы ---
    def begin(self):
        self.phase, self.start = "busy", _now()

    def abort(self):
        self.phase = "idle"
        self.patch = None

    def reveal(self, picture, payload):
        """Нейросеть закончила: заплатка проявляется волной, потом finished."""
        w, h = self.mask.width(), self.mask.height()
        fresh = picture.convert("RGB").resize((w, h), Image.LANCZOS)
        feather = Image.fromarray(gray(self.mask), "L").filter(
            ImageFilter.GaussianBlur(max(2.0, max(w, h) * .006)))
        rgba = np.dstack([np.asarray(fresh), np.asarray(feather)]).astype(np.uint8)
        rgba[..., :3] = (rgba[..., :3].astype(np.uint16) * rgba[..., 3:4] // 255).astype(np.uint8)
        rgba = np.ascontiguousarray(rgba)
        self.patch = QImage(rgba.data, w, h, w * 4, QImage.Format_RGBA8888_Premultiplied).copy()
        self.payload, self.phase, self.result_at = payload, "reveal", _now()

    # --- рисование ---
    BORN, SWEEP = .55, 1.15      # с: контур прочерчивается; волна проявляет заплатку

    def paintEvent(self, _):
        if self.mask is None:
            return
        area = self.frame()
        if area.isEmpty():
            return
        t = _now()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = self.on_screen(area) if self.bounds is not None and not self.shape.isEmpty() else None
        if path is not None:
            if self.phase == "idle":
                born = ease((t - self.born) / self.BORN)
                self.veil(p, area, path, .42 * born * (0 if self.drawing or self.heavy else 1))
                if self.heavy:
                    red = QColor(T["bad"])
                    red.setAlpha(96)
                    p.fillPath(path, red)
                self.contour(p, path, t, born, .16)
            elif self.phase == "busy":
                e = t - self.start
                self.veil(p, area, path, .42 + .14 * ease(e / .8))
                self.dissolve(p, area, path, e)
                self.contour(p, path, t, 1.0, .55)
            else:
                self.unveil(p, area, path, t - self.result_at)
        if self.phase == "reveal" and t - self.result_at > self.SWEEP + .35:
            self.phase, self.patch = "idle", None
            payload, self.payload = self.payload, None
            QTimer.singleShot(0, lambda: self.finished.emit(payload))
        if self.drawing:
            self.live(p, area)
        elif self.tool == "brush" and self.phase == "idle" and self.underMouse():
            self.ring(p)
        p.end()

    def on_screen(self, area):
        """Выделение на экране. Пересчитываем, только когда поменялось оно само или приближение."""
        key = (area.left(), area.top(), area.width(), id(self.shape), self.stamp)
        if self.ready[0] != key:
            k = area.width() / self.mask.width()
            path = QTransform(k, 0, 0, k, area.left(), area.top()).map(self.shape)
            rings = []
            for ring in path.toSubpathPolygons():
                one = QPainterPath()
                one.addPolygon(ring)
                if one.length() > 12:
                    rings.append((one, one.length()))
            self.ready = (key, path, sorted(rings, key=lambda r: -r[1])[:24])
        return self.ready[1]

    def veil(self, p, area, path, power):
        """Фото вокруг темнеет, выбранное остаётся ярким: сразу видно, что именно уйдёт."""
        if power <= 0:
            return
        around = QPainterPath()
        around.setFillRule(Qt.OddEvenFill)
        around.addRect(QRectF(area))
        around.addPath(path)
        p.fillPath(around, QColor(10, 9, 8, int(255 * power)))

    def contour(self, p, path, t, born, speed):
        """Тонкая линия ровно по краю, по ней бежит комета цвета программы."""
        tone = QColor(T["bad"] if self.heavy else T["ac"])
        p.setBrush(Qt.NoBrush)
        for one, length in self.ready[2]:
            def draw(width, colour, a, b):
                """Кусок контура от a до b (доли длины)."""
                pen = QPen(colour, width, Qt.SolidLine, Qt.RoundCap if b - a < 1 else Qt.FlatCap, Qt.RoundJoin)
                if b - a < 1:
                    whole, part = length / width, max(.01, (b - a) * length / width)
                    pen.setDashPattern([part, max(.01, whole - part)])
                    pen.setDashOffset(-(a % 1) * whole)
                p.setPen(pen)
                p.drawPath(one)
            soft = QColor(tone)
            for width, alpha in ((9, 26), (5, 52)):
                soft.setAlpha(alpha)
                draw(width, soft, 0, born)
            draw(3.2, QColor(0, 0, 0, 90), 0, born)
            draw(1.8, QColor(255, 255, 255, 235), 0, born)
            if born < 1:
                continue
            head = t * speed * min(1.0, 900 / length + .35)
            tail = min(.34, 260 / length)
            for share, width, alpha in ((1, 2.2, 90), (.66, 2.6, 150), (.36, 3.0, 215), (.14, 3.6, 255)):
                soft.setAlpha(alpha)
                draw(width, soft, head - tail * share, head)
            draw(2.2, QColor(255, 255, 255), head - tail * .05, head)

    def dots(self, area):
        """Сетка точек внутри выделения: [(x, y, место волны 0…1, свой характер)] на экране."""
        key = self.ready[0]
        if self.grid[0] != key:
            x0, y0, x1, y1 = self.bounds
            k = area.width() / self.mask.width()
            count = max(1, int(self.inside.sum()) * k * k)
            step = max(7.0, math.sqrt(count / 900)) / k
            points, rng = [], random.Random(7)
            rows = max(1, int((y1 - y0) / step))
            for r in range(rows + 1):
                y = y0 + (r + .5) * step
                for c in range(int((x1 - x0) / step) + 2):
                    x = x0 + (c + (r % 2) * .5) * step
                    if y < self.inside.shape[0] and x < self.inside.shape[1] and self.inside[int(y), int(x)]:
                        points.append((area.left() + x * k, area.top() + y * k, (y - y0) / max(1, y1 - y0), rng.random()))
            self.grid = (key, points, step * k)
        return self.grid[1], self.grid[2]

    def dissolve(self, p, area, path, e):
        """Идёт работа: предмет ровно внутри контура рассыпается на точки, по ним ходит волна."""
        come = ease(e / .9)
        p.fillPath(path, QColor(12, 11, 10, int(150 * come)))
        points, step = self.dots(area)
        # волна ходит сверху вниз и обратно; у каждой точки чуть своё время: выходит живо, а не строем
        phase = e * .62 % 2
        front = SOFT.valueForProgress(phase if phase < 1 else 2 - phase) * 1.3 - .15
        sizes = [[] for _ in range(7)]
        for x, y, place, own in points:
            near = max(0.0, 1 - abs(place + (own - .5) * .16 - front) / .26)
            level = (.16 + .1 * math.sin(e * 3 + own * 6.3) + .74 * near * near) * come
            sizes[min(6, int(level * 7))].append(QPointF(x, y + (own - .5) * 5 * near))
        tone, bright = QColor(T["ac"]), QColor(255, 255, 255)
        for n, group in enumerate(sizes):
            if group:
                share = (n + .5) / 7
                ink = QColor(*(round(a + (b - a) * share) for a, b in zip(tone.getRgb()[:3], bright.getRgb()[:3])))
                ink.setAlphaF(.25 + .75 * share)
                p.setPen(QPen(ink, max(1.2, step * (.14 + .5 * share)), Qt.SolidLine, Qt.RoundCap))
                p.drawPoints(QPolygonF(group))

    def unveil(self, p, area, path, u):
        """Готово: волна проходит сверху вниз и оставляет за собой чистое фото."""
        done = SOFT.valueForProgress(min(1.0, u / self.SWEEP))
        fade = 1 - ease((u - self.SWEEP * .6) / .6)
        box = path.boundingRect()
        front = box.top() + (box.height() + 60) * done - 30
        if self.patch is not None:
            soft = QImage(self.rect().size() * self.devicePixelRatioF(), QImage.Format_ARGB32_Premultiplied)
            soft.setDevicePixelRatio(self.devicePixelRatioF())
            soft.fill(0)
            q = QPainter(soft)
            q.setRenderHint(QPainter.SmoothPixmapTransform)
            q.setClipRect(box.adjusted(-24, -24, 24, 24))
            q.drawImage(area, self.patch)
            edge = QLinearGradient(0, front - 30, 0, front + 30)
            edge.setColorAt(0, QColor(0, 0, 0, 255))
            edge.setColorAt(1, QColor(0, 0, 0, 0))
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.fillRect(QRectF(self.rect()), edge)
            q.end()
            p.drawImage(0, 0, soft)
        self.veil(p, area, path, .56 * fade)
        if done < 1:                                   # точки впереди волны ещё стоят, позади — погасли
            p.save()
            p.setClipRect(QRectF(0, front, self.width(), self.height()))
            self.dissolve(p, area, path, u + 2)
            p.restore()
            p.save()
            p.setClipPath(path)
            beam = QLinearGradient(0, front - 26, 0, front + 10)
            glow = QColor(T["ac"])
            for at, alpha in ((0, 0), (.75, 130), (.92, 235), (1, 0)):
                glow.setAlpha(alpha)
                beam.setColorAt(at, glow)
            p.fillRect(QRectF(box.left() - 4, front - 26, box.width() + 8, 36), beam)
            p.restore()
        p.setOpacity(fade)
        self.contour(p, path, u, 1.0, .55)
        p.setOpacity(1)

    def ring(self, p):
        """Кисть: тонкое кольцо точно по её размеру; ластик — пунктиром."""
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 110), 3.4))
        p.drawEllipse(self.here, self.size / 2, self.size / 2)
        p.setPen(QPen(QColor(255, 255, 255, 240), 1.6, Qt.DashLine if self.rubber else Qt.SolidLine))
        p.drawEllipse(self.here, self.size / 2, self.size / 2)

    def live(self, p, area):
        """Пока обводят: чёткая линия, лёгкая заливка будущего куска и пунктир, которым он замкнётся."""
        tone = QColor(T["bad"] if self.rubber else T["ac"])
        path = QPainterPath()
        if self.tool == "lasso" and self.trail:
            path = flowing(self.trail)
        elif self.tool == "rect" and self.origin is not None:
            path.addRoundedRect(QRectF(self.origin, self.here).normalized(), 6, 6)
        elif self.tool == "brush" and self.stroke:
            k = area.width() / self.mask.width()
            path = QTransform(k, 0, 0, k, area.left(), area.top()).map(QPainterPath(brush_line(self.stroke)))
            tone.setAlpha(120)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tone, self.size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
            return self.ring(p)
        tone.setAlpha(44)
        p.fillPath(path, tone)
        p.setBrush(Qt.NoBrush)
        for width, colour in ((8, QColor(tone.red(), tone.green(), tone.blue(), 60)), (3.4, QColor(0, 0, 0, 100)),
                              (2, QColor(255, 255, 255, 245))):
            p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        if self.tool == "lasso" and len(self.trail) > 3:
            p.setPen(QPen(QColor(255, 255, 255, 150), 1.4, Qt.DashLine, Qt.RoundCap))
            p.drawLine(self.trail[-1], self.trail[0])
            tone.setAlpha(255)
            p.setPen(QPen(QColor(255, 255, 255), 2))
            p.setBrush(tone)
            p.drawEllipse(self.trail[0], 5, 5)


def evenly(points, step, loop):
    """Точки через равные промежутки: у руки они то густо, то пусто."""
    data = np.array([(p.x(), p.y()) for p in points], float)
    if loop:
        data = np.vstack([data, data[:1]])
    steps = np.hypot(*np.diff(data, axis=0).T)
    data = data[np.concatenate([[True], steps > 1e-6])]
    way = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(data, axis=0).T))])
    if len(data) < 2 or way[-1] < 2 * step:
        return data, way[-1]
    count = max(4, int(way[-1] / step))
    marks = np.linspace(0, way[-1], count, endpoint=not loop)
    return np.stack([np.interp(marks, way, data[:, i]) for i in (0, 1)], 1), way[-1]


def seam(data):
    """Конец обводки перехлестнул начало: режем там, где концы ближе всего, и лишний хвостик пропадает."""
    near = max(2, len(data) // 9)
    head, tail = data[:near], data[-near:]
    gaps = np.hypot(*(head[:, None] - tail[None]).transpose(2, 0, 1)) + .02 * (np.arange(near)[:, None] + np.arange(near)[None, ::-1])
    i, j = np.unravel_index(int(gaps.argmin()), gaps.shape)
    return data[i:len(data) - near + j + 1]


def smooth_loop(points, k=1.0):
    """Лассо → плавный замкнутый контур: дрожь руки уходит, форма остаётся. k — точек картинки в точке экрана."""
    from scipy.ndimage import gaussian_filter1d
    data, long_ = evenly(points, 2.5 * k, False)
    path = QPainterPath()
    if len(data) < 12:
        path.addPolygon(QPolygonF(points))
        path.closeSubpath()
        return path
    data, long_ = evenly([QPointF(x, y) for x, y in seam(data)], 2.5 * k, True)
    reach = min(11.0, max(3.5, long_ / k * .008)) / 2.5
    for size in (reach, -reach):        # второй проход возвращает размер: одно сглаживание ужимает контур
        soft = gaussian_filter1d(data, abs(size), axis=0, mode="wrap")
        data = soft if size > 0 else data + (data - soft) * .85
    return curved(data[::3] if len(data) > 60 else data)


def curved(data):
    """Замкнутая кривая через точки (Кэтмелл — Ром)."""
    before, after, next_ = np.roll(data, 1, 0), np.roll(data, -1, 0), np.roll(data, -2, 0)
    one, two = data + (after - before) / 6, after - (next_ - data) / 6
    path = QPainterPath(QPointF(*data[0]))
    for a, b, c in zip(one, two, after):
        path.cubicTo(QPointF(*a), QPointF(*b), QPointF(*c))
    path.closeSubpath()
    return path


def steady(points, reach):
    """Мазок кисти без дрожи; концы остаются на месте."""
    from scipy.ndimage import gaussian_filter1d
    if len(points) < 6:
        return points
    data, _ = evenly(points, max(.5, reach / 3), False)
    if len(data) < 6:
        return points
    made = gaussian_filter1d(data, 3, axis=0, mode="nearest")
    made[0], made[-1] = data[0], data[-1]
    return [QPointF(x, y) for x, y in made]


def flowing(points):
    """Линия под рукой: через середины отрезков, без углов на каждом событии мыши."""
    path = QPainterPath(points[0])
    for a, b in zip(points[1:], points[2:]):
        path.quadTo(a, (a + b) / 2)
    path.lineTo(points[-1])
    return path


def brush_line(points):
    line = QPainterPath(points[0])
    for point in points[1:] or [points[0] + QPointF(.01, 0)]:
        line.lineTo(point)
    return line


def brush_path(points, width):
    """Мазок кисти контуром: линия с круглыми концами нужной толщины."""
    line = QPainterPath(points[0])
    if len(points) == 1:
        line.addEllipse(points[0], width / 2, width / 2)
        return line
    for point in points[1:]:
        line.lineTo(point)
    pen = QPainterPathStroker()
    pen.setWidth(max(1.0, width))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen.createStroke(line).simplified()


def outline_of(inside, side=640):
    """Растровое выделение (numpy bool) → контур QPainterPath в тех же точках. Для скорости
    контур строится по уменьшенной копии и растягивается обратно."""
    high, wide = inside.shape
    k = min(1.0, side / max(high, wide))
    small = Image.fromarray((inside * 255).astype(np.uint8), "L")
    if k < 1:
        small = small.resize((max(1, round(wide * k)), max(1, round(high * k))), Image.BILINEAR)
    bits = np.ascontiguousarray((np.asarray(small) > 127).astype(np.uint8) * 255)
    image = QImage(bits.data, bits.shape[1], bits.shape[0], bits.shape[1], QImage.Format_Grayscale8).copy()
    mono = image.convertToFormat(QImage.Format_Mono, Qt.ThresholdDither)
    mono.invertPixels()    # в QBitmap единица — закрашено
    path = QPainterPath()
    path.addRegion(QRegion(QBitmap.fromImage(mono)))
    path = path.simplified()
    soft = QPainterPath()               # контур шёл по клеткам: лесенку превращаем в кривую
    soft.setFillRule(Qt.OddEvenFill)
    from scipy.ndimage import gaussian_filter1d
    for loop in path.toSubpathPolygons():
        data, long_ = evenly(list(loop), 1.0, True)
        if long_ < 12:
            continue
        soft.addPath(curved(gaussian_filter1d(data, 2.2, axis=0, mode="wrap")[::3]))
    path = soft if not soft.isEmpty() else path
    return QTransform.fromScale(wide / bits.shape[1], high / bits.shape[0]).map(path)


def _now():
    import time
    return time.monotonic()


def star(path, cx, cy, r):
    """Четырёхлучевая звезда с вогнутыми сторонами."""
    path.moveTo(cx, cy - r)
    for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r)):
        pass
    k = r * .16
    path.cubicTo(cx + k, cy - k, cx + k, cy - k, cx + r, cy)
    path.cubicTo(cx + k, cy + k, cx + k, cy + k, cx, cy + r)
    path.cubicTo(cx - k, cy + k, cx - k, cy + k, cx - r, cy)
    path.cubicTo(cx - k, cy - k, cx - k, cy - k, cx, cy - r)
    path.closeSubpath()


def sparkle(p, centre, size, colour):
    """Заливная «искра»: большая звезда и маленькая рядом. Читается и на 16 px."""
    r = size / 2
    big = QPainterPath()
    star(big, centre.x() - r * .12, centre.y() + r * .1, r * .78)
    small = QPainterPath()
    star(small, centre.x() + r * .6, centre.y() - r * .62, r * .36)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(colour), size * .06, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(colour))
    p.drawPath(big)
    p.drawPath(small)
    p.restore()


def solid(p, box, radius):
    """Сплошная плашка цвета карточек программы, с мягкой тенью."""
    p.save()
    p.setPen(Qt.NoPen)
    inner = box.adjusted(1, 1, -1, -3)
    for i, alpha in enumerate((10, 14, 18)):
        p.setBrush(QColor(20, 12, 6, alpha))
        p.drawRoundedRect(inner.adjusted(-3 + i, 3 - i, 3 - i, 5 - i), radius, radius)
    p.setBrush(QColor(T["card"]))
    p.setPen(QPen(QColor(T["line"]), 1))
    p.drawRoundedRect(inner, radius, radius)
    p.restore()


# --- остров ----------------------------------------------------------------------------------
PRESETS = (("rm", "rubber", "Убрать"),)   # «Фон» и «Заменить» по тексту убраны (п.9): остался LaMa


class Island(QWidget):
    """Стеклянная капсула на фото. Состояния: choose → busy → done. Рисуется целиком сама."""
    go = Signal()
    stop = Signal()
    clear = Signal()
    revert = Signal()
    again = Signal()           # «Ещё»: тот же выбор другим вариантом
    picked = Signal(str)       # выбрали «Убрать», «Фон» или «Заменить»
    soon = Signal(str)         # нажали то, чего ещё нет
    models = Signal()          # сменить сеть: быстрая или сильная

    HEIGHT = 56

    def __init__(self, parent):
        super().__init__(parent)
        self.state, self.shown = "choose", False
        self.preset, self.thumb_from, self.thumb_at = "rm", 0.0, -1.0
        self.change_at, self.came_at = -1.0, -1.0
        self.share, self.caption = 0.0, ""
        self.model = ""
        self.hits = []
        self.prompt = QLineEdit(self)   # что нарисовать: нужно только для «Фон» и «Заменить»
        self.prompt.setFrame(False)
        self.prompt.setMaxLength(240)
        self.prompt.setStyleSheet("QLineEdit { background: transparent; border: none; "
                                  "color: #1c1917; font-size: 13px; font-weight: 600; "
                                  "selection-background-color: #c9b8ff; }")
        self.prompt.returnPressed.connect(self.go.emit)
        self.prompt.hide()
        self.hover = ""
        self.centre, self.bottom = 0, 0
        self.width_now, self.width_from, self.width_to, self.width_at = 300.0, 300.0, 300.0, 0.0
        self.setMouseTracking(True)
        self.setFixedHeight(self.HEIGHT)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.hide()

    # --- размеры ---
    def label_width(self, text):
        return QFontMetricsF(font(12, True)).horizontalAdvance(text)

    def wide_for(self, state):
        if state == "busy":
            return 8 + 36 + 150 + 82 + 8
        if state == "done":
            return 8 + 36 + 70 + (86 if self.strong else 0) + 126 + 8
        return 8 + (self.MANY if self.heavy else self.GO + 6 + self.CHIP) + 6 + 34 + 8

    FREE = 196   # поле «что нарисовать»
    GO = 116     # кнопка «Убрать»
    MANY = 292   # вместо неё, когда выделено слишком много
    CHIP = 108   # какой сетью: «Быстро» или «Сильно»
    heavy = False
    strong = False
    flip_at = -9.0

    def generative(self):
        return False   # генерации по описанию больше нет

    def sync_field(self):
        """Поле описания видно только когда выбрана заливка по тексту и остров ждёт выбора."""
        want = self.generative() and self.state == "choose" and self.shown
        if want != self.prompt.isVisible():
            self.prompt.setVisible(want)
            if want:
                self.prompt.setPlaceholderText("Фон по смыслу" if self.preset == "bg"
                                               else "Чем заменить?")

    def seg_width(self):
        return 16 + sum(40 + (self.label_width(n) + 8 if k == self.preset else 0) for k, _, n in PRESETS)

    def settle(self, state=None, instant=False):
        if state and state != self.state:
            self.state, self.change_at = state, _now()
        self.sync_field()
        self.width_from, self.width_to, self.width_at = self.width_now, float(self.wide_for(self.state)), _now()
        if instant:
            self.width_now = self.width_to
        self.place()
        self.clock.start(16)

    def place(self):
        self.setFixedWidth(int(round(self.width_now)))
        self.move(int(self.centre - self.width_now / 2), int(self.bottom - self.HEIGHT))

    def anchor(self, centre, bottom):
        self.centre, self.bottom = centre, bottom
        self.place()

    def show_island(self, on):
        if on == self.shown:
            return
        self.shown, self.came_at = on, _now()
        self.sync_field()
        if on:
            self.width_now = self.width_to = float(self.wide_for(self.state))
            self.place()
            self.show()
            self.raise_()
        self.clock.start(16)

    def tick(self):
        t = _now()
        if abs(self.width_now - self.width_to) > .4:
            k = ease((t - self.width_at) / .5, OUT)
            self.width_now = self.width_from + (self.width_to - self.width_from) * k
            self.place()
        if not self.shown and t - self.came_at > .4:
            self.hide()
            self.clock.stop()
            return
        self.update()

    def pick(self, key):
        if key == self.preset:
            return
        self.thumb_from = self.thumb_x(self.preset)
        self.preset, self.thumb_at = key, _now()
        self.settle()
        self.picked.emit(key)
        if self.generative() and self.state == "choose":
            self.prompt.setFocus()

    def thumb_x(self, key):
        x = 8 + 8
        for k, _, name in PRESETS:
            if k == key:
                return x
            x += 40 + (self.label_width(name) + 8 if k == self.preset else 0)
        return x

    # --- рисование ---
    def paintEvent(self, _):
        t = _now()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        come = ease((t - self.came_at) / .45, OUT) if self.shown else 1 - ease((t - self.came_at) / .3)
        p.setOpacity(max(0.0, min(1.0, come)))
        p.translate(0, (1 - come) * 16)
        box = QRectF(0, 0, self.width(), self.HEIGHT)
        solid(p, box, self.HEIGHT / 2)
        if self.state == "busy":
            self.border(p, box, t)
        self.hits = []
        fade = ease((t - self.change_at) / .3) if self.change_at > 0 else 1.0
        p.setOpacity(max(0.0, min(1.0, come)) * fade)
        getattr(self, "draw_" + self.state)(p, box, t)
        p.end()

    def border(self, p, box, t):
        gradient = QConicalGradient(box.center(), -t * 160 % 360)
        for i, name in enumerate(shades()):
            gradient.setColorAt(i / (7 - 1), QColor(name))
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(gradient, 2.4))
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), self.HEIGHT / 2 - 1, self.HEIGHT / 2 - 1)
        p.restore()

    def ink(self):
        return QColor(T["fg"])

    def tone(self, alpha):
        """Полупрозрачная подложка цвета текста: тёмная в светлой теме, светлая в тёмной."""
        colour = QColor(T["fg"])
        colour.setAlpha(alpha)
        return colour

    def draw_choose(self, p, box, t):
        """Одна главная кнопка «Убрать» (акцент, искра) и крестик «снять выделение»."""
        goer = QRectF(8, 8, self.MANY if self.heavy else self.GO, 40)
        if self.heavy and self.strong:
            p.setPen(self.ink())
            p.setFont(font(13, True))
            p.drawText(goer, Qt.AlignCenter, "Слишком много: до седьмой части кадра")
            return self.draw_kill(p, goer)
        if self.heavy:                      # быстрой сети не по силам: предлагаем ту, что справится
            self.hits.append((goer, "model"))
            p.setPen(Qt.NoPen)
            p.setBrush(self.tone(46 if self.hover == "model" else 28))
            p.drawRoundedRect(goer, 20, 20)
            self.draw_power(p, QPointF(goer.left() + 24, goer.center().y()), True, t)
            p.setPen(self.ink())
            p.setFont(font(13, True))
            p.drawText(goer.adjusted(44, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, "Крупно: включить сильную сеть")
            return self.draw_kill(p, goer)
        self.hits.append((goer, "go"))
        p.setPen(Qt.NoPen)
        lift = QColor(T["ac"])
        if self.hover == "go":
            lift = lift.lighter(108)
        p.setBrush(lift)
        p.drawRoundedRect(goer, 20, 20)
        sparkle(p, QPointF(goer.left() + 24, goer.center().y()), 18, T["on"])
        p.setPen(QColor(T["on"]))
        p.setFont(font(13, True))
        p.drawText(goer.adjusted(42, 0, -14, 0), Qt.AlignVCenter | Qt.AlignLeft, "Убрать")
        chip = QRectF(goer.right() + 6, 11, self.CHIP, 34)
        self.hits.append((chip, "model"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(40 if self.hover == "model" else 22))
        p.drawRoundedRect(chip, 17, 17)
        self.draw_power(p, QPointF(chip.left() + 19, chip.center().y()), self.strong, t)
        # слово перелистывается вверх, как табло
        turn = ease((t - self.flip_at) / .38)
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(chip, 17, 17)
        p.setClipPath(shape)
        p.setFont(font(12, True))
        base = p.opacity()
        for word, move, alpha in (("Быстро" if self.strong else "Сильно", -22 * turn, 1 - turn),
                                  ("Сильно" if self.strong else "Быстро", 22 * (1 - turn), turn)):
            if alpha > .01:
                p.setOpacity(base * alpha)
                p.setPen(self.ink())
                p.drawText(chip.adjusted(35, move, 0, move), Qt.AlignVCenter | Qt.AlignLeft, word)
        p.restore()
        self.draw_kill(p, chip)

    def draw_power(self, p, at, strong, t):
        """Молния — быстрая сеть, искра с переливом — сильная."""
        if strong:
            p.save()
            p.translate(at)
            p.setPen(Qt.NoPen)
            p.setBrush(swirl(t * 60 % 360, .34))
            p.drawEllipse(QPointF(0, 0), 11, 11)
            p.restore()
            return sparkle(p, at, 16, T["ac"])
        p.setPen(QPen(QColor(T["mu"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF([at + QPointF(x, y) for x, y in ((1.5, -8), (-5, 1.5), (-.5, 1.5), (-1.5, 8), (5, -1.5), (.5, -1.5))]))

    def draw_kill(self, p, goer):
        kill = QRectF(goer.right() + 6, 11, 34, 34)
        self.hits.append((kill, "clear"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(30 if self.hover == "clear" else 0))
        p.drawEllipse(kill)
        lens.draw(p, "close", kill.center(), 15, QColor(T["mu"]))

    def draw_busy(self, p, box, t):
        ink = self.ink()
        orb = QPointF(8 + 18 + 4, 28)
        p.save()
        p.translate(orb)
        p.rotate(t * 330 % 360)
        p.setPen(Qt.NoPen)
        p.setBrush(swirl(0))
        p.drawEllipse(QPointF(0, 0), 13, 13)
        p.restore()
        p.setPen(ink)
        p.setFont(font(13, True))
        p.drawText(QRectF(54, 8, 150, 22), Qt.AlignVCenter | Qt.AlignLeft, self.caption or "Рисую заплатку")
        bar = QRectF(54, 36, 134, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(30))
        p.drawRoundedRect(bar, 2, 2)
        fill = QRectF(bar.left(), bar.top(), max(6.0, bar.width() * self.share), bar.height())
        line = QLinearGradient(bar.left(), 0, bar.right(), 0)
        for i, name in enumerate(shades()[:-1]):
            line.setColorAt(i / (7 - 2), QColor(name))
        p.setBrush(line)
        p.drawRoundedRect(fill, 2, 2)
        stop = QRectF(self.width() - 8 - 70, 10, 70, 36)
        self.hits.append((stop, "stop"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(28 if self.hover != "stop" else 45))
        p.drawRoundedRect(stop, 18, 18)
        p.setPen(ink)
        p.setFont(font(12, True))
        p.drawText(stop, Qt.AlignCenter, "Стоп")

    def draw_done(self, p, box, t):
        ink = self.ink()
        pop = ease((t - self.change_at) / .6, OUT) if self.change_at > 0 else 1.0
        centre = QPointF(8 + 18 + 4, 28)
        p.save()
        p.translate(centre)
        p.scale(max(.01, pop), max(.01, pop))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2f9e6b"))
        p.drawEllipse(QPointF(0, 0), 14, 14)
        p.restore()
        lens.draw(p, "check", centre, 16 * max(.01, pop), QColor("#ffffff"), 2.4)
        p.setPen(ink)
        p.setFont(font(13, True))
        p.drawText(QRectF(54, 8, 80, 40), Qt.AlignVCenter | Qt.AlignLeft, "Готово")
        if self.strong:                     # у сильной сети каждый раз новый вариант
            more = QRectF(self.width() - 8 - 118 - 8 - 78, 10, 78, 36)
            self.hits.append((more, "again"))
            p.setPen(Qt.NoPen)
            p.setBrush(self.tone(28 if self.hover != "again" else 45))
            p.drawRoundedRect(more, 18, 18)
            lens.draw(p, "retry", QPointF(more.left() + 20, more.center().y()), 15, ink)
            p.setPen(ink)
            p.setFont(font(12, True))
            p.drawText(QRectF(more.left() + 34, more.top(), 44, 36), Qt.AlignVCenter | Qt.AlignLeft, "Ещё")
        back = QRectF(self.width() - 8 - 118, 10, 118, 36)
        self.hits.append((back, "revert"))
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone(28 if self.hover != "revert" else 45))
        p.drawRoundedRect(back, 18, 18)
        lens.draw(p, "undo", QPointF(back.left() + 22, back.center().y()), 16, ink)
        p.setPen(ink)
        p.setFont(font(12, True))
        p.drawText(QRectF(back.left() + 38, back.top(), 78, 36), Qt.AlignVCenter | Qt.AlignLeft, "Вернуть")

    # --- мышь ---
    def where(self, point):
        for rect, key in self.hits:
            if rect.contains(point):
                return key
        return ""

    def mouseMoveEvent(self, event):
        key = self.where(event.position())
        if key != self.hover:
            self.hover = key
            self.setCursor(Qt.PointingHandCursor if key else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = ""
        self.update()

    def mousePressEvent(self, event):
        key = self.where(event.position())
        if key in ("rm", "bg", "sw"):
            self.pick(key)
        elif key == "again":
            self.again.emit()
        elif key == "model":
            self.models.emit()
        elif key == "go":
            self.go.emit()
        elif key == "stop":
            self.stop.emit()
        elif key == "clear":
            self.clear.emit()
        elif key == "revert":
            self.revert.emit()
        event.accept()


# --- связка с «Фоторедактором» ---------------------------------------------------------------
class Tools(QWidget):
    """Колонка с инструментами выделения: лассо, рамка, кисть, «вернуть» и «по слову».
    Под кистью и резинкой выезжает вертикальный ползунок размера."""
    chosen = Signal(str)
    sized = Signal(int)

    ITEMS = (("lasso", "Лассо"), ("rect", "Прямоугольник"), ("brush", "Кисть"),
             ("rubber", "Вернуть: стереть часть выделения"), ("word", "Выделить словами"))
    ICONS = {"lasso": "lasso", "rect": "marquee", "brush": "brush", "rubber": "rubber", "word": "text"}
    SLIDER = 96

    def __init__(self, parent):
        super().__init__(parent)
        self.tool, self.hover, self.hits, self.size = "lasso", "", [], 36
        self.track, self.drag = QRectF(), False
        self.setMouseTracking(True)
        self.fit()
        self.hide()

    def has_slider(self):
        return self.tool in ("brush", "rubber")

    def fit(self):
        self.setFixedSize(52, 8 + 44 * len(self.ITEMS) + 8 + (self.SLIDER + 14 if self.has_slider() else 0))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        solid(p, QRectF(0, 0, self.width(), self.height()), 26)
        self.hits = []
        for i, (key, tip) in enumerate(self.ITEMS):
            rect = QRectF(6, 8 + i * 44, 40, 40)
            self.hits.append((rect, key))
            on = key == self.tool
            p.setPen(Qt.NoPen)
            hover = QColor(T["fg"])
            hover.setAlpha(22 if self.hover == key else 0)
            p.setBrush(QColor(T["ac"]) if on else hover)
            p.drawEllipse(rect)
            lens.draw(p, self.ICONS[key], rect.center(), 21, QColor(T["on"] if on else T["fg"]))
        if self.has_slider():
            top = 8 + 44 * len(self.ITEMS) + 6
            self.track = QRectF(18, top, 16, self.SLIDER)
            mid = self.track.center().x()
            groove = QColor(T["fg"])
            groove.setAlpha(40)
            p.setPen(QPen(groove, 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(mid, self.track.top() + 6), QPointF(mid, self.track.bottom() - 6))
            share = (self.size - 10) / 110
            y = self.track.bottom() - 6 - share * (self.SLIDER - 12)
            p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(mid, self.track.bottom() - 6), QPointF(mid, y))
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(QColor(T["card"]))
            p.drawEllipse(QPointF(mid, y), 7, 7)
        p.end()

    def set_size(self, size, tell=True):
        self.size = max(10, min(120, int(size)))
        self.update()
        if tell:
            self.sized.emit(self.size)

    def slide(self, y):
        share = 1 - (y - self.track.top() - 6) / max(1.0, self.SLIDER - 12)
        self.set_size(10 + 110 * max(0.0, min(1.0, share)))

    def mouseMoveEvent(self, event):
        if self.drag:
            return self.slide(event.position().y())
        key = next((k for r, k in self.hits if r.contains(event.position())), "")
        if key != self.hover:
            self.hover = key
            self.setToolTip(dict(self.ITEMS).get(key, ""))
            self.update()

    def mouseReleaseEvent(self, _):
        self.drag = False

    def leaveEvent(self, _):
        self.hover = ""
        self.update()

    def mousePressEvent(self, event):
        if self.has_slider() and self.track.adjusted(-8, 0, 8, 0).contains(event.position()):
            self.drag = True
            self.slide(event.position().y())
        for rect, key in self.hits:
            if rect.contains(event.position()):
                if key != "word":
                    self.tool = key
                    self.fit()
                self.chosen.emit(key)
                self.update()
        event.accept()


class GenFill(QObject):
    """Режим «Убрать объект» внутри PhotoEdit: слой, остров, инструменты и нейросеть в фоне."""

    def __init__(self, editor):
        super().__init__(editor)
        from .toolbox import Work
        self.editor = editor
        self.layer = FillLayer(editor.view)
        self.island = Island(editor)
        self.tools = Tools(editor)
        self.work = Work(self)
        self.on = False
        self.undo = None          # (индекс, прежний путь, его настройки кадра)
        self.layer.selected.connect(self.selected)
        self.layer.finished.connect(self.landed)
        self.island.go.connect(self.start)
        self.island.stop.connect(self.cancel)
        self.island.clear.connect(self.layer.clear)
        self.island.revert.connect(self.revert)
        self.island.again.connect(self.again)
        self.island.picked.connect(lambda _: self.label())
        self.last = None          # (выделение PIL, описание, режим) для кнопки «Ещё»
        self.island.soon.connect(lambda text: editor.box.say(text))
        self.island.models.connect(self.switch)
        self.tools.chosen.connect(self.choose_tool)
        self.tools.sized.connect(self.set_brush)
        self.layer.sized.connect(lambda size: self.tools.set_size(size, False))
        self.work.progress.connect(self.progress)
        self.work.finished.connect(self.finished)

    # --- вход и выход ---
    def blocked(self):
        e = self.editor
        if not e.paths or e.small is None:
            return "Сначала открой фото"
        if photo_framed(e):
            return "«Убрать объект» работает на целом кадре: сбрось поворот, наклон и обрезку"
        problem = toolwork.unsupported()
        return ("Здесь не получится: нужна macOS 14 или новее" if problem else "")

    def toggle(self):
        if self.on:
            return self.leave()
        problem = self.blocked()
        if problem:
            return self.editor.box.say(problem)
        self.on = True
        self.apply_strong(bool(self.editor.box.host.settings.get(erasenet.CHOICE)))
        self.variant = 0
        self.label()
        self.layer.open(self.editor.small.size)
        self.tools.show()
        self.tools.raise_()
        self.editor.arrange()
        self.editor.box.say("Выдели область: лассо, рамка или кисть")
        if not self.layer.strong and inpaint.ready() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            heavy.wake_eraser()          # пока человек выделяет, нейросеть уже открывается

    def leave(self):
        if self.work.running:
            self.work.cancel()
        self.on = False
        self.layer.close_layer()
        self.island.show_island(False)
        self.tools.hide()
        self.island.settle("choose", True)
        self.editor.arrange()

    def arrange(self):
        """Вызывается из arrange() страницы: ставим остров и инструменты по размеру фото."""
        e = self.editor
        area = e.photo_area()
        if self.on:
            self.layer.setGeometry(e.view.rect())
            self.tools.move(area.left() + 12, area.center().y() - self.tools.height() // 2)
            self.tools.raise_()
        low, zoom = area.bottom() - 16, getattr(e, "zoombar", None)
        if zoom is not None and area.center().x() + 150 > zoom.x():      # узко: встаём над лупой, а не на неё
            low = zoom.y() - 10
        self.island.anchor(area.center().x(), low)
        if self.island.isVisible():
            self.island.raise_()

    def store(self):
        from .llm import store as model_store
        return model_store.Store(self.editor.box.host.settings.get("llm_folder") or None)

    def switch(self):
        """«Быстро» ↔ «Сильно». Сильную сеть один раз надо скачать, поэтому сперва спрашиваем."""
        if self.layer.strong or erasenet.ready():
            return self.set_strong(not self.layer.strong)
        from .llm.sure import Ask
        Ask(self.editor.window(), "Сильная нейросеть",
            "Рисует фон заново: дерево, плитку, блики. Берёт предметы до седьмой части кадра. "
            f"Скачаю {max(1, round(erasenet.left() / 1e9))} ГБ, один раз. С видеокартой это быстро, без неё предмет займёт пару минут.",
            yes="Включить", no="Не сейчас", on_yes=lambda: self.set_strong(True), danger=False, high=268)

    def set_strong(self, on):
        settings = self.editor.box.host.settings
        settings[erasenet.CHOICE] = on
        store.save_settings(settings)
        self.apply_strong(on)

    def apply_strong(self, on):
        if on != self.island.strong:
            self.island.flip_at = _now()
        self.layer.strong = self.island.strong = on
        self.layer.weigh()
        self.layer.update()
        self.island.heavy = self.layer.has() and self.layer.heavy
        self.island.settle()

    def label(self):
        """Модель в интерфейсе не называем: человеку важен результат, а не имя нейросети."""
        self.island.update()

    def choose_tool(self, key):
        """Лассо, рамка, кисть и «вернуть» ставятся в слой; «по слову» спрашивает, что искать."""
        if key == "word":
            return self.ask_words()
        self.layer.rubber = key == "rubber"
        self.layer.tool = "brush" if key == "rubber" else key
        self.layer.update()
        self.arrange()

    def set_brush(self, size):
        self.layer.size = size
        self.layer.update()

    def ask_words(self):
        text, ok = sheet.text(self.editor, "Выделить словами", "Что выделить на фото?")
        if ok and text.strip():
            self.select_words(text.strip())

    def select_words(self, what):
        """Выделить названное словами (CLIPSeg ищет, заливка потом убирает)."""
        from .neural import findobject
        from .toolbox import Work
        words = findobject.english(what)
        if not words or not self.on:
            return self.editor.box.say("Не понял, что выделить: обведи сам")
        if getattr(self, "finder", None) is None:
            self.finder = Work(self)
            self.finder.finished.connect(self.found)
        picture = self.editor.small

        def job(progress, cancelled):
            if not findobject.ready():
                findobject.prepare(progress, cancelled)
            return findobject.find(picture, words)

        self.editor.box.say("Ищу на фото: " + what)
        self.finder.start(job)

    def found(self, mask, error, stopped):
        if error or stopped:
            return self.editor.box.say("Не получилось найти: " + (error or "остановлено"))
        if mask is None:
            return self.editor.box.say("Такого на фото не нашёл: обведи сам")
        if self.on and self.layer.mask is not None:
            self.layer.set_mask(mask)

    def reset(self):
        """Открыли другое фото: прежнее выделение не подходит."""
        if self.on:
            self.layer.open(self.editor.small.size)
            self.island.show_island(False)
            self.island.settle("choose", True)

    # --- ход ---
    def selected(self, has):
        if self.work.running:
            return
        self.island.heavy = has and self.layer.heavy
        if has:
            self.island.settle("choose", True)
        self.island.show_island(has)
        self.arrange()

    def start(self):
        if self.work.running or not self.layer.has():
            return
        e = self.editor
        if self.layer.heavy:
            return e.box.say(inpaint.HUGE.capitalize()) if self.layer.strong else self.switch()
        index = e.index
        path = e.paths[index]
        source = e.erased.get(path, path)
        try:
            picture = toolwork.load_picture(source)[0]
        except Exception as problem:
            return e.box.say(str(problem).capitalize())
        if picture.mode == "RGBA" and picture.getchannel("A").getextrema()[0] == 255:
            picture = picture.convert("RGB")
        selection = self.layer.full_mask(picture.size)
        self.job_for = (index, path)
        mode = self.island.preset
        words = self.island.prompt.text().strip()
        job = self.erase_job(picture, selection)
        self.last = (selection, words, mode)
        self.island.share, self.island.caption = 0.0, "Готовлюсь"
        self.island.settle("busy")
        self.layer.begin()
        self.work.start(job)
        e.box.busy.emit()

    def erase_job(self, picture, selection):
        strong, variant = self.layer.strong, self.variant

        def job(progress, cancelled):
            (erasenet if strong else inpaint).prepare(progress, cancelled)
            progress(0.0, "Рисую фон заново" if strong else "Дорисовываю фон")
            return inpaint.erase(picture, selection, progress, cancelled, strong=strong, variant=variant)
        return job

    def again(self):
        """«Ещё»: возвращаем прежнее фото, выделение на месте, рисуем другим вариантом."""
        if self.work.running or not self.last or not self.undo:
            return
        selection, words, mode = self.last
        self.revert()
        self.layer.set_mask(selection)
        self.island.preset = mode
        self.island.prompt.setText(words)
        self.island.settle("choose", True)
        self.label()
        self.variant += 1
        self.start()

    def progress(self, share, caption):
        self.island.share = share
        self.island.caption = caption if len(caption) < 24 else caption[:23] + "…"

    def cancel(self):
        if self.work.running:
            self.work.cancel()

    def finished(self, result, error, stopped):
        self.editor.box.busy.emit()
        if error or stopped or result is None:
            self.layer.abort()
            self.island.settle("choose")
            self.island.show_island(self.layer.has())
            if error:
                stats.track("tool.fail")
                self.editor.box.say("Не получилось: " + error)
            return
        self.layer.reveal(result, result)

    def landed(self, picture):
        """Заплатка проявилась: кладём её в фото, остров показывает «Готово»."""
        e = self.editor
        index, path = self.job_for
        if index >= len(e.paths) or e.paths[index] != path:
            return self.layer.clear()
        prior = dict(e.frames.get(path, {}))
        e.swap_picture(index, picture)
        self.undo = (index, path, prior)
        self.layer.clear_quiet()
        self.island.settle("done")
        self.island.show_island(True)
        stats.track("tool.eraser" if self.last is None or self.last[2] == "rm" else "tool.genfill")

    def revert(self):
        if not self.undo:
            return
        index, path, prior = self.undo
        e = self.editor
        if index < len(e.paths):
            now = e.paths[index]
            e.frames[path] = e.frames.pop(now, prior)
            e.paths[index] = path
            e.outputs = []
            e.show_at(index, keep=False)
            e.refresh()
        self.undo = None
        self.island.show_island(False)
        self.island.settle("choose", True)
        self.layer.open(e.small.size)


def photo_framed(editor):
    from . import photo
    return photo.framed(editor.look)
