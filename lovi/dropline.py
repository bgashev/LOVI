"""«Капля» под выбранным разделом: вытягивается в дорожку, перетекает и собирается под новым словом."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from .widgets import T, animate, reduced_motion

HIGH, LINE, DOT = 13, 5, 6     # поле под свечение, толщина дорожки, длина собранной капли
TIME = 480


class DropLine(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.left = self.right = self.goal = 0.0
        self.anim = None
        self.hide()

    def go(self, centre, top):
        """Встать под словом с серединой centre; top — где проходит дорожка."""
        fresh, moved = self.isHidden(), centre != self.goal
        fresh = fresh or self.width() != self.parentWidget().width()    # поменялось окно, а не раздел
        self.goal = float(centre)
        self.setGeometry(0, int(top - HIGH / 2), self.parentWidget().width(), HIGH)
        self.show()
        self.raise_()
        if not moved and not fresh:
            return
        self.stop()
        a, b = centre - DOT / 2, centre + DOT / 2
        if fresh or reduced_motion():
            self.left, self.right = a, b
            return self.update()
        start, end = self.left, self.right
        ahead = a > start

        def step(k):
            lead = 1 - (1 - k) ** 3               # передний край убегает
            tail = k * k * (3 - 2 * k)            # хвост догоняет
            self.left = start + (a - start) * (tail if ahead else lead)
            self.right = end + (b - end) * (lead if ahead else tail)
            self.update()

        self.anim = animate(self, 0.0, 1.0, TIME, step, curve=QEasingCurve.Linear)

    def settle(self):
        self.stop()
        self.left, self.right = self.goal - DOT / 2, self.goal + DOT / 2
        self.update()

    def stop(self):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
            self.anim = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        body = QRectF(self.left, (HIGH - LINE) / 2, self.right - self.left, LINE)
        tone = QColor(T["ac"])
        for grow, alpha in ((4, 28), (2, 55), (0, 255)):
            tone.setAlpha(alpha)
            p.setBrush(tone)
            p.drawRoundedRect(body.adjusted(-grow, -grow, grow, grow), LINE / 2 + grow, LINE / 2 + grow)
