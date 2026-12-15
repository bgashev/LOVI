"""Чат «Поток»: капсулы кнопок, рой сбоку от ответа, вылет реплики из поля, цитата и «вниз»."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                               QPushButton, QWidget)

from .. import voiceparts
from ..parts import font
from ..widgets import T
from . import chatlook, lens

GUTTER = 56      # поле слева под рой

_DOTS = []
for _i in range(70):
    _y = 1 - 2 * (_i + .5) / 70
    _r, _a = math.sqrt(1 - _y * _y), _i * 2.39996
    _DOTS.append((math.cos(_a) * _r, _y, math.sin(_a) * _r))


def dot_orb(p, centre, radius):
    """Застывший маленький рой у прежних ответов."""
    p.setPen(Qt.NoPen)
    tone = QColor(T["ac"])
    for x, y, z in _DOTS:
        tone.setAlphaF(.18 + .42 * (z + 1) / 2)
        p.setBrush(tone)
        size = .55 + (z + 1) * .4
        p.drawEllipse(QPointF(centre.x() + x * radius, centre.y() + y * radius), size, size)


def plate():
    """Реплики и значки под ними: ночью чёрные, как поле ввода; днём молочные."""
    night = QColor(T["bg"]).lightness() < 128
    return QColor(0, 0, 0) if night else voiceparts.cool()


class Pill(QWidget):
    """Общая подложка для значков под репликой."""

    def __init__(self, *buttons):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        for button in buttons:
            row.addWidget(button)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(plate())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)


def keep_room(widget):
    """Спрятанный виджет держит место: лента не прыгает при наведении."""
    policy = widget.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    widget.setSizePolicy(policy)


class Fly(QWidget):
    """Призрак своей реплики: отрывается от поля ввода и встаёт на место в ленте."""

    def __init__(self, parent, text, start, target, field, done):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.text, self.start, self.target = text, QRectF(start), QRectF(target)
        self.field, self.done, self.share = QColor(field), done, 0.0
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(440)
        self.move_.setStartValue(0.0)
        self.move_.setEndValue(1.0)
        self.move_.setEasingCurve(QEasingCurve.OutCubic)
        self.move_.valueChanged.connect(self.step)
        self.move_.finished.connect(self.land)
        self.landed = False
        # страховка: если анимация встанет, призрак не должен навсегда закрыть поле ввода
        # чёрной плашкой со старым вопросом
        QTimer.singleShot(1400, self, self.land)
        self.show()
        self.raise_()
        self.move_.start()

    def step(self, value):
        self.share = float(value)
        self.update()

    def land(self):
        if self.landed:
            return
        self.landed = True
        self.move_.stop()
        self.hide()
        try:
            self.done()
        finally:
            self.deleteLater()

    def paintEvent(self, _):
        k = self.share
        a, b = self.start, self.target
        box = QRectF(a.x() + (b.x() - a.x()) * k, a.y() + (b.y() - a.y()) * k,
                     a.width() + (b.width() - a.width()) * k, a.height() + (b.height() - a.height()) * k)
        end = plate()
        fill = QColor(*(round(x + (y - x) * k) for x, y in zip(self.field.getRgb()[:3], end.getRgb()[:3])))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        radius = min(22, box.height() / 2)
        p.drawRoundedRect(box, radius, radius)
        p.setPen(QColor(T["fg"]))
        p.setFont(chatlook.font())
        p.drawText(box.adjusted(16, 10, -16, -6), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, self.text)


def fade_in(widget, ms=320):
    """Плашка проявляется за треть секунды. Эффект снимается сразу после: под ним виджет
    рисуется через лишний слой, а чужой эффект (полёт) не трогаем."""
    from shiboken6 import isValid
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    run = QVariantAnimation(widget)
    run.setDuration(ms)
    run.setStartValue(0.0)
    run.setEndValue(1.0)
    run.setEasingCurve(QEasingCurve.OutCubic)

    def mine():
        return isValid(widget) and isValid(effect) and widget.graphicsEffect() is effect

    def step(value):
        if mine():
            effect.setOpacity(float(value))

    def done():
        if mine():
            widget.setGraphicsEffect(None)

    run.valueChanged.connect(step)
    run.finished.connect(done)
    run.start(QVariantAnimation.DeleteWhenStopped)


def hide_for_flight(widget):
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)


def _chip(text, slot, ink="card"):
    button = QPushButton(text)
    button.setCursor(Qt.PointingHandCursor)
    button.setFixedHeight(30)
    button.setStyleSheet(f"QPushButton {{ border: none; border-radius: 15px; padding: 0 12px; "
                         f"background: transparent; color: {T[ink]}; font-size: 12px; font-weight: 700; }}"
                         f"QPushButton:hover, QPushButton:focus {{ background: rgba(128,128,128,60); }}")
    button.clicked.connect(lambda _=False: slot())
    return button


class Float(QWidget):
    """Капсула над выделенным куском ответа."""

    def __init__(self, parent, ask, copy):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        self.ask, self.copy = _chip("Спросить про это", ask), _chip("Копировать", copy)
        row.addWidget(self.ask)
        row.addWidget(self.copy)
        self.hide()

    def open_at(self, point):
        """point — место мыши в координатах родителя; капсула встаёт над ним."""
        for button in (self.ask, self.copy):   # тема могла смениться
            button.setStyleSheet(button.styleSheet().split("color:")[0] + f"color: {T['card']};" +
                                 button.styleSheet().split("color:", 1)[1].split(";", 1)[1])
        self.adjustSize()
        x = max(8, min(self.parentWidget().width() - self.width() - 8, point.x() - self.width() // 2))
        self.move(x, max(50, point.y() - self.height() - 14))
        self.show()
        self.raise_()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)


class Cite(QWidget):
    """Цитата над полем ввода: о каком куске пойдёт вопрос."""

    def __init__(self, drop):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 2, 4, 0)
        row.setSpacing(8)
        self.label = QLabel()
        self.label.setTextFormat(Qt.PlainText)
        row.addWidget(self.label, 1)
        self.close_btn = lens.Round("close", "Убрать цитату", drop, 24)
        row.addWidget(self.close_btn)
        self.text = ""
        self.hide()

    def set(self, text):
        self.text = text
        line = " ".join(text.split())
        self.label.setStyleSheet(f"color: {T['mu']}; font-size: 12px; border-left: 2px solid {T['ac']}; "
                                 "padding-left: 8px;")
        self.label.setText(QFontMetrics(font(12, False)).elidedText(line, Qt.ElideRight, 480))
        self.setVisible(bool(text))


class Down(QAbstractButton):
    """К последнему сообщению."""

    def __init__(self, parent, slot):
        super().__init__(parent)
        self.setFixedSize(36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Вниз")
        self.setAccessibleName("Прокрутить вниз")
        self.clicked.connect(lambda _=False: slot())
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(plate())
        p.drawEllipse(QRectF(self.rect()))
        p.setPen(QPen(QColor(T["fg"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(18, 11, 18, 24)
        p.drawLine(12, 19, 18, 25)
        p.drawLine(24, 19, 18, 25)


class Gutter(QWidget):
    """Лента: в левом поле у прежних ответов стоят маленькие рои (у последнего — живой)."""

    def __init__(self, page):
        super().__init__()
        self.page = page

    def paintEvent(self, event):
        page = self.page
        if not hasattr(page, "messages"):
            return
        left = page.feed.contentsMargins().left()
        if left < 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for message in page.messages():
            if message.role != "user" and not message.latest and message.isVisible() \
                    and event.rect().adjusted(0, -40, 0, 40).contains(event.rect().x(), message.y() + 17):
                dot_orb(p, QPointF(left - 23, message.y() + 17), 11)
