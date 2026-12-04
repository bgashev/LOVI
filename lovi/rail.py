"""Настройки «Рельса»: разделы слева, один раздел крупно справа."""
import math

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QAbstractButton, QApplication, QGraphicsOpacityEffect, QVBoxLayout,
                               QWidget)

from . import railart
from .depth import IconButton, icon_path
from .livebutton import LiveButton
from .signature import Signature
from .widgets import T, animate, label, window_shape

STEP, SIZE = 72, 58
FOOT = 38  # нижняя строка: подпись и всё, что стоит с ней на одной линии
OPEN_MS, CLOSE_MS = 720, 480  # «Точка»
ART_LEFT = 590  # правее колонки настроек


def _part(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


def _smooth(t):
    return 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2


def _out(t):
    return 1 - (1 - t) ** 3


def _mix(a, b, k):
    return a + (b - a) * k


class GearButton(LiveButton):
    """Настройки: две черты с колечками, под курсором колечки меняются местами."""

    def __init__(self, tip, size=34):
        super().__init__("gear", tip, size)

    def paint_icon(self, p, center):
        path = QPainterPath()
        for y, x, move in ((-4.5, -3.0, 6.0), (4.5, 3.0, -6.0)):
            knob, r = x + move * self.hover, 2.6
            path.moveTo(-8, y)
            path.lineTo(knob - r, y)
            path.moveTo(knob + r, y)
            path.lineTo(8, y)
            path.addEllipse(QPointF(knob, y), r, r)
        p.save()
        p.translate(center)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["fg"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.restore()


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
    """Окно настроек на всё окно программы, вырастает из точки у шестерёнки."""

    def __init__(self, parent, on_close=None):
        super().__init__(parent)
        self.opened, self.progress, self.index = False, 0.0, 0
        self.anim = self.page_anim = None
        self.icons, self.pieces = [], []  # снимки на время анимации
        self.source = QPointF(105, 27)    # центр шестерёнки
        self.on_close = on_close
        self.pages = []
        self.kinds, self.art_shown = [], 1.0
        self.docked = set()  # разделы со своей нижней строкой
        self.rail = Rail(self)
        self.close_btn = IconButton("close", "Закрыть настройки", 40, True)
        self.close_btn.setParent(self)
        self.close_btn.clicked.connect(lambda: self.set_open(False))
        self.version = Signature(self)  # внизу любого раздела
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    def add_page(self, icon, title, bare=False):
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
        self.kinds.append(icon)
        self.rail.add(icon, title, self.show_page)
        page.hide()
        if not bare:  # иначе раздел сам рисует свой заголовок
            content.addWidget(label(title, "huge"))
            content.addSpacing(8)
        self.close_btn.raise_()
        return content

    def dock(self, widget):
        """Прижимает виджет к низу последнего раздела, на одну линию с подписью."""
        widget.setFixedHeight(FOOT)
        self.pages[-1].layout().addWidget(widget)
        self.docked.add(len(self.pages) - 1)

    def place_version(self):
        x = 153 if self.index in self.docked else 148  # по левому краю содержимого
        self.version.move(x, self.height() - 24 - (FOOT + self.version.height()) // 2)

    def stage(self):
        return self.rect().adjusted(128, 24, -24, -24)

    def settle(self):
        """Останавливает перелистывание и ставит раздел ровно на место."""
        if self.page_anim:
            try:
                self.page_anim.stop()
            except RuntimeError:  # уже отыграла и удалена
                pass
            self.page_anim = None
        for i, page in enumerate(self.pages):
            page.setVisible(i == self.index)
            page.setGraphicsEffect(None)
        self.pages[self.index].setGeometry(self.stage())
        self.place_version()

    def show_page(self, index):
        if self.pieces:  # настройки ещё выезжают
            return
        self.index = index
        self.rail.select(index)
        self.settle()
        page = self.pages[index]
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0)
        page.setGraphicsEffect(effect)

        def step(v):
            self.art_shown = v
            self.update()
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
        if self.anim:
            self.anim.stop()
        if not self.pieces:  # иначе передумали на полпути: снимки уже есть
            if opened:
                self.setGeometry(self.parentWidget().rect())
                self.version.setChecked(False)
                self.version.anim.stop()
                self.version._step(0.0)
                self.index = 0
                self.rail.select(0)
                self.rail.anim.stop()
                self.rail.pos_ = 0.0
                self.show()
                self.raise_()
            self.snapshot()
        if opened:
            self.setFocus()
        goal = 1.0 if opened else 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.progress))
        self.anim.setEndValue(goal)
        self.anim.setDuration(max(1, int((OPEN_MS if opened else CLOSE_MS)
                                         * abs(goal - self.progress))))
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._finished)
        self.anim.start()
        if not opened and self.on_close:
            self.on_close()

    def _picture(self, widget):
        ratio = self.devicePixelRatioF()
        pix = QPixmap(round(widget.width() * ratio), round(widget.height() * ratio))
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.transparent)
        widget.render(pix, QPoint(), QRegion(), QWidget.DrawChildren)
        return QPointF(widget.mapTo(self, QPoint(0, 0))), pix

    def snapshot(self):
        """Снимает кнопки и раздел, а сами их прячет: дальше рисуем только снимки."""
        self.settle()
        self.rail.show()
        self.close_btn.show()
        self.version.show()
        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
        page = self.pages[self.index]
        page.layout().activate()
        self.icons = [self._picture(item) for item in self.rail.buttons]
        items = [w for w in page.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                 if not (w.isHidden() and w.testAttribute(Qt.WA_WState_ExplicitShowHide))
                 and w.width() and w.height()]
        rows = sorted({w.y() for w in items})
        self.pieces = [(rows.index(w.y()), *self._picture(w)) for w in items]
        self.pieces.append((0, *self._picture(self.close_btn)))
        self.pieces.append((3, *self._picture(self.version)))
        for widget in (self.rail, self.close_btn, self.version, page):
            widget.hide()

    def _step(self, value):
        self.progress = value
        self.update()

    def _finished(self):
        self.icons, self.pieces = [], []
        if self.opened:
            self.progress = 1.0
            self.rail.show()
            self.close_btn.show()
            self.version.show()
            self.settle()
            self.close_btn.raise_()
        else:
            self.progress = 0.0
            self.hide()
        self.update()

    def resizeEvent(self, _):
        self.rail.setGeometry(16, 64, 84, self.height() - 80)
        self.close_btn.move(self.width() - 64, 60)
        self.place_version()
        for page in self.pages:
            page.setGeometry(self.stage())
        if self.pieces:  # окно изменили на ходу: доводим анимацию сразу
            self.anim.stop()
            self._finished()

    def keyPressEvent(self, event):
        # клавиши не должны доходить до главного экрана (иначе Ctrl+V начнёт загрузку)
        if event.key() == Qt.Key_Escape:
            self.set_open(False)
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            step = -1 if event.key() == Qt.Key_Up else 1
            self.show_page((self.index + step) % len(self.pages))

    def art_area(self):
        """Квадрат для рисунка в пустой правой части; None, если окно узкое."""
        left, right = ART_LEFT, self.width() - 24
        side = min(right - left - 24, self.height() * .6, 380)
        if side < 180:
            return None
        return QRectF((left + right - side) / 2, (self.height() - side) / 2, side, side)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = window_shape(self.rect())
        if not self.pieces:
            p.fillPath(shape, QColor(T["bg"]))
            area = self.art_area()
            if area and self.pages and self.kinds[self.index] != "user":  # «Вход» занят площадками
                railart.draw(p, self.kinds[self.index], area, self.art_shown)
            return
        t = self.progress
        p.setClipPath(shape)
        back = QColor(T["bg"])
        back.setAlphaF(_out(_part(t, 0, .4)))
        p.fillPath(shape, back)
        self.paint_dot(p, t)
        for index, (at, pix) in enumerate(self.icons):
            k = _out(_part(t, .45 + index * .07, .75 + index * .07))
            if k > 0:
                p.setOpacity(k)
                p.drawPixmap(at + QPointF(0, 8 * (1 - k)), pix)
        appear = _part(t, .5, 1)
        for row, at, pix in self.pieces:  # раздел поднимается строка за строкой
            k = _out(max(0.0, min(1.0, appear * 1.8 - min(row, 3) * .25)))
            if k > 0:
                p.setOpacity(k)
                p.drawPixmap(at + QPointF(0, 14 * (1 - k)), pix)

    def paint_dot(self, p, t):
        """Точка летит от шестерёнки к разделу, и из неё вытягивается колонка."""
        rail = QRectF(self.rail.geometry())
        goal = QPointF(rail.center().x(),
                       rail.top() + self.rail.top() + self.rail.pos_ * STEP + SIZE / 2)
        grow = _smooth(_part(t, .38, .75))
        p.setPen(Qt.NoPen)
        if grow > 0:
            start = QRectF(goal.x() - SIZE / 2, goal.y() - SIZE / 2, SIZE, SIZE)
            column = QRectF(_mix(start.x(), rail.x(), grow), _mix(start.y(), rail.y(), grow),
                            _mix(start.width(), rail.width(), grow),
                            _mix(start.height(), rail.height(), grow))
            p.setOpacity(min(1.0, grow * 3))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(column, column.width() / 2, column.width() / 2)
        m = _smooth(_part(t, 0, .42))
        way = goal - self.source
        stretch = math.sin(math.pi * m)
        radius = _mix(7, SIZE / 2, m)
        p.save()
        p.setOpacity(_part(t, 0, .08))
        p.translate(self.source.x() + way.x() * m, self.source.y() + way.y() * m * m)
        p.rotate(math.degrees(math.atan2(way.y(), way.x())) - 90)
        p.scale(1 - .25 * stretch, 1 + .7 * stretch)  # капля вытягивается по ходу
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(QPointF(0, 0), radius, radius)
        p.restore()
