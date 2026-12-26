"""Входы на площадки: капсула в шапке «Загрузчика» и панель, которая из неё выезжает."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QVBoxLayout, QWidget)

from .depth import IconButton, icon_path
from .parts import font
from .passes import About, LoginFoot, LoginHead, PassGrid
from .smart import halt
from .widgets import T, animate, window_shape

WIDTH = 760


class LoginPill(QAbstractButton):
    """Человечек и «3 из 8» рядом со значком «Моста»."""
    slim, natural = 30, 30

    def __init__(self, parent):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Входы на площадки")
        self.set_logged((), 8)

    def set_logged(self, names, total):
        self.setText(f"{len(names)} из {total}")
        self.setToolTip("Входы на площадки: " + (", ".join(names) if names else "пока нигде"))
        self.natural = QFontMetrics(font(12)).horizontalAdvance(self.text()) + 46
        head = getattr(self.window(), "head", None)
        if head is not None and self in head.slots:
            head.arrange()
        else:
            self.setFixedSize(self.natural, 30)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() or self.hasFocus()
        p.setPen(QPen(QColor(T["ac" if hot else "line"]), 1))
        p.setBrush(QColor(T["soft" if hot else "card"]))
        pill = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        shape = icon_path("user")
        box = shape.boundingRect()
        k = 14 / max(box.width(), box.height())
        p.save()
        told = max(0.0, min(1.0, (self.width() - self.slim) / max(1, self.natural - self.slim)))   # тесно: один человечек
        p.translate(15 + 3 * told, self.height() / 2)
        p.scale(k, k)
        p.translate(-box.center())
        pen = QPen(QColor(T["fg"]), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(shape)
        p.restore()
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12))
        p.setOpacity(max(0.0, told * 2 - 1))
        p.drawText(QRectF(pill.x() + 30, pill.y(), self.natural - 38, pill.height()), Qt.AlignCenter, self.text())


class _Card(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 26, 26)


class LoginSheet(QWidget):
    """Затемнение на всё окно и карточка с площадками под шапкой."""

    def __init__(self, parent, sites, open_site, logout):
        super().__init__(parent)
        self.shown, self.progress, self.anim = False, 0.0, None
        self.setFocusPolicy(Qt.StrongFocus)
        self.card = _Card(self)
        box = QVBoxLayout(self.card)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        self.head = LoginHead()
        self.passes = PassGrid(sites, open_site)
        self.foot = LoginFoot(logout)
        for item in (self.head, self.passes, self.foot):
            box.addWidget(item)
        self.close_btn = IconButton("close", "Закрыть входы", 36, True)
        self.close_btn.setParent(self.card)
        self.close_btn.clicked.connect(lambda _=False: self.dismiss())
        self.fade = QGraphicsOpacityEffect(self.card)
        self.fade.setEnabled(False)
        self.card.setGraphicsEffect(self.fade)
        self.about = About(self)
        self.head.why.connect(self.about.open)
        self.hide()

    def open(self):
        self.shown = True
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()
        self._run(1.0, 360)

    def dismiss(self):
        if not self.shown:
            return
        self.shown = False
        self.about.dismiss()
        self._run(0.0, 220)

    def _run(self, goal, ms):
        halt(self.anim)
        self.fade.setEnabled(True)

        def done():
            self.fade.setEnabled(False)
            if not self.shown:
                self.hide()

        self.anim = animate(self, float(self.progress), goal, ms, self._step,
                            QEasingCurve.OutCubic, done)

    def _step(self, value):
        self.progress = value
        self.fade.setOpacity(min(1.0, value))
        self.place()
        self.update()

    def place(self):
        width = min(WIDTH, self.width() - 40)
        height = self.card.layout().sizeHint().height()
        top = max(54, (self.height() - height) // 2)
        self.card.setGeometry((self.width() - width) // 2,
                              top - round(18 * (1 - self.progress)), width, height)
        self.close_btn.move(width - 54, 18)
        self.close_btn.raise_()

    def resizeEvent(self, _):
        self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(20, 16, 14, round(90 * self.progress)))

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.dismiss()

    def keyPressEvent(self, event):
        # клавиши не должны доходить до главного экрана (иначе Ctrl+V начнёт загрузку)
        if event.key() == Qt.Key_Escape:
            self.about.dismiss() if self.about.shown else self.dismiss()
