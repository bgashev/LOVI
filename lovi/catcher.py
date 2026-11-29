"""«Капля-приёмник»: вход в «Улов». Капсула под полем ссылки с живым кольцом загрузки;
по нажатию разрастается в панель (переливом занимается feed и spill)."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton

from .parts import font
from .smart import halt
from .widgets import T, animate

HIGH, LOW = 54, 148   # высота капсулы и отступ её верха от низа окна
NARROW, WIDE = 220, 360


def count_word(count):
    if count % 10 == 1 and count % 100 != 11:
        return "файл"
    return "файла" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "файлов"


class Catcher(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Улов")
        self.share, self.title, self.note = None, "", ""
        self.lift, self.anim = 0.0, None
        self.hide()

    def sync(self, tasks, fresh=False):
        """Что писать и сколько залить в кольце; fresh — только что докачали."""
        running = [t for t in tasks if t.status == "run"]
        total = f"Улов · {len(tasks)} {count_word(len(tasks))}"
        if running:
            share = sum(t.progress or 0.0 for t in running) / len(running)
            share = min(max(share, 0.0), 1.0)
            title = running[0].title
            note = (f"Качаю {len(running)} · " if len(running) > 1 else "Качаю · ") + total
        else:
            share = None
            title = ("Поймано!" if fresh else tasks[0].title) if tasks else "Улов пока пуст"
            note = total
        state = (None if share is None else int(share * 100), title, note)
        if state != (None if self.share is None else int(self.share * 100),
                     self.title, self.note):
            self.share, self.title, self.note = share, title, note
            self.setAccessibleName(f"Открыть улов. {title}. {note}")
            self.update()

    def place(self, width, height, shown):
        words = max(QFontMetricsF(font(13)).horizontalAdvance(self.title),
                    QFontMetricsF(font(11, False)).horizontalAdvance(self.note))
        wide = int(min(max(words + 100, NARROW), WIDE, width - 48))
        top = int(height - LOW + 40 * (1 - shown) - 3 * self.lift)
        self.setGeometry((width - wide) // 2, top, wide, HIGH)

    def rise(self, to):
        halt(self.anim)

        def step(v):
            self.lift = v
            if self.parentWidget():
                self.place(self.parentWidget().width(), self.parentWidget().height(), 1.0)
            self.update()

        self.anim = animate(self, self.lift, to, 260, step, QEasingCurve(QEasingCurve.OutBack))

    def enterEvent(self, event):
        self.rise(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.rise(0.0)
        super().leaveEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hot = self.underMouse() or self.hasFocus()
        p.setPen(QPen(QColor(T["ac" if hot else "line"]), 1.2))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(body, body.height() / 2, body.height() / 2)
        ring = QRectF(10, (self.height() - 36) / 2, 36, 36)
        p.setBrush(Qt.NoBrush)
        if self.share is None:  # всё на месте: стрелка в лоток
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(ring)
            c = ring.center() + QPointF(0, self.lift * 1.5)
            p.setPen(QPen(QColor(T["on"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(c + QPointF(0, -7), c + QPointF(0, 2))
            p.drawPolyline([c + QPointF(-4, -2), c + QPointF(0, 2), c + QPointF(4, -2)])
            p.drawPolyline([c + QPointF(-8, 3), c + QPointF(-8, 7), c + QPointF(8, 7),
                            c + QPointF(8, 3)])
        else:
            circle = ring.adjusted(2, 2, -2, -2)
            p.setPen(QPen(QColor(T["line"]), 4))
            p.drawEllipse(circle)
            p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(circle, 90 * 16, -int(360 * 16 * self.share))
            p.setFont(font(10))
            p.setPen(QColor(T["fg"]))
            p.drawText(ring, Qt.AlignCenter, str(int(self.share * 100)))
        room = self.width() - 56 - 36
        for y, face, color, text in ((8, font(13), "fg", self.title),
                                     (27, font(11, False), "mu", self.note)):
            p.setFont(face)
            p.setPen(QColor(T[color]))
            p.drawText(QRectF(56, y, room, 19), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetricsF(face).elidedText(text, Qt.ElideRight, room))
        c = QPointF(self.width() - 22, self.height() / 2 + self.lift)
        p.setPen(QPen(QColor(T["mu"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([c + QPointF(-5, -2), c + QPointF(0, 3), c + QPointF(5, -2)])
