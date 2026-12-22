"""Свой вопрос «Точно?» вместо системного окна: карточка поверх приглушённого окна."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T


class Ask(QWidget):
    """Показывается поверх окна `host`; Esc или клик мимо — отмена."""

    W, H = 400, 214

    def __init__(self, host, title, text, yes="Удалить", no="Оставить", on_yes=None, danger=True, high=214):
        super().__init__(host)
        self.H = high
        self.on_yes, self.danger = on_yes, danger
        self.title, self.text, self.labels = title, text, (no, yes)
        self.hover = -1
        self.t = 0.0
        self.setGeometry(host.rect())
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.step)
        host.installEventFilter(self)
        self.show()
        self.raise_()
        self.setFocus()
        self.anim.start()

    def step(self, value):
        self.t = value
        self.update()

    def eventFilter(self, obj, event):
        if event.type() == event.Type.Resize and obj is self.parent():
            self.setGeometry(obj.rect())
        return False

    def card(self):
        lift = (1 - self.t) * 14
        return QRectF((self.width() - self.W) / 2, (self.height() - self.H) / 2 + lift, self.W, self.H)

    def buttons(self):
        c = self.card()
        w = 150
        return [QRectF(c.right() - 24 - w * 2 - 10, c.bottom() - 24 - 44, w, 44),
                QRectF(c.right() - 24 - w, c.bottom() - 24 - 44, w, 44)]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.t)
        p.fillRect(self.rect(), QColor(20, 16, 12, 120))
        c = self.card()
        for i, grow in enumerate((26, 14, 6)):
            path = QPainterPath()
            path.addRoundedRect(c.adjusted(-grow / 4, 4 - grow / 4, grow / 4, grow / 4 + 6), 26, 26)
            p.fillPath(path, QColor(0, 0, 0, 14 + i * 4))
        path = QPainterPath()
        path.addRoundedRect(c, 24, 24)
        p.fillPath(path, QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawPath(path)
        tone = QColor(T["bad"] if self.danger else T["ac"])
        # значок-плитка
        tile = QRectF(c.left() + 24, c.top() + 24, 44, 44)
        soft = QColor(tone)
        soft.setAlpha(36)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawRoundedRect(tile, 14, 14)
        p.setPen(QPen(tone, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        m = tile.center()
        if not self.danger:      # не удаление: вместо корзины — «i»
            p.drawPoint(m + QPointF(0, -8))
            p.drawLine(m + QPointF(0, -2), m + QPointF(0, 9))
        else:
            self.bin(p, m)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(19))
        p.drawText(QRectF(tile.right() + 14, tile.top(), c.width() - 100, 44),
                   Qt.AlignVCenter | Qt.TextWordWrap, self.title)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(14, False))
        p.drawText(QRectF(c.left() + 24, c.top() + 80, c.width() - 48, self.H - 158),
                   Qt.AlignTop | Qt.TextWordWrap, self.text)
        for i, box in enumerate(self.buttons()):
            yes = i == 1
            on = self.hover == i
            if yes:
                fill = QColor(T["bad"] if self.danger else T["ac"])
                fill = fill.lighter(108) if on else fill
                ink = QColor("#FFFFFF")
            else:
                fill = QColor(T["line"] if on else T["soft"])
                ink = QColor(T["fg"])
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(box.adjusted(0, -1 if on else 0, 0, -1 if on else 0), 22, 22)
            p.setPen(ink)
            p.setFont(font(14))
            p.drawText(box, Qt.AlignCenter, self.labels[i])

    @staticmethod
    def bin(p, m):
        p.drawLine(m.x() - 8, m.y() - 6, m.x() + 8, m.y() - 6)
        p.drawLine(m.x() - 3, m.y() - 9, m.x() + 3, m.y() - 9)
        body = QPainterPath()
        body.moveTo(m.x() - 6, m.y() - 2)
        body.lineTo(m.x() - 5, m.y() + 9)
        body.lineTo(m.x() + 5, m.y() + 9)
        body.lineTo(m.x() + 6, m.y() - 2)
        p.drawPath(body)

    def mouseMoveEvent(self, event):
        pos = event.position()
        now = next((i for i, b in enumerate(self.buttons()) if b.contains(pos)), -1)
        if now != self.hover:
            self.hover = now
            self.setCursor(Qt.PointingHandCursor if now >= 0 else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        pos = event.position()
        for i, box in enumerate(self.buttons()):
            if box.contains(pos):
                return self.done(i == 1)
        if not self.card().contains(pos):
            self.done(False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.done(False)
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.done(True)

    def done(self, yes):
        self.parent().removeEventFilter(self)
        self.hide()
        self.deleteLater()
        if yes and self.on_yes:
            self.on_yes()
