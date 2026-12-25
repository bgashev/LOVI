"""Подсказки «Туман»: капсула с точкой акцента проступает из размытия."""
from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt,
                            QTimer, QVariantAnimation)
from PySide6.QtGui import QColor, QCursor, QFontMetrics, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from .parts import font
from .widgets import T

PAD, SHIFT, HIGH, WIDEST = 18, 8, 34, 360  # поле под тень, всплытие, высота капсулы


class Tip(QWidget):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        for flag in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating,
                     Qt.WA_TransparentForMouseEvents):
            self.setAttribute(flag)
        self.source, self.face, self.t = None, QPixmap(), 0.0
        self.text = ""
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(350)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.watch = QTimer(self)  # курсор мог уйти без события: кнопка уехала или пропала
        self.watch.setInterval(150)
        self.watch.timeout.connect(self._check)

    def popup(self, source, text):
        if self.isVisible() and source is self.source and text == self.text:
            return
        self.source, self.text = source, text
        self._picture(text)
        part = getattr(source, "tip_rect", source.rect)()  # у ряда кнопок — под нужной
        spot = source.mapToGlobal(QPoint(part.center().x(), source.height()))
        screen = QGuiApplication.screenAt(QCursor.pos()) or source.screen()
        area = screen.availableGeometry()
        width, height = self.width(), self.height()
        x = max(area.left(), min(spot.x() - width // 2, area.right() - width + 1))
        y = spot.y() + 6 - PAD - getattr(source, "tip_lift", 0)
        if y + height > area.bottom():  # снизу не помещается: показываем над кнопкой
            y = spot.y() - source.height() - 6 - height + PAD
        self.move(x, y)
        self.anim.stop()
        self.t = 0.0
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.show()
        self.anim.start()
        self.watch.start()

    def _picture(self, text):
        face_font = font(13)
        metrics = QFontMetrics(face_font)
        flags = Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap
        box = metrics.boundingRect(0, 0, WIDEST, 1000, flags, text)
        wide = box.width() + 49
        high = max(HIGH, box.height() + 16)
        self.resize(QSize(wide + 2 * PAD, high + 2 * PAD))
        ratio = self.devicePixelRatioF()
        pix = QPixmap(round(self.width() * ratio), round((high + 2 * PAD) * ratio))
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        pill = QRectF(PAD, PAD, wide, high)
        radius = HIGH / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 5))
        for spread in range(14, 0, -2):  # мягкая тень слоями
            p.drawRoundedRect(pill.adjusted(-spread, -spread + 5, spread, spread + 3),
                              radius + spread, radius + spread)
        p.setBrush(QColor(T["bg"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(pill, radius, radius)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(pill.left() + 17, pill.center().y()), 4, 4)
        p.setPen(QColor(T["fg"]))
        p.setFont(face_font)
        p.drawText(QRectF(pill.left() + 30, pill.top(), box.width() + 3, high), flags, text)
        p.end()
        self.face = pix

    def _step(self, value):
        self.t = value
        self.update()

    def _check(self):
        try:
            source = self.source
            under = source.rect().contains(source.mapFromGlobal(QCursor.pos()))
            if source.isVisible() and under and source.window().isActiveWindow():
                return
        except RuntimeError:  # кнопку уже удалили
            pass
        self.vanish()

    def vanish(self):
        self.watch.stop()
        self.anim.stop()
        self.source = None
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        pix = self.face
        blur = 1 - self.t
        if blur > .02:  # размытие: уменьшаем снимок и растягиваем обратно
            small = pix.size() / (1 + 6 * blur)
            pix = pix.scaled(small, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.setOpacity(min(1.0, self.t * 1.3))
        high = self.height()
        p.drawPixmap(QRectF(0, SHIFT * (self.t - 1), self.width(), high), pix, QRectF(pix.rect()))


class Tips(QObject):
    """Подменяет системные подсказки.

    Фильтр ставится только на те виджеты с подсказкой, над которыми побывал курсор.
    Фильтр на всё приложение ронял программу на Mac при открытии встроенного браузера."""

    HIDE = (QEvent.MouseButtonPress, QEvent.Wheel, QEvent.KeyPress, QEvent.Leave, QEvent.Hide)

    def __init__(self, app):
        super().__init__(app)
        self.tip = None
        self.look = QTimer(self)  # системная подсказка ждёт дольше: успеваем раньше неё
        self.look.setInterval(120)
        self.look.timeout.connect(self.scan)
        self.look.start()

    def scan(self):
        spot = QCursor.pos()
        self.attach(QApplication.widgetAt(spot))
        # поверх окна бывают прозрачные окна-слои: тогда widgetAt видит слой, а не карточку
        # под ним, и вылезает системный прямоугольник с острыми углами. Смотрим и в сами окна.
        for window in QApplication.topLevelWidgets():
            if window.isVisible() and window.geometry().contains(spot):
                self.attach(window.childAt(window.mapFromGlobal(spot)))

    def attach(self, widget):
        while widget is not None:
            if widget.toolTip():
                widget.installEventFilter(self)  # повторная установка не дублирует фильтр
            widget = widget.parentWidget()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.ToolTip and obj.toolTip():
            if obj.window().isActiveWindow():
                self.tip = self.tip or Tip()
                try:
                    self.tip.popup(obj, obj.toolTip())
                except Exception:  # сбой капсулы не должен пропускать системный прямоугольник
                    self.tip.vanish()
            return True
        if self.tip and obj is self.tip.source and kind in self.HIDE:
            self.tip.vanish()
        return False


HUB = None  # одни Tips на программу


def own(widget):
    """Сразу повесить капсулу на виджет, не дожидаясь, пока сканер найдёт его под курсором.

    Сканер ищет виджет через QApplication.widgetAt, а поверх шапки бывают прозрачные
    окна-слои: тогда он не видит кнопку, и вылезает системный прямоугольник."""
    if HUB is not None:
        widget.installEventFilter(HUB)


def install(app):
    global HUB
    HUB = Tips(app)
    return HUB
