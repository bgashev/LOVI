"""Штора от чужих глаз: все мониторы мягко размываются, пока за плечом кто-то стоит.
Это застывший размытый снимок экрана. Щелчок или кивок открывает, ничего не закрывается и не теряется."""
from PySide6.QtCore import QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T, reduced_motion

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint
SOFT = 26           # во сколько раз уменьшить снимок: чем больше, тем меньше можно прочитать


def blurred(picture):
    """Снимок так, что буквы не прочитать, а пятна окон угадываются."""
    if picture.isNull():
        return picture
    wide, high = picture.width(), picture.height()
    small = picture.scaled(max(wide // SOFT, 1), max(high // SOFT, 1), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    middle = small.scaled(max(wide // 6, 1), max(high // 6, 1), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    middle = middle.scaled(max(wide // 12, 1), max(high // 12, 1), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return middle.scaled(wide, high, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


class Veil(QWidget):
    """Штора на один монитор."""

    def __init__(self, screen, dismiss):
        super().__init__(None, FLAGS)
        self.dismiss = dismiss
        self.picture = blurred(screen.grabWindow(0))        # снимаем до того, как сами появились
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Экран размыт от чужих глаз")
        self.setGeometry(screen.geometry())

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#141210"))
        if not self.picture.isNull():
            p.drawPixmap(self.rect(), self.picture)
        p.fillRect(self.rect(), QColor(14, 12, 10, 110))
        centre = QPointF(self.width() / 2, self.height() / 2)
        card = QRectF(centre.x() - 190, centre.y() - 52, 380, 104)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#000000"))
        p.drawRoundedRect(card, 28, 28)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(centre.x(), card.top() + 22), 4, 4)
        text(p, QRectF(card.left(), card.top() + 36, card.width(), 26), "За плечом кто-то есть", 18, "#F6F4F1", 800, True)
        text(p, QRectF(card.left(), card.top() + 66, card.width(), 18), "Кивни или щёлкни, чтобы открыть", 12,
             "#9A938A", 600)

    def mousePressEvent(self, _):
        self.dismiss()


class Curtain:
    def __init__(self, dismiss):
        self.dismiss = dismiss
        self.veils = []
        self.fade = QVariantAnimation()
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setDuration(260)
        self.fade.valueChanged.connect(lambda v: [veil.setWindowOpacity(float(v)) for veil in self.veils])

    def shown(self):
        return bool(self.veils)

    def show(self):
        if self.veils:
            return
        self.veils = [Veil(screen, self.clicked) for screen in QGuiApplication.screens()]
        for veil in self.veils:
            veil.setWindowOpacity(1.0 if reduced_motion() else 0.0)
            veil.showFullScreen()
        if not reduced_motion():
            self.fade.stop()
            self.fade.start()

    def clicked(self):
        self.hide()
        self.dismiss()

    def hide(self):
        self.fade.stop()
        veils, self.veils = self.veils, []
        for veil in veils:
            veil.hide()
            veil.deleteLater()
