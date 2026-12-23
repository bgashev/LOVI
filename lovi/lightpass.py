"""«Свет»: смена категории на витрине. Плитки стоят на месте и все равны: по ним одним движением
проходит мягкий свет, и за ним уже новые инструменты. Никто не прыгает и не перелетает."""
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QWidget

from .widgets import T

TIME = 480
EDGE, GLOW = 64, 120         # ширина мягкого края и половина светлой полосы


def shots(cards):
    """[(место, снимок)] плиток, как они выглядят сейчас."""
    return [(card.geometry(), shot(card)) for card in cards]


def shot(card):
    """Снимок на прозрачном: grab() подложил бы фон окна, и у плитки вылезли бы квадратные уголки."""
    ratio = card.devicePixelRatioF()
    out = QPixmap(card.size() * ratio)
    out.setDevicePixelRatio(ratio)
    out.fill(Qt.transparent)
    card.render(out, QPoint(), QRegion(), QWidget.DrawChildren)
    return out


class LightPass(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.old = self.new = None
        self.cards, self.way, self.share = [], 1, 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(TIME)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(self.finish)
        self.hide()

    def run(self, old, cards, way):
        """old — shots() прежних плиток, cards — новые, уже на местах. way: 1 — вправо, -1 — влево."""
        new = shots(cards)
        area = QRect()
        for box, _ in (*old, *new):
            area = area.united(box)
        if area.isEmpty():
            return
        self.setGeometry(area)
        self.old, self.new = self.layer(old, area), self.layer(new, area)
        self.cards, self.way, self.share = list(cards), way, 0.0
        for card in cards:                       # живые плитки ждут под светом, но уже нажимаются
            card.veiled = True
            card.update()
        self.show()
        self.raise_()
        self.anim.start()

    def layer(self, items, area):
        ratio = self.devicePixelRatioF()
        out = QPixmap(area.size() * ratio)
        out.setDevicePixelRatio(ratio)
        out.fill(Qt.transparent)
        p = QPainter(out)
        for box, picture in items:
            p.drawPixmap(box.topLeft() - area.topLeft(), picture)
        p.end()
        return out

    def step(self, value):
        self.share = value
        self.update()

    def finish(self):
        """Свет прошёл или его оборвали новым нажатием: показываем настоящие плитки."""
        self.anim.stop()
        self.hide()
        for card in self.cards:
            card.veiled = False
            card.update()
        self.cards, self.old, self.new = [], None, None

    def part(self, source, x, fresh):
        """Слой с мягким краем у x и светом вокруг него. fresh — та часть, где свет уже прошёл."""
        out = QPixmap(source)
        area = self.rect()
        p = QPainter(out)
        light = QLinearGradient(QPointF(x - GLOW, 0), QPointF(x + GLOW, 0))
        tone = QColor(T["ac"])
        for at, alpha in ((0, 0), (.5, 62), (1, 0)):
            tone.setAlpha(alpha)
            light.setColorAt(at, tone)
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        p.fillRect(area, light)
        mask = QLinearGradient(QPointF(x - EDGE / 2, 0), QPointF(x + EDGE / 2, 0))
        left = fresh == (self.way > 0)
        mask.setColorAt(0, QColor(0, 0, 0, 255 if left else 0))
        mask.setColorAt(1, QColor(0, 0, 0, 0 if left else 255))
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.fillRect(area, mask)
        p.end()
        return out

    def paintEvent(self, _):
        if self.old is None:
            return
        run = self.width() + 2 * GLOW
        x = -GLOW + self.share * run
        if self.way < 0:
            x = self.width() - x
        p = QPainter(self)
        p.drawPixmap(0, 0, self.part(self.old, x, False))
        p.drawPixmap(0, 0, self.part(self.new, x, True))
        p.end()
