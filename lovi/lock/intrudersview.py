"""Окно «Кто пытался войти» поверх настроек: плитки со снимком, временем и причиной."""
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath
from PySide6.QtWidgets import QWidget

from ..account.parts import Soft
from ..studio import text
from ..toolparts import painter
from ..widgets import T, animate
from . import intruders

WHY = {"stranger": "Чужое лицо", "screen": "Экран или фото", "flat": "Фото", "jump": "Подмена картинки",
       "wrong": "Не то движение", "pin": "Подбирали PIN"}


class Log(QWidget):
    def __init__(self, parent, closed):
        super().__init__(parent)
        self.closed, self.alpha, self.top = closed, 0.0, 0
        self.found = intruders.entries()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Кто пытался войти")
        self.wipe = Soft("trash", "Стереть всё", self.clear)
        self.done = Soft("x", "Закрыть", self.quit)
        for button in (self.wipe, self.done):
            button.setParent(self)
            button.adjustSize()
        self.fade = animate(self, 0.0, 1.0, 200, self._alpha)

    def _alpha(self, value):
        self.alpha = value
        self.update()

    def clear(self):
        intruders.clear()
        self.found, self.top = [], 0
        self.arrange()
        self.update()

    def quit(self):
        if self.closed:
            closed, self.closed = self.closed, None
            closed()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.quit()

    def columns(self):
        return max(1, (self.width() - 24) // 172)

    def arrange(self):
        self.wipe.setVisible(bool(self.found))
        pair = [b for b in (self.wipe, self.done) if b is self.done or self.found]
        x = (self.width() - sum(b.width() for b in pair) - 8 * (len(pair) - 1)) // 2
        for button in pair:
            button.move(x, self.height() - button.height() - 14)
            x += button.width() + 8

    def resizeEvent(self, _):
        self.arrange()

    def wheelEvent(self, event):
        rows = (len(self.found) + self.columns() - 1) // self.columns()
        deepest = max(0, rows * 164 - (self.height() - 130))
        self.top = min(max(self.top - event.angleDelta().y() // 2, 0), deepest)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.alpha)
        p.fillRect(self.rect(), QColor(T["bg"]))
        text(p, QRectF(0, 18, self.width(), 24), "Кто пытался войти", 16, T["fg"], 800)
        if not self.found:
            text(p, QRectF(12, self.height() / 2 - 20, self.width() - 24, 20), "Пока никто", 13, T["mu"], 600)
            return
        columns = self.columns()
        left = (self.width() - columns * 172 + 12) / 2
        p.setClipRect(QRectF(0, 54, self.width(), self.height() - 118))
        for i, (at, reason, image) in enumerate(self.found):
            box = QRectF(left + i % columns * 172, 58 + i // columns * 164 - self.top, 160, 152)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 16, 16)
            shot = QRectF(box.x() + 8, box.y() + 8, 144, 96)
            clip = QPainterPath()
            clip.addRoundedRect(shot, 11, 11)
            p.fillPath(clip, QColor(T["soft"]))
            if image is not None:
                p.save()
                p.setClipPath(clip, Qt.IntersectClip)
                high = shot.width() * image.height() / image.width()
                p.drawImage(QRectF(shot.x(), shot.center().y() - high / 2, shot.width(), high), image)
                p.restore()
            else:
                text(p, shot, "без снимка", 11, T["mu"], 600)
            text(p, QRectF(box.x() + 8, box.y() + 110, 144, 18), WHY.get(reason, "Не пустило"), 12, T["fg"], 700, elide=True)
            text(p, QRectF(box.x() + 8, box.y() + 128, 144, 16), time.strftime("%d.%m в %H:%M", time.localtime(at)), 11, T["mu"], 500)
