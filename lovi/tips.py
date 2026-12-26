"""Подсказки «Туман»: капсула с точкой акцента проступает из размытия."""
from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt,
                            QTimer, QVariantAnimation)
from PySide6.QtGui import QColor, QCursor, QFontMetrics, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QApplication, QWidget

from . import coast
from .parts import font
from .widgets import T

PAD, SHIFT, HIGH, WIDEST = 18, 8, 34, 360  # поле под тень, всплытие, высота капсулы
BIG = 90        # виджет выше этого — не кнопка: подсказка идёт к мыши


class Tip(QWidget):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        for flag in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating,
                     Qt.WA_TransparentForMouseEvents):
            self.setAttribute(flag)
        self.source, self.face, self.t, self.aside = None, QPixmap(), 0.0, False
        self.text = ""
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(350)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.watch = QTimer(self)  # курсор мог уйти без события: кнопка уехала или пропала
        self.watch.setInterval(150)
        self.watch.timeout.connect(self._check)

    def popup(self, source, text, at=None, zone=None, aside=False):
        """at — место мыши в source: у больших рисованных виджетов подсказка стоит под мышью или под зоной, а не под самим виджетом."""
        if self.isVisible() and source is self.source and text == self.text:
            return
        self.source, self.text, self.aside = source, text, aside        # aside: слова дали со стороны, сверять не с чем
        self._picture(text)
        part = zone or getattr(source, "tip_rect", source.rect)()             # у ряда кнопок — под нужной
        if zone is not None:
            spot, over = source.mapToGlobal(QPoint(part.center().x(), part.bottom() + 1)), part.height()
        elif not hasattr(source, "tip_rect") and (source.height() > BIG or source.width() > 4 * BIG):
            mouse = source.mapToGlobal(at) if at is not None else QCursor.pos()
            spot, over = mouse + QPoint(0, 16), 24
        else:
            lift = getattr(source, "tip_lift", 0)
            spot, over = source.mapToGlobal(QPoint(part.center().x(), source.height() - lift)), source.height() - lift
        area = self.room(source)
        width, height = self.width(), self.height()
        x = max(area.left() - PAD + 6, min(spot.x() - width // 2, area.right() - width + PAD - 5))
        y = spot.y() + 6 - PAD
        if y + height - PAD > area.bottom():  # снизу не помещается: показываем над кнопкой
            y = spot.y() - over - 6 - height + PAD
        self.move(x, y)
        self.anim.stop()
        self.t = 0.0
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.show()
        self.anim.start()
        self.watch.start()

    @staticmethod
    def room(source):
        """Где подсказке можно стоять: внутри своего окна, а у маленьких окошек — на всём экране."""
        screen = (QGuiApplication.screenAt(QCursor.pos()) or source.screen()).availableGeometry()
        own = source.window().frameGeometry()
        return screen & own if own.width() > 700 and own.height() > 420 else screen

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
            here = source.mapFromGlobal(QCursor.pos())
            if source.isVisible() and source.rect().contains(here) and source.window().isActiveWindow():
                words, zone = said(source, here)
                if self.aside or words == self.text:
                    return
                if words:                       # мышь перешла на соседнюю кнопку того же виджета
                    return self.popup(source, words, here, zone)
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


def said(widget, at):
    """(слова, зона) для этого места виджета. tip_at(место) → (слова, QRect) есть у виджетов, которые рисуют кнопки сами.
    Слова None — подсказку показали со стороны, сверять не с чем."""
    if hasattr(widget, "tip_at"):
        words, zone = widget.tip_at(at)
        return words or "", QRectF(zone).toRect() if zone is not None else None
    if widget.toolTip():
        return widget.toolTip(), None
    if isinstance(widget.parentWidget(), QAbstractItemView) and widget is widget.parentWidget().viewport():
        index = widget.parentWidget().indexAt(at)
        words = index.data(Qt.ToolTipRole) if index.isValid() else None
        return str(words or ""), widget.parentWidget().visualRect(index) if words else None
    return None, None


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
            if window.inherits("QTipLabel"):
                if window.isVisible():
                    self.adopt(window, spot)
                continue
            if window.isVisible() and window.geometry().contains(spot):
                self.attach(window.childAt(window.mapFromGlobal(spot)))

    def adopt(self, label, spot):
        """Qt показал свою подсказку сам (так делают встроенные страницы): прячем её и говорим то же капсулой."""
        words, under = label.text(), QApplication.widgetAt(spot) or QApplication.activeWindow()
        label.hide()
        if words and under is not None:
            self.say(under, words, under.mapFromGlobal(spot), None, True)

    def attach(self, widget):
        coast.under(widget)                 # заодно: списки под мышью получают прокрутку с весом
        while widget is not None:
            if widget.toolTip() or hasattr(widget, "tip_at") or isinstance(widget.parentWidget(), QAbstractItemView):
                widget.installEventFilter(self)  # повторная установка не дублирует фильтр
            widget = widget.parentWidget()

    def say(self, widget, words, at, zone, aside=False):
        self.tip = self.tip or Tip()
        try:
            self.tip.popup(widget, words, at, zone, aside)
        except Exception:  # сбой капсулы не должен пропускать системный прямоугольник
            self.tip.vanish()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.ToolTip:
            words, zone = said(obj, event.pos())
            if words is None:
                return False
            if words and obj.window().isActiveWindow():
                self.say(obj, words, event.pos(), zone)
            elif self.tip:
                self.tip.vanish()
            return True
        if self.tip and obj is self.tip.source and kind in self.HIDE:
            self.tip.vanish()
        return False


HUB = None  # одни Tips на программу


def show(widget, words, at=None):
    """Сказать прямо сейчас, вместо QToolTip.showText. at — место в окне экрана."""
    if HUB is None:
        return
    if words:
        HUB.say(widget, words, None if at is None else widget.mapFromGlobal(at), None, True)
    else:
        hide()


def hide():
    if HUB is not None and HUB.tip is not None:
        HUB.tip.vanish()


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
