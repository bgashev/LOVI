"""Общие части рисованных панелей: капсулы-дорожки, степперы, ползунок, карточка.
Ими пользуются метроном и тюнер, чтобы выглядеть одинаково."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen

from ..parts import font
from ..widgets import T


def tint(name, alpha):
    colour = QColor(T[name])
    colour.setAlpha(alpha)
    return colour


def put(p, box, value, size, colour=None, weight=600, align=Qt.AlignCenter):
    face = font(size)
    face.setWeight(face.Weight(weight))
    p.setFont(face)
    p.setPen(QColor(colour or T["fg"]))
    p.drawText(QRectF(box), align, value)


class Kit:
    """Примесь для QWidget: ждёт self.hits (список) и self.over (индекс под мышью)."""

    offset = 0
    drag = drag_xy = None

    def hit(self, rect, action, kind="click"):
        self.hits.append((QRectF(rect), action, kind))

    def pill(self, p, rect, label, action, on=False, size=12, kind="click"):
        over = self.over is not None and self.over == len(self.hits)
        self.hit(rect, action, kind)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if on else tint("fg", 26 if over else 14))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        put(p, rect, label, size, T["on"] if on else T["fg"], 800 if on else 600)

    def round_button(self, p, rect, label, action, size=16):
        self.pill(p, rect, label, action, size=size)

    def slider(self, p, rect, value, low, high, setter):
        self.hit(rect.adjusted(-8, -10, 8, 10), lambda x: setter(low + (high - low) * max(
            0.0, min(1.0, (x - rect.left()) / rect.width()))), "drag")
        share = (value - low) / (high - low)
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 22))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(rect.left(), rect.top(), max(rect.height(), rect.width() * share),
                                 rect.height()), rect.height() / 2, rect.height() / 2)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(rect.left() + rect.width() * share, rect.center().y()),
                      rect.height() * 1.2, rect.height() * 1.2)

    def over_now(self):
        return self.over is not None and self.over == len(self.hits)

    def sign(self, p, rect, kind, colour, width=2.0):
        """Плюс, минус и стрелка вниз рисуются линиями, а не символами."""
        c, r = rect.center(), min(rect.width(), rect.height()) * .22
        p.save()
        p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if kind in ("minus", "plus"):
            p.drawLine(QPointF(c.x() - r, c.y()), QPointF(c.x() + r, c.y()))
        if kind == "plus":
            p.drawLine(QPointF(c.x(), c.y() - r), QPointF(c.x(), c.y() + r))
        if kind == "down":
            p.drawPolyline([QPointF(c.x() - r, c.y() - r * .5), QPointF(c.x(), c.y() + r * .5),
                            QPointF(c.x() + r, c.y() - r * .5)])
        p.restore()

    def round_sign(self, p, rect, kind, action):
        over = self.over_now()
        self.hit(rect, action)
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 26 if over else 14))
        p.drawEllipse(rect)
        self.sign(p, rect, kind, T["fg"], 2.2)

    def segment(self, p, rect, items, current, setter, size=12):
        """Одна капсула-дорожка: выбранное — яркая таблетка внутри, остальное — просто подписи."""
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 12))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        wide = rect.width() / len(items)
        for i, (label, value) in enumerate(items):
            cell = QRectF(rect.left() + i * wide, rect.top(), wide, rect.height())
            over = self.over_now()
            self.hit(cell, lambda v=value: setter(v))
            on = current is not None and value == current
            inner = cell.adjusted(3, 3, -3, -3)
            if on or over:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on else tint("fg", 14))
                p.drawRoundedRect(inner, inner.height() / 2, inner.height() / 2)
            put(p, cell, label, size, T["on"] if on else T["fg"], 800 if on else 600)

    def stepper(self, p, rect, text, dec, inc, size=12):
        """[ − значение + ] в одной капсуле."""
        p.setPen(Qt.NoPen)
        p.setBrush(tint("fg", 12))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        side = rect.height()
        for box, kind, action in ((QRectF(rect.left(), rect.top(), side, side), "minus", dec),
                                  (QRectF(rect.right() - side, rect.top(), side, side), "plus", inc)):
            over = self.over_now()
            self.hit(box, action)
            if over:
                p.setPen(Qt.NoPen)
                p.setBrush(tint("fg", 14))
                p.drawEllipse(box.adjusted(3, 3, -3, -3))
            self.sign(p, box, kind, T["fg"], 2.0)
        put(p, QRectF(rect.left() + side, rect.top(), rect.width() - 2 * side, side), text, size, T["fg"], 800)

    def card(self, p, rect, radius=24):
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)

    def rule(self, p, x, y, wide):
        p.setPen(QPen(tint("fg", 14), 1))
        p.drawLine(QPointF(x, y), QPointF(x + wide, y))

    def caption(self, p, x, y, text, high=32):
        put(p, QRectF(x, y, 96, high), text, 10, T["mu"], 800, Qt.AlignLeft | Qt.AlignVCenter)

    def at(self, pos):
        for i in range(len(self.hits) - 1, -1, -1):
            if self.hits[i][0].contains(pos):
                return i
        return None

    def where(self, event):
        return event.position() + QPointF(0, self.offset)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        i = self.at(self.where(event))
        if i is None:
            return
        rect, action, kind = self.hits[i]
        if kind == "drag":
            self.drag = action
            action(event.position().x())
        elif kind == "dragxy":
            self.drag = None
            self.drag_xy = action
            action(self.where(event))
        else:
            action()
        self.update()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.drag(event.position().x())
            return
        if getattr(self, "drag_xy", None):
            self.drag_xy(self.where(event))
            return
        i = self.at(self.where(event))
        if i != self.over:
            self.over = i
            self.setCursor(Qt.PointingHandCursor if i is not None else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        self.drag = self.drag_xy = None

    def leaveEvent(self, _):
        self.over = None
