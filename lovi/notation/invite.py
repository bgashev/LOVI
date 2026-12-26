"""Кнопка на пустом стане: «Сочинить», а сразу после — «Другой вариант»."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from ..smart import halt
from ..studio import face
from ..toolparts import painter
from ..widgets import T, animate, reduced_motion

HIGH = 34


def spark(p, x, y, size, color):
    """Искра в четыре луча."""
    path = QPainterPath(QPointF(x, y - size))
    for a, b in (((1, 0)), ((0, 1)), ((-1, 0)), ((0, -1))):
        path.quadTo(QPointF(x, y), QPointF(x + a * size, y + b * size))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path)


class Invite(QAbstractButton):
    def __init__(self, sheet, action):
        super().__init__(sheet)
        self.fresh, self.t, self.over, self.turn = False, 0.0, 0.0, 0.0
        self.motion = self.hover = self.spin = None
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(self.go)
        self.action = action

    def go(self):
        halt(self.spin)
        if not reduced_motion():
            self.spin = animate(self, 0.0, 1.0, 520, lambda v: self.set("turn", v), QEasingCurve.OutBack)
        self.action()

    def set(self, name, value):
        setattr(self, name, value)
        self.update()

    def put(self, box, fresh, who):
        """box — стан на экране: кнопка у правого края, по середине стана."""
        self.fresh = fresh
        words = "Другой вариант" if fresh else "Сочинить"
        self.setText(words)
        self.setAccessibleName(f"{words}: {who}")
        self.setToolTip(f"{who}: сыграть это иначе" if fresh else f"{who}: партия под то, что уже есть в нотах")
        wide = int(QFontMetricsF(face(13, 700)).horizontalAdvance(words)) + 50
        # свежую партию кнопка не закрывает: встаёт над станом
        y = box.top() - HIGH - 6 if fresh else box.center().y() - HIGH / 2
        self.setGeometry(int(box.right() - wide - 10), int(max(0, y)), wide, HIGH)
        if self.isHidden():
            self.show()
            self.raise_()
            if reduced_motion():
                return self.set("t", 1.0)
            halt(self.motion)
            self.motion = animate(self, 0.0, 1.0, 240, lambda v: self.set("t", v))
        self.update()

    def leave(self):
        self.setEnabled(False)
        halt(self.motion)
        if reduced_motion() or not self.isVisible():
            self.hide()
            return self.deleteLater()
        self.motion = animate(self, self.t, 0.0, 160, lambda v: self.set("t", v), QEasingCurve.OutQuad, self.deleteLater)

    def enterEvent(self, _):
        self.glow(1.0)

    def leaveEvent(self, _):
        self.glow(0.0)

    def glow(self, to):
        halt(self.hover)
        self.hover = animate(self, self.over, to, 140, lambda v: self.set("over", v))

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.t)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        tone = QColor(T["ac"])
        p.setPen(QPen(tone, 1.4) if self.fresh else Qt.NoPen)
        fill = QColor(T["card"]) if self.fresh else tone
        if self.over:
            fill = fill.lighter(100 + int(8 * self.over)) if fill.lightness() < 235 else fill.darker(100 + int(4 * self.over))
        p.setBrush(fill)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink = QColor(T["ac"]) if self.fresh else QColor(T.get("on", "#FFFFFF"))
        p.save()
        p.translate(20, self.height() / 2)
        p.rotate(90 * self.turn)
        spark(p, 0, 0, 7, ink)
        spark(p, 6, -6, 2.8, ink)
        p.restore()
        p.setPen(ink if not self.fresh else QColor(T["fg"]))
        p.setFont(face(13, 700))
        p.drawText(QRectF(34, 0, self.width() - 44, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()
