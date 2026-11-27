"""Настройки «Рельса»: разделы слева, один раздел крупно справа."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QVBoxLayout, QWidget)

from .depth import IconButton, icon_path
from .widgets import T, animate, label, window_shape

STEP, SIZE = 72, 58


class RailButton(QAbstractButton):
    def __init__(self, icon, title, parent):
        super().__init__(parent)
        self.icon_name = icon
        self.setFixedSize(SIZE, SIZE)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(title)
        self.setAccessibleName(title)
        self.setAttribute(Qt.WA_Hover)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Up, Qt.Key_Down):
            event.ignore()  # стрелки листают разделы
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.underMouse() and not self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawEllipse(rect)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["fg"]), 2))
            p.drawEllipse(rect)
        p.translate((SIZE - 25) / 2, (SIZE - 25) / 2)
        p.scale(25 / 24, 25 / 24)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on" if self.isChecked() else "fg"]), 2, Qt.SolidLine,
                      Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(icon_path(self.icon_name))


class Rail(QWidget):
    """Колонка кнопок с кружком, который скользит к выбранной."""

    def __init__(self, parent):
        super().__init__(parent)
        self.buttons = []
        self.pos_ = 0.0
        self.anim = None

    def add(self, icon, title, callback):
        item = RailButton(icon, title, self)
        item.clicked.connect(lambda _=False, i=len(self.buttons): callback(i))
        self.buttons.append(item)

    def top(self):
        return (self.height() - (STEP * (len(self.buttons) - 1) + SIZE)) / 2

    def resizeEvent(self, _):
        for i, item in enumerate(self.buttons):
            item.move((self.width() - SIZE) // 2, int(self.top() + i * STEP))

    def select(self, index):
        for i, item in enumerate(self.buttons):
            item.setChecked(i == index)
            item.update()
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.pos_))
        self.anim.setEndValue(float(index))
        self.anim.setDuration(500)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self._move)
        self.anim.start()

    def _move(self, value):
        self.pos_ = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), self.width() / 2, self.width() / 2)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QRectF((self.width() - SIZE) / 2, self.top() + self.pos_ * STEP, SIZE, SIZE))


class Sun(QWidget):
    """Солнце, которое в тёмной теме превращается в луну."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(150, 150)
        self.night = 0.0
        self.anim = None

    def set_night(self, night):
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.night))
        self.anim.setEndValue(1.0 if night else 0.0)
        self.anim.setDuration(700)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.start()

    def _step(self, value):
        self.night = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        disc = QPainterPath()
        disc.addEllipse(QRectF(0, 0, 150, 150))
        if self.night > .001:
            bite = QPainterPath()
            away = 1 - self.night
            bite.addEllipse(QPointF(113 + 130 * away, 43 - 130 * away), 65, 65)
            disc = disc.subtracted(bite)
        p.fillPath(disc, QColor(T["ac"]))


class RailSettings(QWidget):
    """Окно настроек на всё окно программы, раскрывается кругом из угла."""

    def __init__(self, parent, on_close=None):
        super().__init__(parent)
        self.opened, self.progress, self.index = False, 0.0, 0
        self.anim = self.page_anim = None
        self.on_close = on_close
        self.pages = []
        self.rail = Rail(self)
        self.close_btn = IconButton("close", "Закрыть настройки", 40, True)
        self.close_btn.setParent(self)
        self.close_btn.clicked.connect(lambda: self.set_open(False))
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    def add_page(self, icon, title):
        page = QWidget(self)
        box = QVBoxLayout(page)
        box.setContentsMargins(20, 0, 0, 0)
        box.setSpacing(0)
        box.addStretch()
        content = QVBoxLayout()
        content.setSpacing(16)
        box.addLayout(content)
        box.addStretch()
        self.pages.append(page)
        self.rail.add(icon, title, self.show_page)
        page.hide()
        content.addWidget(label(title, "huge"))
        content.addSpacing(8)
        self.close_btn.raise_()
        return content

    def stage(self):
        return self.rect().adjusted(128, 24, -24, -24)

    def show_page(self, index):
        self.index = index
        self.rail.select(index)
        if self.page_anim:
            try:
                self.page_anim.stop()
            except RuntimeError:  # уже отыграла и удалена
                pass
        for i, page in enumerate(self.pages):
            page.setVisible(i == index)
            page.setGraphicsEffect(None)
        page = self.pages[index]
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0)
        page.setGraphicsEffect(effect)

        def step(v):
            effect.setOpacity(min(1.0, v))
            page.setGeometry(self.stage().translated(0, int(26 * (1 - v))))

        def done():
            page.setGraphicsEffect(None)
            page.setGeometry(self.stage())

        step(0.0)
        self.page_anim = animate(self, 0.0, 1.0, 480, step, QEasingCurve.OutCubic, done)
        self.close_btn.raise_()

    def set_open(self, opened):
        if opened == self.opened:
            return
        self.opened = opened
        if opened:
            self.setGeometry(self.parentWidget().rect())
            self.show_page(0)
            self.show()
            self.raise_()
            self.setFocus()
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.progress))
        self.anim.setEndValue(1.0 if opened else 0.0)
        self.anim.setDuration(520)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._reveal)
        self.anim.finished.connect(self._finished)
        self._reveal(self.progress)
        self.anim.start()
        if not opened and self.on_close:
            self.on_close()

    def _reveal(self, value):
        self.progress = value
        if value >= .999:
            self.clearMask()
            return
        radius = max(1, int(value * (self.width() ** 2 + self.height() ** 2) ** .5))
        x, y = 105, 27  # шестерёнка
        self.setMask(QRegion(x - radius, y - radius, radius * 2, radius * 2, QRegion.Ellipse))

    def _finished(self):
        if self.opened:
            self.clearMask()
        else:
            self.hide()

    def resizeEvent(self, _):
        self.rail.setGeometry(16, 64, 84, self.height() - 80)
        self.close_btn.move(self.width() - 64, 60)
        for page in self.pages:
            page.setGeometry(self.stage())
        if self.opened:
            self.progress = 1.0
            self.clearMask()

    def keyPressEvent(self, event):
        # клавиши не должны доходить до главного экрана (иначе Ctrl+V начнёт загрузку)
        if event.key() == Qt.Key_Escape:
            self.set_open(False)
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            step = -1 if event.key() == Qt.Key_Up else 1
            self.show_page((self.index + step) % len(self.pages))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(T["bg"]))
