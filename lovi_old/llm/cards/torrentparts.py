"""Детали плашки торрента: клетки хода, график, строки файлов и загрузок, галочки."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QScrollArea, QVBoxLayout, QWidget

from ...voiceparts import cool
from ...widgets import T
from .. import lens

CELLS = 40


class Progress(QWidget):
    """Ход загрузки клетками; клетка на стыке мерцает, пока идёт приём."""

    def __init__(self):
        super().__init__()
        self.share, self.live, self.tick = 0.0, False, 0
        self.setFixedHeight(10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        step = self.width() / CELLS
        done = int(self.share * CELLS + 1e-6)
        for i in range(CELLS):
            colour = QColor(T["fg"]) if i < done else cool()
            if i == done and self.live:
                colour = QColor(T["ac"])
                colour.setAlphaF(1.0 if self.tick % 2 else .45)
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(i * step, 0, step - 2, 10), 2.5, 2.5)


class Graph(QWidget):
    def __init__(self):
        super().__init__()
        self.values = []
        self.setFixedHeight(34)

    def paintEvent(self, _):
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = max(max(self.values), 1)
        step = self.width() / (len(self.values) - 1)
        line = QPainterPath()
        for i, value in enumerate(self.values):
            point = QPointF(i * step, self.height() - 2 - value / top * (self.height() - 6))
            line.lineTo(point) if i else line.moveTo(point)
        under = QPainterPath(line)
        under.lineTo(self.width(), self.height())
        under.lineTo(0, self.height())
        tint = QColor(T["ac"])
        tint.setAlpha(30)
        p.fillPath(under, tint)
        p.setPen(QPen(QColor(T["ac"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)


def _ring(p, on):
    ring = QRectF(4, 5, 18, 18)
    if on:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(ring)
        lens.draw(p, "check", ring.center(), 12, T["bg"], 2.4)
    else:
        p.setPen(QPen(QColor(T["mu"]), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ring)


class Check(QAbstractButton):
    """Галочка-кружок с подписью."""

    def __init__(self, text, on, slot=None):
        super().__init__()
        self.setText(text)
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedHeight(28)
        self.setCursor(Qt.PointingHandCursor)
        if slot:
            self.toggled.connect(slot)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        _ring(p, self.isChecked())
        p.setFont(lens.font(12, False))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(30, 0, self.width() - 30, 28), Qt.AlignVCenter, self.text())


class FileRow(QAbstractButton):
    """Файл раздачи: галочка «качать», размер или проценты; готовый открывается значком справа."""

    def __init__(self, name, note, wanted, slot, open_slot=None):
        super().__init__()
        self.name, self.note, self.open_slot, self.can_open = name, note, open_slot, False
        self.setCheckable(True)
        self.setChecked(wanted)
        self.setFixedHeight(28)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.toggled.connect(slot)

    def put(self, note, can_open):
        self.note, self.can_open = note, can_open
        self.update()

    def mouseReleaseEvent(self, event):
        if self.can_open and self.open_slot and event.position().x() > self.width() - 30:
            self.setDown(False)
            return self.open_slot()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        _ring(p, self.isChecked())
        right = self.width() - (28 if self.can_open else 4)
        p.setFont(lens.font(12, False))
        p.setPen(QColor(T["fg" if self.isChecked() else "mu"]))
        p.drawText(QRectF(30, 0, right - 140, 28), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.name, Qt.ElideMiddle, int(right - 140)))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(right - 105, 0, 105, 28), Qt.AlignVCenter | Qt.AlignRight, self.note)
        if self.can_open:
            lens.draw(p, "play", QPointF(self.width() - 13, 14), 12, T["fg"], 2)


class DownloadRow(QAbstractButton):
    """Одна загрузка в списке; выбранная — тонкий акцентный контур без заливки."""

    def __init__(self, slot):
        super().__init__()
        self.name, self.note, self.share, self.key = "", "", 0.0, ""
        self.setCheckable(True)
        self.setFixedHeight(32)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: slot(self.key))

    def put(self, item, note, on):
        self.key, self.name, self.note, self.share = item.key, item.name, note, item.progress
        self.setChecked(on)
        self.setAccessibleName(item.name)
        self.setToolTip(item.name)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isChecked():
            edge = QColor(T["ac"])
            edge.setAlphaF(.55)
            p.setPen(QPen(edge, 1.2))
            p.drawRoundedRect(box, 11, 11)
        p.setFont(lens.font(12, False))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(10, 0, self.width() - 160, 30), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.name, Qt.ElideRight, self.width() - 160))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(self.width() - 145, 0, 135, 30), Qt.AlignVCenter | Qt.AlignRight, self.note)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(10, 27, self.width() - 20, 2), 1, 1)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(10, 27, (self.width() - 20) * self.share, 2), 1, 1)


class Scroll(QScrollArea):
    """Прокручиваемый столбик строк: растёт до `most` пикселей, дальше листается."""

    def __init__(self, most):
        super().__init__()
        self.most = most
        holder = QWidget()
        self.box = QVBoxLayout(holder)
        self.box.setContentsMargins(0, 0, 2, 0)
        self.box.setSpacing(0)
        self.box.setAlignment(Qt.AlignTop)
        self.setWidget(holder)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 7px; }"
            f"QScrollBar::handle:vertical {{ background: {cool().name()}; border-radius: 3px; "
            "min-height: 24px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }")
        self.rows = []

    def fill(self, rows):
        for row in self.rows:
            row.hide()
            row.deleteLater()
        self.rows = list(rows)
        for row in self.rows:
            self.box.addWidget(row)
        self.setFixedHeight(min(self.most, sum(r.height() for r in self.rows) + 2))
