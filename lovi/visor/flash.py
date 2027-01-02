"""Окно замера: на весь экран моргает чёрным и белым, потом показывает, где теряется время."""
import time

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ..prefs import kit
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import latency

CARD_W, ROW = 500, 44
ADVICE = 58                     # высота плашки с советом
ICONS = {"Камера и экран": "cam", "Ожидание кадра": "clock", "Распознавание": "brain", "Плавность курсора": "mouse",
         "Всего": "spark", "Камера даёт": "stats", "Считает": "chip"}


class Flash(QWidget):
    def __init__(self, engine, owner, done):
        super().__init__(owner, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.engine, self.done_ = engine, done
        self.white, self.rows, self.advice, self.shown = False, None, "", 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(8)
        self.clock.timeout.connect(self.tick)
        from ..widgets import button
        self.ok = button("✓  Понятно", "acc", self.close)
        self.ok.setParent(self)
        self.ok.hide()
        self.grow = QVariantAnimation(self)
        self.grow.setDuration(0 if reduced_motion() else 260)
        self.grow.setEasingCurve(QEasingCurve.OutCubic)
        self.grow.setStartValue(0.0)
        self.grow.setEndValue(1.0)
        self.grow.valueChanged.connect(self._grew)

    def start(self):
        self.engine.probe = latency.Probe(time.monotonic() + .4)
        if self.engine.brain is not None:
            self.engine.brain.hush = True                # пока меряем, рука мышь не трогает
        self.showFullScreen()
        self.setCursor(Qt.BlankCursor)
        self.clock.start()

    def tick(self):
        probe = self.engine.probe
        if probe is None or not self.engine.on:          # Visor выключили посреди замера
            return self.close()
        white = probe.tick(time.monotonic())
        if white != self.white:
            self.white = white
            self.repaint()                               # сразу, а не «когда-нибудь»: это часть замера
        if probe.done:
            self.clock.stop()
            self.engine.probe = None
            self.finish(probe.result())

    def finish(self, flash):
        self.rows, self.advice = self.engine.latency_report(flash)
        self.white = False
        self.unsetCursor()
        self.grow.start()

    def _grew(self, value):
        self.shown = value
        card = self.card()
        self.ok.adjustSize()
        self.ok.move(int(card.center().x() - self.ok.width() / 2), int(card.bottom() - self.ok.height() - 18))
        self.ok.setVisible(value > .9)
        self.update()

    def card(self):
        high = 68 + ROW * len(self.rows or ()) + 12 + ADVICE + 70
        return QRectF((self.width() - CARD_W) / 2, (self.height() - high) / 2 + 18 * (1 - self.shown), CARD_W, high)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.close()

    def closeEvent(self, event):
        self.clock.stop()
        self.engine.probe = None
        if self.engine.brain is not None:
            self.engine.brain.hush = self.engine.borrowed
        self.done_()
        super().closeEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.rows is None:
            p.fillRect(self.rect(), QColor("#FFFFFF" if self.white else "#000000"))
            if not self.white:
                text(p, QRectF(0, self.height() - 90, self.width(), 24), "Сиди лицом к экрану. Esc — отменить", 13, "#5A5A5A", 600)
            return
        p.fillRect(self.rect(), QColor("#101010"))
        p.setOpacity(self.shown)
        card = self.card()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 22, 22)
        kit.draw_icon(p, "clock", card.left() + 24, card.top() + 22, 24, "ac")
        text(p, QRectF(card.left() + 58, card.top() + 18, card.width() - 78, 32), "Задержка Visor", 19, T["fg"], 800, align=Qt.AlignLeft | Qt.AlignVCenter)
        y = card.top() + 68
        left = Qt.AlignLeft | Qt.AlignVCenter
        for name, value in self.rows:
            strong = name == "Всего"
            if strong:                                  # итог — своей полосой
                band = QColor(T["ac"])
                band.setAlphaF(.16)
                p.setPen(Qt.NoPen)
                p.setBrush(band)
                p.drawRoundedRect(QRectF(card.left() + 14, y + 2, card.width() - 28, ROW - 4), 14, 14)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(card.left() + 24, y + 7, 30, 30), 10, 10)
            kit.draw_icon(p, ICONS.get(name, "dot"), card.left() + 30, y + 13, 18, "ac" if strong else "fg")
            text(p, QRectF(card.left() + 66, y, 190, ROW), name, 14, T["fg"], 800 if strong else 600, align=left)
            text(p, QRectF(card.left() + 200, y, card.width() - 226, ROW), value, 15 if strong else 14, T["ac"] if strong else T["fg"], 800, align=Qt.AlignRight | Qt.AlignVCenter)
            y += ROW
        note = QRectF(card.left() + 18, y + 12, card.width() - 36, ADVICE)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(note, 16, 16)
        kit.draw_icon(p, "alert", note.left() + 14, note.center().y() - 10, 20, "ac")
        p.setPen(QColor(T["fg"]))
        p.setFont(face(13, 600))
        p.drawText(note.adjusted(46, 4, -12, -4), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, self.advice)
