"""Карточка «Масштаб»: ряд размеров, живой пример и кнопка перезапуска, когда размер новый."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication
from PySide6.QtWidgets import QWidget

from .. import scale, voiceparts
from ..hotkey.panel import Flat
from ..smart import halt
from ..studio import face, text
from ..toolparts import blend, painter
from ..widgets import T, animate, reduced_motion

LEFT = Qt.AlignLeft | Qt.AlignVCenter


class ScalePick(QWidget):
    changed = Signal(int)
    again = Signal()

    def __init__(self, now):
        """now — в каком размере программа запущена сейчас."""
        super().__init__()
        self.now, self.value, self.live, self.anim = now, now, float(now), None
        self.pick = voiceparts.Wide([(str(v), f"{v}%") for v in scale.CHOICES], str(now), 34, 56)
        self.pick.setParent(self)
        self.pick.changed.connect(lambda key: self.choose(int(key)))
        self.go = Flat("Перезапустить", "again", True, self.again.emit, 38)
        self.go.setParent(self)
        self.go.hide()
        self.setFixedHeight(112)
        self.setMinimumWidth(self.pick.minimumWidth())

    def room(self):
        area = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        return area.width(), area.height()

    def choose(self, value):
        self.value = value
        halt(self.anim)
        if reduced_motion() or not self.isVisible():
            self.grow(float(value))
        else:
            self.anim = animate(self, self.live, float(value), 240, self.grow, QEasingCurve.OutCubic)
        good = scale.fits(value, self.now, *self.room())
        self.go.setVisible(value != self.now and good)
        self.update()
        if good:
            self.changed.emit(value)

    def grow(self, value):
        self.live = value
        self.update()

    def resizeEvent(self, _):
        self.pick.setGeometry(0, 0, self.width(), 34)
        self.go.move(self.width() - self.go.width() - 14, 44 + (68 - self.go.height()) // 2)

    def words(self):
        if self.value == self.now:
            return "Сейчас такой размер"
        if not scale.fits(self.value, self.now, *self.room()):
            return "На этом экране окно не поместится"
        return "Нужен перезапуск, это пара секунд"

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(0, 44, self.width(), 68)
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(box, 18, 18)
        k = self.live / self.now
        p.save()
        p.setClipRect(box)
        side = 34 * k
        disc = QRectF(box.left() + 16, box.center().y() - side / 2, side, side)
        p.setBrush(blend(T["ac"], T["bg"], 0))
        p.drawEllipse(disc)
        text(p, disc, "Аа", 14 * k, T["on"], 700)
        x, room = disc.right() + 13 * k, self.width() - disc.right() - 13 * k - (self.go.width() + 28 if self.go.isVisibleTo(self) else 18)
        name = "Так будет выглядеть программа"
        if QFontMetricsF(face(15 * k, 700)).horizontalAdvance(name) > room:
            name = "Так будет выглядеть"
        text(p, QRectF(x, box.center().y() - 21 * k, room, 21 * k), name, 15 * k, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(x, box.center().y() + 1 * k, room, 19 * k), self.words(), 12.5 * k, T["mu"], 500, align=LEFT, elide=True)
        p.restore()
