"""Окошко у трея на Mac: три стеклянные капли (файл, качество с линзой, круглая кнопка)."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen

from . import clip
from .parts import font
from .widgets import T

DONE_DRAW = .6  # за сколько секунд прорисовывается галочка


def faded(name, alpha):
    colour = QColor(T.get(name, name))
    colour.setAlphaF(alpha)
    return colour


class GlassDrop(clip.Drop):
    COUNT = 6
    SIZE = (350, 158)

    def __init__(self):
        super().__init__()
        self.reset()

    def reset(self):
        self.held, self.glide, self.speed, self.stretch = False, 0.0, 0.0, 0.0
        self.shown, self.finished, self.mouse_x = 0.0, 0.0, 0.0

    # --- жизнь ---
    def offer(self, url):
        self.reset()
        super().offer(url)

    def fill(self, info, settings):
        super().fill(info, settings)
        self.choices = self.ascending(self.choices)
        self.pick = self.start(info, settings)
        self.glide = float(self.pick)

    @staticmethod
    def ascending(choices):
        """Видео от лёгкого к крупному, звук в конце; у фото порядок прежний."""
        video = [c for c in choices if c[3].startswith("Видео")]
        return video[::-1] + choices[len(video):] if video else choices

    def done(self):
        if self.state != "done":
            self.finished = time.monotonic()
        super().done()

    def tick(self):
        if self.held:
            self.left = clip.LIFE
            self.stretch *= .85
        else:  # пружина: капля догоняет выбранное качество с лёгким перелётом
            self.speed = (self.speed + (self.pick - self.glide) * .2) * .62
            self.glide += self.speed
            self.stretch = min(abs(self.speed) * .9, .4)
        self.shown += (self.progress - self.shown) * .12
        super().tick()

    # --- мышь ---
    def track(self):
        card = self.card()
        return QRectF(card.left(), card.top() + 70, card.width() - 60, 52)

    def slot(self):
        return (self.track().width() - 8) / max(len(self.choices), 1)

    def drag(self, x):
        place = (x - self.track().left() - 4) / self.slot() - .5
        place = max(0.0, min(len(self.choices) - 1.0, place))
        self.stretch = min(abs(x - self.mouse_x) / 40, .45)
        self.mouse_x, self.glide, self.pick = x, place, int(place + .5)
        self.left = clip.LIFE
        self.update()

    def mousePressEvent(self, event):
        if (event.button() == Qt.LeftButton and self.state == "ask" and self.choices
                and not self.leave and self.track().contains(event.position())):
            self.held, self.mouse_x, self.speed = True, event.position().x(), 0.0
            self.drag(event.position().x())

    def mouseMoveEvent(self, event):
        if self.held:
            self.drag(event.position().x())
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.held:
            self.held = False
            self.update()
        else:
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.angleDelta().x()
        if self.state == "ask" and self.choices and delta:
            self.pick = max(0, min(len(self.choices) - 1, self.pick + (1 if delta < 0 else -1)))
            self.left = clip.LIFE
            self.update()

    def under(self):
        return self.held or super().under()

    # --- рисунок ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        card = self.card()
        if self.leave:  # стягивается к значку в строке меню
            k = min(self.leave / .75, 1.0)
            k = k * k * (3 - 2 * k)
            spot = self.drop_spot()
            p.setOpacity(1 - min(max((self.leave - .45) / .55, 0.0), 1.0))
            p.translate(spot)
            p.scale(1 - .85 * k, 1 - .85 * k)
            p.translate(-spot)
        elif self.t < 1:  # въезжает справа, как системное уведомление
            k = 1 - (1 - self.t) ** 3
            p.setOpacity(min(self.t * 2.5, 1.0))
            p.translate((card.width() + clip.PAD) * (1 - k), 0)
        self.hits = {}
        self.paint_info(p, card)
        self.paint_quality(p)
        self.paint_button(p, QRectF(card.right() - 52, card.top() + 70, 52, 52))
        self.paint_note(p, card)
        if self.leave:
            self.hits = {}

    def glass(self, p, rect, radius, fill=None):
        p.setPen(Qt.NoPen)
        for spread in range(10, 0, -2):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, 8))
            p.drawRoundedRect(rect.adjusted(-spread, -spread + 6, spread, spread + 6),
                              radius + spread, radius + spread)
        dark = QColor(T["bg"]).lightness() < 128
        body = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        top = QColor(T["card"]).lighter(128 if dark else 104)
        top.setAlphaF(.9)
        body.setColorAt(0, top)
        body.setColorAt(.55, faded("card", .86))
        body.setColorAt(1, faded("card", .92))
        p.setBrush(fill if fill is not None else body)
        p.drawRoundedRect(rect, radius, radius)
        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())  # блик по ободу
        for stop, alpha in ((0, .75), (.28, .12), (.7, .08), (1, .5)):
            rim.setColorAt(stop, faded("#FFFFFF", alpha if dark else min(alpha * 1.3, 1)))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(rim, 1.2))
        p.drawRoundedRect(rect.adjusted(.6, .6, -.6, -.6), radius - .6, radius - .6)

    def paint_info(self, p, card):
        island = QRectF(card.left(), card.top(), card.width(), 62)
        self.glass(p, island, 22)
        thumb = QRectF(island.left() + 12, island.top() + 12, 54, 38)
        shape = QPainterPath()
        shape.addRoundedRect(thumb, 10, 10)
        p.fillPath(shape, QColor(T["soft"]))
        if not self.cover.isNull():
            scale = max(thumb.width() / self.cover.width(), thumb.height() / self.cover.height())
            wide, high = thumb.width() / scale, thumb.height() / scale
            p.save()
            p.setClipPath(shape, Qt.IntersectClip)
            p.drawPixmap(thumb, self.cover, QRectF((self.cover.width() - wide) / 2,
                                                   (self.cover.height() - high) / 2, wide, high))
            p.restore()
        else:
            from .ui import drop_path
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawPath(drop_path(thumb.center().x(), thumb.center().y(), 14, 19, 1))
        title, meta = self.words()
        x = thumb.right() + 11
        room = island.right() - x - 50
        for text, size, bold, colour, y in ((title, 13, True, "fg", 27), (meta, 12, False, "mu", 45)):
            p.setPen(QColor(T[colour]))
            p.setFont(font(size, bold))
            p.drawText(QPointF(x, island.top() + y),
                       QFontMetricsF(p.font()).elidedText(text, Qt.ElideRight, room))
        self.hits["head"] = QRectF(thumb.left(), thumb.top(), x - thumb.left() + room, 38)
        self.paint_ring(p, QRectF(island.right() - 38, island.top() + 18, 26, 26))

    def paint_quality(self, p):
        track = self.track()
        self.glass(p, track, 26)
        if self.state == "fail" or not self.choices:
            note = (self.error if self.state == "fail" else
                    "Смотрю, что там…" if self.state == "look" else "Выбери файлы в программе")
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            p.drawText(track.adjusted(14, 4, -14, -4), Qt.AlignCenter | Qt.TextWordWrap, note)
            return
        p.save()
        if self.state != "ask":
            p.setOpacity(p.opacity() * .55)
        slot = self.slot()
        grown = 1.16 if self.held else 1.0
        wide = (max(slot, 40) + 2) * grown * (1 + self.stretch)
        high = 44 * grown * (1 - self.stretch * .35)
        centre = QPointF(track.left() + 4 + slot * (self.glide + .5), track.center().y())
        lens = QRectF(centre.x() - wide / 2, centre.y() - high / 2, wide, high)
        shape = QPainterPath()
        shape.addRoundedRect(lens, high / 2, high / 2)
        rest = QPainterPath()
        rest.addRect(QRectF(self.rect()))
        p.save()
        p.setClipPath(rest.subtracted(shape), Qt.IntersectClip)
        self.paint_labels(p, track, slot, "mu")
        p.restore()
        glow = QLinearGradient(lens.topLeft(), lens.bottomLeft())
        glow.setColorAt(0, faded("fg", .2))
        glow.setColorAt(.5, faded("fg", .07))
        glow.setColorAt(1, faded("fg", .16))
        p.setBrush(glow)
        p.setPen(QPen(faded("#FFFFFF", .8 if self.held else .45), 1.2))
        p.drawPath(shape)
        p.save()  # под линзой подписи крупнее, как под увеличительным стеклом
        p.setClipPath(shape, Qt.IntersectClip)
        p.translate(centre)
        zoom = 1.32 if self.held else 1.14
        p.scale(zoom, zoom)
        p.translate(-centre)
        self.paint_labels(p, track, slot, "fg")
        p.restore()
        p.restore()
        if self.state == "ask":
            for i in range(len(self.choices)):
                self.hits[f"chip{i}"] = QRectF(track.left() + 4 + slot * i, track.top(), slot, 52)

    def paint_labels(self, p, track, slot, colour):
        p.setPen(QColor(T[colour]))
        for i, (name, *_) in enumerate(self.choices):
            text = name[:-1] if name.endswith("p") and name[:-1].isdigit() else name
            p.setFont(font(11, colour == "fg"))
            rect = QRectF(track.left() + 4 + slot * i, track.top(), slot, track.height())
            p.drawText(rect, Qt.AlignCenter,
                       QFontMetricsF(p.font()).elidedText(text, Qt.ElideRight, slot))

    def paint_button(self, p, rect):
        c = rect.center()
        hover = self.over == "go" and self.state in ("ask", "done", "fail")
        if hover:
            rect = rect.adjusted(-1.5, -1.5, 1.5, 1.5)
        calm = self.state in ("ask", "fail")
        if calm:
            body = QLinearGradient(rect.topLeft(), rect.bottomRight())
            body.setColorAt(0, QColor(T["ac"]).lighter(118))
            body.setColorAt(1, QColor(T["ac"]))
            self.glass(p, rect, rect.width() / 2, body)
            p.setPen(QPen(QColor(T["on"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if self.state == "ask" and self.choices:
                p.drawLine(c + QPointF(0, -8), c + QPointF(0, 7))
                p.drawPolyline([c + QPointF(-6.5, .5), c + QPointF(0, 7), c + QPointF(6.5, .5)])
            else:  # открыть в программе
                p.drawLine(c + QPointF(-7, 0), c + QPointF(7, 0))
                p.drawPolyline([c + QPointF(1, -6), c + QPointF(7, 0), c + QPointF(1, 6)])
            self.hits["go"] = rect
            return
        self.glass(p, rect, rect.width() / 2)
        ring = rect.adjusted(3, 3, -3, -3)
        k = 0.0
        if self.state == "done":
            k = min((time.monotonic() - self.finished) / DONE_DRAW, 1.0)
            k = k * k * (3 - 2 * k)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(faded("fg", .13), 2.5))
        p.drawEllipse(ring)
        if self.state == "look":
            p.setPen(QPen(QColor(T["ac"]), 2.5, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, int(-time.monotonic() * 300 % 360) * 16, 90 * 16)
        elif self.state == "load":
            part = max(0.0, min(self.shown, 1.0))
            for width, alpha in ((6, .18), (2.5, 1.0)):  # свечение и само кольцо
                p.setPen(QPen(faded("ac", alpha), width, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(ring, 90 * 16, -int(360 * 16 * part))
            p.setPen(QColor(T["fg"]))
            p.setFont(font(12))
            p.drawText(rect, Qt.AlignCenter, f"{min(part * 100, 99):.0f}%")
        else:
            p.setPen(QPen(QColor(T["ok"]), 1.6))
            p.drawEllipse(ring)
            points = [c + QPointF(-7.5, .5), c + QPointF(-2.3, 5.7), c + QPointF(7.5, -4.7)]
            lengths = [math.hypot((b - a).x(), (b - a).y()) for a, b in zip(points, points[1:])]
            left = k * sum(lengths)
            tick = QPainterPath(points[0])
            for (a, b), length in zip(zip(points, points[1:]), lengths):
                if left <= 0:
                    break
                tick.lineTo(a + (b - a) * min(left / length, 1.0))
                left -= length
            p.setPen(QPen(QColor(T["fg"]), 1.75, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(tick)
            self.hits["go"] = rect

    def paint_note(self, p, card):
        if self.state == "done":
            text = "Готово · открыть"
        elif self.state == "load":
            text = "Качаю…"
        elif self.state == "ask" and self.choices:
            name, size = self.choices[self.pick][0], self.choices[self.pick][4]
            text = f"{name} · {size / 1048576:.0f} МБ" if size >= 1048576 else name
        elif self.state == "look":
            return
        else:
            text = "Открыть в LOVI"
        p.setFont(font(12))
        wide = QFontMetricsF(p.font()).horizontalAdvance(text) + 28
        pill = QRectF(card.right() - wide, card.top() + 130, wide, 28)
        self.glass(p, pill, 14)
        p.setPen(QColor(T["fg"]))
        p.drawText(pill, Qt.AlignCenter, text)
        if self.state in ("done", "fail"):
            self.hits["note"] = pill  # подпись нажимается так же, как кнопка

    def target(self, pos):
        name = super().target(pos)
        return "go" if name == "note" else name
