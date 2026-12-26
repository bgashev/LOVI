"""Чат «Поток»: капсулы кнопок, рой сбоку от ответа, вылет реплики из поля, цитата и «вниз»."""
import math

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel,
                               QPushButton, QWidget)

from .. import voiceparts
from ..parts import font
from ..widgets import T, reduced_motion
from . import lens
from .edges import gauss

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
    """Призрак своей реплики: отрывается от поля ввода и встаёт на место в ленте.

    Летит готовый снимок настоящей реплики: буквы разложены один раз и сразу так, как лягут. Раньше текст заново
    переносился по строкам на каждом кадре, и длинный прыгал и тормозил."""
    TALL = 150          # выше этого плашка раскрывается снизу вверх, а не растягивает буквы

    def __init__(self, parent, shot, start, target, seen, field, done):
        """target — где стоит реплика целиком, seen — видимая часть ленты: за неё не вылетаем."""
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        whole, start, seen = QRectF(target), QRectF(start), QRectF(seen)
        goal = whole.intersected(seen)
        goal = goal if goal.height() > 20 else whole
        room = goal.united(start).adjusted(-4, -4, 4, 4).toAlignedRect()
        self.setGeometry(room)
        off = QPointF(room.topLeft())
        self.start, self.target, self.whole = start.translated(-off), goal.translated(-off), whole.translated(-off)
        self.shot, self.field, self.done, self.share, self.last = shot, QColor(field), done, 0.0, None
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(520 if goal.height() > self.TALL else 440)
        self.move_.setStartValue(0.0)
        self.move_.setEndValue(1.0)
        self.move_.setEasingCurve(QEasingCurve.OutQuint)
        self.move_.valueChanged.connect(self.step)
        self.move_.finished.connect(self.land)
        self.landed = False
        # страховка: если анимация встанет, призрак не должен навсегда закрыть поле ввода
        # чёрной плашкой со старым вопросом
        QTimer.singleShot(1400, self, self.land)
        self.show()
        self.raise_()
        self.move_.start()

    def box(self):
        a, b, k = self.start, self.target, self.share
        return QRectF(a.x() + (b.x() - a.x()) * k, a.y() + (b.y() - a.y()) * k, a.width() + (b.width() - a.width()) * k, a.height() + (b.height() - a.height()) * k)

    def step(self, value):
        was, self.share = self.box(), float(value)
        self.update(was.united(self.box()).adjusted(-3, -3, 3, 3).toAlignedRect())      # страницу под нами зря не перерисовываем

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
        k, box = self.share, self.box()
        end = plate()
        fill = QColor(*(round(x + (y - x) * min(1.0, k * 2.5)) for x, y in zip(self.field.getRgb()[:3], end.getRgb()[:3])))
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        radius = min(22, box.height() / 2)
        p.drawRoundedRect(box, radius, radius)
        shape = QPainterPath()
        shape.addRoundedRect(box, radius, radius)
        p.setClipPath(shape)
        p.setOpacity(min(1.0, .25 + k * 1.1))
        # короткая держится за верх, высокая раскрывается от нижней строки
        top = box.bottom() - (self.target.bottom() - self.whole.top()) if self.target.height() > self.TALL else box.top() + (self.whole.top() - self.target.top())
        p.drawPixmap(QPointF(round(box.left()), top), self.shot)
        p.end()


def snapshot(page, card):
    """Карточка картинкой, без подложки окна."""
    ratio = page.devicePixelRatioF()
    shot = QPixmap(max(1, round(card.width() * ratio)), max(1, round(card.height() * ratio)))
    shot.setDevicePixelRatio(ratio)
    shot.fill(Qt.transparent)
    card.render(shot, QPoint(), QRegion(), QWidget.DrawChildren)
    return shot


def faint(shot):
    small = shot.scaled(max(1, shot.width() // 4), max(1, shot.height() // 4), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    small.setDevicePixelRatio(1)
    return small


class Leave(QWidget):
    """Карточка, которую убрали: её снимок стоит на месте, пока не придёт новая, и перетекает в неё.
    Никто не пришёл — тает в размытии."""
    PATIENCE, TIME = 160, 300

    def __init__(self, page, scroll, card):
        super().__init__(page)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.shot, self.k = snapshot(page, card), 0.0
        self.small = faint(self.shot)
        self.spot = QPointF(card.mapTo(scroll.viewport(), QPoint(0, 0)))
        self.size_ = card.width(), card.height()
        self.setGeometry(QRect(scroll.viewport().mapTo(page, QPoint(0, 0)), scroll.viewport().size()))
        self.show()
        QTimer.singleShot(self.PATIENCE, self, self.go)

    def go(self):
        run = QVariantAnimation(self)
        run.setDuration(self.TIME)
        run.setStartValue(0.0)
        run.setEndValue(1.0)

        def step(value):
            self.k = float(value)
            self.update()
        run.valueChanged.connect(step)
        run.finished.connect(self.deleteLater)
        run.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        box = QRectF(self.spot.x(), self.spot.y(), *self.size_)
        if self.k > 0:
            soft = gauss(self.small, .6 + 2.4 * self.k)
            p.setOpacity(1 - self.k)
            p.drawPixmap(box, soft, QRectF(soft.rect()))
        p.setOpacity(max(0.0, 1 - self.k * 2))
        p.drawPixmap(box, self.shot, QRectF(self.shot.rect()))
        p.end()


class Focus(QWidget):
    """Карточка входит в фокус: всплывает из размытия, чуть подрастая, и мягко садится на место.

    Летит снимок поверх ленты, сама карточка ждёт под ним: эффект прямо на ней внутри размытых краёв
    ленты Qt не рисует. Снимок следует за карточкой, если лента в это время едет."""
    RISE, SMALL, TIME = 26.0, .94, 620

    def __init__(self, page, scroll, card, before=None):
        super().__init__(page)
        self.scroll, self.card, self.k = scroll, card, 0.0
        self.before = before          # (снимок ушедшей карточки, её размытая копия, место, размер)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.shot = snapshot(page, card)
        self.wide, self.high = card.width(), card.height()
        self.small = faint(self.shot)
        keep_room(card)
        card.hide()
        self.setGeometry(QRect(scroll.viewport().mapTo(page, QPoint(0, 0)), scroll.viewport().size()))
        self.show()
        self.run = QVariantAnimation(self)
        self.run.setDuration(self.TIME)
        self.run.setStartValue(0.0)
        self.run.setEndValue(1.0)
        self.run.valueChanged.connect(self.step)
        self.run.finished.connect(self.land)
        self.run.start()

    def step(self, value):
        self.k = float(value)
        self.update()

    def land(self):
        from shiboken6 import isValid
        if isValid(self.card):
            self.card.show()
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        from shiboken6 import isValid
        if not isValid(self.card):
            return
        k = self.k
        at = self.card.mapTo(self.scroll.viewport(), QPoint(0, 0))
        ease = 1 - (1 - k) ** 4                              # быстро подлетает, долго садится
        clear = max(0.0, min(1.0, (k - .12) / .5))
        clear = clear * clear * (3 - 2 * clear)
        seen = min(1.0, k / .35)
        scale = self.SMALL + (1 - self.SMALL) * ease
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.before is not None:        # одна карточка перетекает в другую: место и размер едут вместе
            shot, small, spot, size = self.before
            place = QPointF(at) * ease + spot * (1 - ease)
            for picture, soft, own, share, haze in ((shot, small, size, 1 - clear, clear), (self.shot, self.small, (self.wide, self.high), clear, 1 - clear)):
                if share <= 0:
                    continue
                box = QRectF(place.x(), place.y(), *own)
                if haze > .02:
                    misty = gauss(soft, .5 + 2.2 * haze)
                    p.setOpacity(share)
                    p.drawPixmap(box, misty, QRectF(misty.rect()))
                p.setOpacity(share * (1 - haze))
                p.drawPixmap(box, picture, QRectF(picture.rect()))
            return p.end()
        p.translate(at.x() + self.wide / 2, at.y() + self.high / 2 + self.RISE * (1 - ease))
        p.scale(scale, scale)
        box = QRectF(-self.wide / 2, -self.high / 2, self.wide, self.high)
        if clear < 1:
            soft = gauss(self.small, .6 + 2.6 * (1 - clear))
            p.setOpacity(seen)
            p.drawPixmap(box, soft, QRectF(soft.rect()))
        if clear > 0:
            p.setOpacity(seen * clear)
            p.drawPixmap(box, self.shot, QRectF(self.shot.rect()))
        p.end()


def arrive(page, scroll, card):
    """Новая карточка в разговоре: ждём, пока лента её разложит, и показываем."""
    from shiboken6 import isValid
    if reduced_motion():
        return
    gone, page.parting = getattr(page, "parting", None), None
    keep_room(card)
    card.hide()

    def go():
        if not isValid(card):
            return
        before = None
        if gone is not None and isValid(gone):
            before = gone.shot, gone.small, gone.spot, gone.size_
            gone.hide()
            gone.deleteLater()
        card.ensurePolished()
        if page.isVisible() and card.width() > 40 and card.height() > 20:
            Focus(page, scroll, card, before)
        else:
            card.show()
    QTimer.singleShot(40, page, go)


def part(page, scroll, card):
    """Карточку сейчас уберут: запомнить, какой она была."""
    if page.isVisible() and card.isVisible() and not reduced_motion():
        page.parting = Leave(page, scroll, card)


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
