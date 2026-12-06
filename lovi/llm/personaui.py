"""PERSONA и «Память» на экране: список в боковой панели, пошаговая настройка, знакомство.

Чат остаётся один: персона только меняет, кто и как в нём отвечает."""
import math
import os
import time

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPointF, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from ..parts import font
from ..toolbox import Work
from ..typeface import DISPLAY
from ..widgets import T, button
from . import hear, lens, media, memport, orbs, parts, persona, slash, voicedock, voices
from . import sure, swarm
from .swarm import Swarm

CORAL = ("#ff5c39", "#ff8a5c")
STEPS = ("Голос", "Аватар", "Цель", "Навыки", "Знакомство")
WAYS = (("call", "Созвоном"), ("voice", "Голосовыми"), ("text", "Текстом"))


# --- лицо персоны -----------------------------------------------------------------------
_pictures = {}


def picture(path):
    if path not in _pictures:
        _pictures[path] = QImage(path)
    return _pictures[path]


def shrink(path):
    """Готовую аватарку ужать до persona.AVATAR: движок берёт только кратное 64."""
    image = QImage(path)
    if not image.isNull() and image.width() > persona.AVATAR:
        image.scaled(persona.AVATAR, persona.AVATAR, Qt.IgnoreAspectRatio,
                     Qt.SmoothTransformation).save(path, "PNG")


def face(p, box, item):
    """Нарисованная аватарка или силуэт по голосу — всегда в кружке."""
    p.save()
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    round_ = QPainterPath()
    round_.addEllipse(box)
    p.setClipPath(round_, Qt.IntersectClip)
    image = picture(item["avatar"]) if item.get("avatar") else None
    if image is not None and not image.isNull():
        ratio = box.width() / box.height()
        wide = min(image.width(), image.height() * ratio)
        high = wide / ratio
        top = 0 if image.height() > image.width() else (image.height() - high) / 2
        p.drawImage(box, image, QRectF((image.width() - wide) / 2, top, wide, high))
    else:
        p.fillRect(box, QColor("#e9e4db" if not lens.dark() else "#3a3733"))
        p.translate(box.topLeft())
        p.scale(box.width() / 100, box.height() / 100)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a2724" if not lens.dark() else "#d8d3ca"))
        if voices.female(item["voice"]):
            hair = QPainterPath(QPointF(28, 66))
            hair.cubicTo(24, 34, 30, 15, 50, 15)
            hair.cubicTo(70, 15, 76, 34, 72, 66)
            hair.cubicTo(64, 60, 36, 60, 28, 66)
            p.drawPath(hair)
            p.setBrush(QColor("#bdb6ab" if not lens.dark() else "#6d6860"))
            p.drawEllipse(QPointF(50, 40), 15, 17)
            p.setBrush(QColor("#2a2724" if not lens.dark() else "#d8d3ca"))
            wide, top = 28, 68
        else:
            p.drawEllipse(QPointF(50, 39), 17, 19)
            wide, top = 36, 66
        body = QPainterPath(QPointF(50 - wide, 102))
        body.cubicTo(50 - wide, top + 6, 36, top, 50, top)
        body.cubicTo(64, top, 50 + wide, top + 6, 50 + wide, 102)
        p.drawPath(body)
    p.restore()


class Portrait(QWidget):
    """Кадр аватарки в настройке."""

    def __init__(self, item, side):
        super().__init__()
        self.item = item
        self.setFixedSize(side, side)

    def paintEvent(self, _):
        p = QPainter(self)
        face(p, QRectF(self.rect()), self.item)
        p.end()


# --- боковая панель ---------------------------------------------------------------------
class Roster(QWidget):
    """«PERSONA»: список персон, «Новая персона» и «Память»."""
    HEAD, ROW, ACT = 24, 42, 38

    def __init__(self, host):
        super().__init__()
        self.host, self.hover = host, None
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("PERSONA")
        self.fill()

    def fill(self):
        count = len(self.host.book.items)
        rows = count * self.ROW + (8 if count else 0)
        self.setFixedHeight(self.HEAD + rows + self.ACT * (3 if count < persona.MOST else 2) + 6)
        self.update()

    def zones(self):
        """[(что, прямоугольник)] сверху вниз."""
        out, y = [], self.HEAD
        items = self.host.book.items
        if items:
            y += 4
            for item in items:
                out.append((item["id"], QRectF(4, y, self.width() - 8, self.ROW)))
                y += self.ROW
            y += 4
        if len(items) < persona.MOST:
            out.append(("new", QRectF(0, y, self.width(), self.ACT)))
            y += self.ACT
        out.append(("memory", QRectF(0, y, self.width(), self.ACT)))
        y += self.ACT
        out.append(("skills", QRectF(0, y, self.width(), self.ACT)))
        return out

    def under(self, point):
        return next((key for key, box in self.zones() if box.contains(point)), None)

    def mouseMoveEvent(self, event):
        self.hover = self.under(event.position())
        self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        key = self.under(event.position())
        if key is None:
            return
        if key == "new":
            return self.host.create()
        if key == "memory":
            return self.host.show_memory()
        if key == "skills":
            return self.host.show_skills()
        if event.button() == Qt.RightButton or event.position().x() > self.width() - 40:
            return self.menu(key, event.globalPosition().toPoint())
        self.host.select("" if key == self.host.book.active_id else key)

    def menu(self, key, at):
        active = key == self.host.book.active_id
        lens.Menu(self.window(), [
            ("Настроить", lambda: self.host.edit(key)),
            ("Познакомиться", lambda: self.host.edit(key, 4)),
            ("Без персоны" if active else "Выбрать", lambda: self.host.select("" if active else key)),
            ("Удалить", lambda: self.host.delete(key))]).popup(at)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        book = self.host.book
        p.setFont(font(10))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(10, 0, self.width(), self.HEAD), Qt.AlignVCenter, "PERSONA")
        p.drawText(QRectF(0, 0, self.width() - 10, self.HEAD), Qt.AlignVCenter | Qt.AlignRight,
                   f"{len(book.items)} из {persona.MOST}")
        zones = self.zones()
        if book.items:
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(QRectF(.5, self.HEAD + .5, self.width() - 1,
                                     len(book.items) * self.ROW + 7), 16, 16)
        for key, box in zones:
            item = book.find(key)
            if item:
                chosen = key == book.active_id
                if chosen or self.hover == key:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(T["fg"] if chosen else T["soft"]))
                    p.drawRoundedRect(box.adjusted(0, 1, 0, -1), 12, 12)
                ink = QColor(T["bg" if chosen else "fg"])
                face(p, QRectF(box.x() + 6, box.y() + 6, 30, 30), item)
                p.setFont(font(13))
                p.setPen(ink)
                room = int(box.width() - 84)
                p.drawText(QRectF(box.x() + 44, box.y() + 5, room, 17), Qt.AlignVCenter,
                           QFontMetrics(p.font()).elidedText(item["name"], Qt.ElideRight, room))
                soft = QColor(ink)
                soft.setAlphaF(.6)
                p.setPen(soft)
                p.setFont(font(11, False))
                p.drawText(QRectF(box.x() + 44, box.y() + 22, room, 15), Qt.AlignVCenter,
                           voices.name(item["voice"]))
                p.setPen(Qt.NoPen)
                p.setBrush(soft)
                for step in (-5, 0, 5):
                    p.drawEllipse(QPointF(box.right() - 18 + step, box.center().y()), 1.6, 1.6)
                continue
            if self.hover == key:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["soft"]))
                p.drawRoundedRect(box.adjusted(0, 2, 0, -2), 14, 14)
            lens.draw(p, {"new": "plus", "skills": "file"}.get(key, "think"), QPointF(24, box.center().y()), 16,
                      QColor(T["fg"]), 1.8)
            p.setFont(font(13))
            p.setPen(QColor(T["fg"]))
            p.drawText(box.adjusted(48, 0, -8, 0), Qt.AlignVCenter,
                       {"new": "Новая персона", "skills": "Навыки"}.get(key, "Память"))
            if key == "skills":
                active = self.host.book.active
                count = len([s for s in active["skills"] if s["on"]]) if active else 0
                p.setFont(font(11, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(box.adjusted(0, 0, -12, 0), Qt.AlignVCenter | Qt.AlignRight, str(count))
            if key == "memory":
                p.setFont(font(11, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(box.adjusted(0, 0, -12, 0), Qt.AlignVCenter | Qt.AlignRight,
                           str(len(self.host.memory.items)))
        p.end()


class Badge(QAbstractButton):
    """Кто сейчас отвечает: капсула рядом с моделью."""

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(36)
        self.clicked.connect(lambda _=False: self.menu())

    def fit(self):
        item = self.host.book.active
        if item:
            name = QFontMetrics(font(13)).elidedText(item["name"], Qt.ElideRight, 150)
            self.setFixedWidth(QFontMetrics(font(13)).horizontalAdvance(name) + 68)
            self.setAccessibleName("Персона: " + item["name"])
        self.update()

    def menu(self):
        key = self.host.book.active_id
        lens.drop(self, [("Настроить", lambda: self.host.edit(key)),
                         ("Познакомиться", lambda: self.host.edit(key, 4)),
                         ("Без персоны", lambda: self.host.select(""))])

    def paintEvent(self, _):
        item = self.host.book.active
        if not item:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lens.slab(p, self.rect(), 18)
        face(p, QRectF(6, 6, 24, 24), item)
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(38, 0, self.width() - 62, 36), Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(item["name"], Qt.ElideRight, 150))
        lens.draw(p, "down", QPointF(self.width() - 16, 18), 15, T["mu"])
        p.end()


# --- в разговоре ------------------------------------------------------------------------
class Hero(QWidget):
    """«Познакомимся?» — пока персона не знает, зачем она."""

    def __init__(self, host):
        super().__init__()
        self.host, self.phase = host, 0.0
        self.setFixedHeight(122)
        box = QVBoxLayout(self)
        box.setContentsMargins(84, 74, 14, 10)
        row = QHBoxLayout()
        row.setSpacing(8)
        for way, title in WAYS:
            item = button(title, "way", lambda way=way: self.host.meet(way))
            row.addWidget(item)
        row.addStretch()
        box.addLayout(row)
        self.setStyleSheet(
            "QPushButton#way { background: #ffffff; color: #1d1b18; border: none; border-radius: 16px;"
            " min-height: 32px; padding: 0 16px; font-size: 12px; font-weight: 800; }"
            "QPushButton#way:hover { background: #1d1b18; color: #ffffff; }")
        self.pulse = QTimer(self)
        self.pulse.setInterval(16)
        self.pulse.timeout.connect(self.beat)

    def beat(self):
        self.phase = (self.phase + .0072) % 1
        self.update()

    def showEvent(self, event):
        self.pulse.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.pulse.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        fill = QLinearGradient(0, 0, self.width(), self.height())
        fill.setColorAt(0, QColor(CORAL[0]))
        fill.setColorAt(1, QColor(CORAL[1]))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(self.rect()), 24, 24)
        centre = QPointF(44, 42)
        ring = QColor(255, 255, 255, int(130 * (1 - self.phase)))
        p.setPen(QPen(ring, 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(centre, 24 + 12 * self.phase, 24 + 12 * self.phase)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(centre, 24, 24)
        lens.draw(p, "mic", centre, 24, QColor(CORAL[0]), 2.0)
        title = font(20)
        title.setFamily(DISPLAY)
        p.setFont(title)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(84, 14, self.width() - 96, 30), Qt.AlignVCenter, "Познакомимся?")
        p.setFont(font(12, False))
        line = "Персона задаст 30 вопросов и настроится под тебя"
        p.drawText(QRectF(84, 44, self.width() - 96, 20), Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(line, Qt.ElideRight, self.width() - 96))
        p.end()


class MeetBar(QWidget):
    """Сколько вопросов позади: по центру над полем ввода."""

    def __init__(self, host):
        super().__init__()
        self.host, self.step, self.at = host, 0, 0.0
        self.setFixedSize(420, 58)
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 30, 10, 2)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch()
        for title, word in (("Назад", "назад"), ("Пропустить", "пропусти"),
                            ("Подвести итог", "хватит")):
            row.addWidget(lens.capsule(title, "mini", lambda word=word: self.host.answer(word)))
        row.addStretch()
        box.addLayout(row)
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(420)
        self.glide.setEasingCurve(QEasingCurve.OutCubic)
        self.glide.valueChanged.connect(self.moved)

    def moved(self, value):
        self.at = value
        self.update()

    def show_step(self, step):
        if step == self.step and self.isVisible():
            return
        self.step = step
        self.glide.stop()
        self.glide.setStartValue(float(self.at))
        meeting = self.host.meeting
        self.glide.setEndValue(step / len(meeting.questions if meeting else persona.QUESTIONS))
        self.glide.start()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(10, 0, 200, 18), Qt.AlignVCenter, "Знакомство")
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(self.width() - 210, 0, 200, 18), Qt.AlignVCenter | Qt.AlignRight,
                   f"{self.step} из {len(self.host.meeting.questions) if self.host.meeting else len(persona.QUESTIONS)}")
        track = QRectF(10, 20, self.width() - 20, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(lens.tint("fg", .1))
        p.drawRoundedRect(track, 3.5, 3.5)
        if self.at > 0:
            fill = QLinearGradient(track.topLeft(), track.topRight())
            fill.setColorAt(0, QColor(CORAL[1]))
            fill.setColorAt(1, QColor(CORAL[0]))
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(track.x(), track.y(), max(7.0, track.width() * self.at), 7),
                              3.5, 3.5)
        p.end()


class Notice(QFrame):
    """«Запомнил… Отменить» над полем ввода."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("notice")
        self.setAttribute(Qt.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 5, 6, 5)
        row.setSpacing(10)
        self.label = QLabel()
        row.addWidget(self.label)
        self.undo = lens.capsule("Отменить", "", self.take_back)
        row.addWidget(self.undo)
        self.action = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(6000)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def tell(self, text, action=None, above=0):
        self.setStyleSheet(
            f"#notice {{ background: {T['fg']}; border-radius: 17px; }}"
            f"#notice QLabel {{ color: {T['bg']}; font-size: 12px; font-weight: 700; }}"
            f"#notice QPushButton {{ background: {T['ac']}; color: {T['on']}; border: none;"
            " border-radius: 13px; min-height: 26px; padding: 0 12px; font-weight: 800; }")
        self.label.setText(QFontMetrics(font(12)).elidedText(text, Qt.ElideRight, 380))
        self.action = action
        self.undo.setVisible(bool(action))
        self.adjustSize()
        stack = self.parentWidget()
        self.move((stack.width() - self.width()) // 2,
                  max(46, (above or stack.height() - 130) - self.height() - 8))
        self.show()
        self.raise_()
        self.timer.start()

    def take_back(self):
        action, self.action = self.action, None
        self.hide()
        if action:
            action()


# --- полноэкранные листы ----------------------------------------------------------------
def label(text, name="cap", wrap=False):
    item = QLabel(text)
    item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    item.setWordWrap(wrap)
    return item


def pick(text, on, slot):
    """Капсула выбора: выбранная — чернильная."""
    item = button(text, "pick", slot)
    item.setCheckable(True)
    item.setChecked(on)
    return item


def tile(icon, title, note, *actions, hot=False):
    """Карточка: значок, заголовок с пояснением и кнопки справа."""
    frame = QFrame()
    frame.setObjectName("tile")
    frame.setProperty("hot", hot)
    row = QHBoxLayout(frame)
    row.setContentsMargins(14, 12, 14, 12)
    row.setSpacing(12)
    if icon:
        row.addWidget(lens.Round(icon, "", None, 42, "glass"), 0, Qt.AlignTop)
    words_ = QVBoxLayout()
    words_.setSpacing(2)
    words_.addWidget(label(title, "tiletitle", True))
    if note:
        words_.addWidget(label(note, "hint", True))
    row.addLayout(words_, 1)
    for action in actions:
        row.addWidget(action, 0, Qt.AlignVCenter)
    return frame


def row_of(*widgets, stretch=True):
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in widgets:
        row.addWidget(widget)
    if stretch:
        row.addStretch()
    return row


class Panel(QWidget):
    """Лист поверх разговора: заголовок, прокрутка и кнопки внизу."""

    def __init__(self, host):
        super().__init__(host.page.stack)
        self.host = host
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.StrongFocus)
        host.page.stack.installEventFilter(self)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 4, 12, 10)
        outer.addStretch()
        column = QWidget()
        column.setMaximumWidth(520)
        outer.addWidget(column, 100)
        outer.addStretch()
        box = QVBoxLayout(column)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        head = QHBoxLayout()
        self.title = label("", "title")
        head.addWidget(self.title, 1)
        self.exit = lens.Capsule("Закрыть", self.dismiss, "", "close", 36)
        self.exit.setToolTip("Закрыть (Esc)")
        head.addWidget(self.exit)
        box.addLayout(head)
        self.top = QVBoxLayout()
        box.addLayout(self.top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(self.scroll, 1)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(8)
        box.addLayout(self.foot)
        self.body = None
        self.hide()

    def restyle(self):
        self.setStyleSheet(f"""
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLabel#title {{ color: {T['fg']}; font-size: 20px; font-weight: 800; }}
QLabel#cap {{ color: {T['mu']}; font-size: 10px; font-weight: 800; padding: 8px 2px 0; }}
QLabel#muted {{ color: {T['mu']}; font-size: 12px; }}
QLabel#plain {{ color: {T['fg']}; font-size: 13px; }}
QLabel#badge {{ color: #ffffff; background: {T['ac']}; border-radius: 8px; padding: 1px 7px;
  font-size: 10px; font-weight: 800; }}
QLineEdit#field, QPlainTextEdit#field {{ background: {T['card']}; color: {T['fg']};
  border: 1px solid {T['line']}; border-radius: 14px; padding: 8px 12px; font-size: 13px; }}
QLineEdit#field:focus, QPlainTextEdit#field:focus {{ border: 1px solid {T['fg']}; }}
QFrame#tile {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QFrame#tile[hot="true"] {{ border: 1px solid {T['ac']}; }}
QFrame#tile QLabel {{ background: transparent; }}
QLabel#tiletitle {{ color: {T['fg']}; font-size: 14px; font-weight: 800; }}
QLabel#hint {{ color: {T['mu']}; font-size: 12px; }}
QLabel#sample {{ color: {T['fg']}; background: {lens.rgba('fg', .06)}; border-radius: 12px;
  padding: 4px 10px; font-size: 12px; }}
QPushButton#pick {{ background: {T['card']}; color: {T['fg']}; border: 1px solid {T['line']};
  border-radius: 17px; min-height: 32px; padding: 0 12px; font-size: 12px; font-weight: 800; }}
QPushButton#pick:hover {{ border-color: {T['fg']}; }}
QPushButton#pick[faded="true"] {{ color: {T['mu']}; border-style: dashed; }}
QPushButton#pick:checked {{ background: {T['fg']}; color: {T['bg']}; border-color: {T['fg']}; }}
QPushButton#go, QPushButton#soft {{ min-height: 34px; border-radius: 17px; font-size: 13px;
  font-weight: 800; padding: 0 18px; }}
QPushButton#drop {{ background: transparent; color: {T['mu']}; border: 1px dashed {T['mu']};
  border-radius: 16px; min-height: 58px; font-size: 12px; font-weight: 700; }}
QPushButton#drop:hover {{ color: {T['fg']}; border-color: {T['fg']}; }}
QPushButton#mini {{ background: transparent; color: {T['mu']}; border: none; border-radius: 14px;
  min-height: 30px; padding: 0 10px; font-size: 12px; font-weight: 700; }}
QPushButton#mini:hover {{ color: {T['fg']}; background: {lens.rgba('fg', .07)}; }}
""")

    def open(self):
        self.restyle()
        self.setGeometry(self.host.page.stack.rect())
        self.show()
        self.raise_()
        self.setFocus()

    def fresh(self):
        """Пустое содержимое и подвал под новую сборку."""
        self.restyle()   # стиль заново при каждой сборке: не зависит от того, как лист открыли
        for layout in (self.top, self.foot):
            while layout.count():
                widget = layout.takeAt(0).widget()
                if widget:
                    widget.hide()
                    widget.deleteLater()
        self.body = QWidget()
        column = QVBoxLayout(self.body)
        column.setContentsMargins(0, 0, 4, 8)
        column.setSpacing(8)
        column.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.body)
        return column

    def dismiss(self):
        self.hide()
        self.closed()

    def closed(self):
        self.host.refresh()

    def eventFilter(self, watched, event):
        if watched is self.host.page.stack and event.type() == QEvent.Resize:
            self.setGeometry(watched.rect())
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.dismiss()
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        lens.backdrop(p, self.rect())
        p.end()


class StepBar(QWidget):
    """Шаги по горизонтали: стеклянная капсула, тёмный бегунок переезжает на нужный шаг."""
    picked = Signal(int)
    ICONS = ("voice", "eye", "text", "pack", "call")

    def __init__(self, current, reached):
        super().__init__()
        self.current, self.reached, self.hover = current, reached, -1
        self.spot = float(current)
        self.setFixedHeight(46)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.slide = QVariantAnimation(self, duration=420)
        curve = QEasingCurve(QEasingCurve.OutBack)
        curve.setOvershoot(1.1)
        self.slide.setEasingCurve(curve)
        self.slide.valueChanged.connect(self.moved)
        QTimer.singleShot(0, self.arrive)

    def arrive(self):
        """Бегунок приезжает к шагу, на который перешли, а не появляется на месте."""
        before = getattr(StepBar, "last", self.current)
        StepBar.last = self.current
        if before != self.current:
            self.spot = float(before)
            self.slide.setStartValue(float(before))
            self.slide.setEndValue(float(self.current))
            self.slide.start()

    def moved(self, value):
        self.spot = value
        self.update()

    def cell(self):
        return (self.width() - 8) / len(STEPS)

    def at(self, pos):
        index = int((pos.x() - 4) / max(1, self.cell()))
        return index if 0 <= index < len(STEPS) else -1

    def mouseMoveEvent(self, event):
        now = self.at(event.position())
        self.hover = now if 0 <= now <= self.reached else -1
        self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def mouseReleaseEvent(self, event):
        index = self.at(event.position())
        if 0 <= index <= self.reached:
            self.picked.emit(index)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        track = QRectF(self.rect()).adjusted(1, 3, -1, -3)
        half = track.height() / 2
        p.setPen(QPen(lens.tint("fg", .30 if lens.dark() else .20), 1))
        p.setBrush(QColor(255, 255, 255, 18 if lens.dark() else 105))
        p.drawRoundedRect(track, half, half)
        wide = self.cell()
        runner = QRectF(4 + wide * self.spot + 2, track.top() + 3, wide - 4, track.height() - 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 36))
        p.drawRoundedRect(runner.translated(0, 1.5), runner.height() / 2, runner.height() / 2)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(runner, runner.height() / 2, runner.height() / 2)
        p.setFont(font(12))
        metrics = QFontMetrics(font(12))
        for i, name in enumerate(STEPS):
            box = QRectF(4 + wide * i, track.top(), wide, track.height())
            cover = max(0.0, 1 - abs(self.spot - i))   # подпись темнеет/светлеет вместе с бегунком
            idle = QColor(T["fg"] if i <= self.reached else T["mu"])
            idle.setAlphaF(1.0 if i <= self.reached else .55)
            if i == self.hover:
                idle = QColor(T["fg"])
            over = QColor(T["bg"])
            ink = QColor.fromRgbF(*(a + (b - a) * cover for a, b in
                                    zip(idle.getRgbF()[:3], over.getRgbF()[:3])), idle.alphaF())
            full = 16 + 6 + metrics.horizontalAdvance(name)
            x = box.center().x() - full / 2
            lens.draw(p, self.ICONS[i], QPointF(x + 8, box.center().y()), 16, ink, 1.8)
            p.setPen(ink)
            p.drawText(QRectF(x + 22, box.top(), full, box.height()), Qt.AlignVCenter | Qt.AlignLeft, name)
        p.end()


class VoiceChip(QAbstractButton):
    """Голос: капсула с кружком ▶; выбранный тёмный, пока звучит образец — бегут столбики."""

    def __init__(self, name, on, slot):
        super().__init__()
        self.name = name
        self.setCheckable(True)
        QAbstractButton.setChecked(self, on)
        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Голос " + name + ", послушать")
        self.setFixedWidth(QFontMetrics(font(12)).horizontalAdvance(name) + 54)
        self.clicked.connect(lambda _=False: slot())
        self.hover = False
        self.tick = 0
        self.timer = QTimer(self, interval=60)
        self.timer.timeout.connect(self.bump)

    def bump(self):
        self.tick += 1
        self.update()

    def setChecked(self, on):
        super().setChecked(on)
        if on:
            self.tick = 0
            self.timer.start()
            QTimer.singleShot(2600, self.timer.stop)   # образец короткий
        else:
            self.timer.stop()
        self.update()

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        on = self.isChecked()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["fg"] if on or self.hover else T["line"]), 1))
        p.setBrush(QColor(T["fg"] if on else T["card"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink = QColor(T["bg"] if on else T["fg"])
        disc = QRectF(box.left() + 5, box.top() + 5, box.height() - 10, box.height() - 10)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"] if on else T["soft"]))
        p.drawEllipse(disc)
        if on and self.timer.isActive():
            for k in range(3):
                h = 4 + 7 * abs(math.sin(self.tick / 2.2 + k * 1.3))
                p.setBrush(QColor("#ffffff"))
                p.drawRoundedRect(QRectF(disc.center().x() - 5 + k * 4, disc.center().y() - h / 2, 2.4, h), 1.2, 1.2)
        else:
            lens.draw(p, "play", disc.center() + QPointF(.5, 0), 11, QColor("#ffffff" if on else T["fg"]), 1.4)
        p.setPen(ink)
        p.setFont(font(12))
        p.drawText(QRectF(disc.right() + 8, 0, box.width(), self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.name)
        p.end()


class WayCard(QAbstractButton):
    """Способ знакомства: стеклянная карточка со значком; главный — тёмный."""

    def __init__(self, icon, title, note, main, slot):
        super().__init__()
        self.icon, self.title, self.note, self.main = icon, title, note, main
        self.hover = 0.0
        self.setFixedHeight(84)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName(title + ". " + note)
        self.clicked.connect(lambda _=False: slot())
        self.glow = QVariantAnimation(self, duration=220)
        self.glow.valueChanged.connect(self.warm)

    def warm(self, value):
        self.hover = value
        self.update()

    def fade(self, end):
        self.glow.stop()
        self.glow.setStartValue(self.hover)
        self.glow.setEndValue(end)
        self.glow.start()

    def enterEvent(self, _):
        self.fade(1.0)

    def leaveEvent(self, _):
        self.fade(0.0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        lift = -2 * self.hover
        box = QRectF(self.rect()).adjusted(1, 3, -1, -3).translated(0, lift)
        if self.main:
            fill, ink, sub = QColor(T["fg"]), QColor(T["bg"]), QColor(T["bg"])
            sub.setAlphaF(.7)
        else:
            fill = QColor(255, 255, 255, 18 if lens.dark() else 150)
            ink, sub = QColor(T["fg"]), QColor(T["mu"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int(14 + 16 * self.hover)))
        p.drawRoundedRect(box.translated(0, 3), 22, 22)
        p.setPen(QPen(QColor(T["fg"]) if self.hover > .5 and not self.main else lens.tint("fg", .16), 1))
        p.setBrush(fill)
        p.drawRoundedRect(box, 22, 22)
        tile = QRectF(box.left() + 14, box.center().y() - 26, 52, 52)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if self.main else QColor(T["soft"]))
        p.drawRoundedRect(tile, 17, 17)
        lens.draw(p, self.icon, tile.center(), 24, QColor("#ffffff" if self.main else T["fg"]), 1.9)
        p.setPen(ink)
        p.setFont(font(15))
        p.drawText(QRectF(tile.right() + 14, box.top() + 14, box.width() - 160, 22),
                   Qt.AlignVCenter | Qt.AlignLeft, self.title)
        p.setPen(sub)
        p.setFont(font(12, False))
        p.drawText(QRectF(tile.right() + 14, box.top() + 38, box.width() - 170, 34),
                   Qt.AlignTop | Qt.TextWordWrap, self.note)
        pill = QRectF(box.right() - 98, box.center().y() - 18, 84, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if self.main else QColor(T["fg"] if self.hover > .5 else T["soft"]))
        p.drawRoundedRect(pill, 18, 18)
        p.setPen(QColor("#ffffff") if self.main else QColor(T["bg"] if self.hover > .5 else T["fg"]))
        p.setFont(font(12))
        p.drawText(pill.adjusted(0, 0, -12, 0), Qt.AlignCenter, "Начать")
        lens.draw(p, "arrowr", QPointF(pill.right() - 14, pill.center().y()), 11,
                  QColor("#ffffff") if self.main else QColor(T["bg"] if self.hover > .5 else T["fg"]), 1.8)
        p.end()


class Halo(QWidget):
    """Кольцо вокруг аватарки: на старте волна, пока рисуется — дуга хода и бегущая искра,
    готово — кольцо замыкается и разлетаются искры, ошибка — встряска."""
    PAD = 20

    def __init__(self, inner, side, tint, mode):
        super().__init__()
        self.inner, self.side, self.tint, self.mode = inner, side, QColor(tint or T["ac"]), mode
        self.setFixedSize(side + self.PAD * 2, side + self.PAD * 2)
        inner.setParent(self)
        inner.move(self.PAD, self.PAD)
        self.share = 0.0
        self.shown = 0.0
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)
        if mode != "idle":
            self.clock.start()

    def set_share(self, share):
        self.share = max(self.share, share)

    def step(self):
        age = time.monotonic() - self.born
        self.shown += (self.share - self.shown) * .12
        if self.mode == "fail":
            shake = math.sin(age * 46) * 7 * max(0.0, 1 - age / .5)
            self.inner.move(round(self.PAD + shake), self.PAD)
        if self.mode in ("done", "fail") and age > 1.5:
            self.inner.move(self.PAD, self.PAD)
            self.clock.stop()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        age = time.monotonic() - self.born
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.side / 2 + 8
        tint = QColor(T["bad"]) if self.mode == "fail" else self.tint
        if self.mode == "work":
            glow = QColor(tint)
            glow.setAlphaF(.10 + .06 * math.sin(age * 3))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, r + 5, r + 5)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(lens.tint("fg", .12), 3))
            p.drawEllipse(c, r, r)
            arc = QColor(tint)
            p.setPen(QPen(arc, 3.4, Qt.SolidLine, Qt.RoundCap))
            span = max(.04, self.shown) * 360
            p.drawArc(QRectF(c.x() - r, c.y() - r, r * 2, r * 2), 90 * 16, -int(span * 16))
            spark = age * 2.4
            p.setPen(Qt.NoPen)
            for k in range(7):   # хвост бегущей искры
                a = spark - k * .13
                dot = QColor(tint)
                dot.setAlphaF(.9 - k * .12)
                p.setBrush(dot)
                p.drawEllipse(QPointF(c.x() + math.cos(a) * (r + 9), c.y() + math.sin(a) * (r + 9)),
                              3.2 - k * .3, 3.2 - k * .3)
        if self.mode in ("work", "done", "fail"):   # волна от кромки: старт, финал, сбой
            for k in range(2 if self.mode != "work" else 1):
                t = (age - k * .22) / .9
                if 0 < t < 1:
                    ring = QColor(tint)
                    ring.setAlphaF((1 - t) * .55)
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(ring, 2.4))
                    grow = r + 3 + t * 15
                    p.drawEllipse(c, grow, grow)
        if self.mode == "done" and age < 1.2:
            t = age / 1.2
            ring = QColor(tint)
            ring.setAlphaF(max(0.0, 1 - t * 1.4))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(ring, 3.4))
            p.drawEllipse(c, r, r)
            for k in range(12):   # искры разлетаются от кромки
                a = k / 12 * math.tau + .3
                far = r + 4 + 20 * (1 - (1 - t) ** 3)
                dot = QColor(tint)
                dot.setAlphaF(max(0.0, 1 - t))
                p.setPen(Qt.NoPen)
                p.setBrush(dot)
                p.drawEllipse(QPointF(c.x() + math.cos(a) * far, c.y() + math.sin(a) * far),
                              3.4 * (1 - t) + .6, 3.4 * (1 - t) + .6)
        if self.mode == "fail" and age < .9:
            ring = QColor(tint)
            ring.setAlphaF(max(0.0, 1 - age / .9))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(ring, 3))
            p.drawEllipse(c, r, r)
        p.end()


class GitButton(QAbstractButton):
    """Тёмная кнопка «Из GitHub» рядом с зоной для файлов."""

    def __init__(self, slot, text="Из GitHub", icon="link"):
        super().__init__()
        self.text_, self.icon = text, icon
        self.setFixedSize(132 if icon == "link" else 120, 58)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Найти навыки на GitHub")
        self.hover = False
        self.clicked.connect(lambda _=False: slot())

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(0, 0 if not self.hover else -1, 0, -2 if not self.hover else -3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(box, 18, 18)
        ink = QColor(T["bg"])
        lens.draw(p, self.icon, QPointF(box.left() + 30, box.center().y()), 20, ink, 1.8)
        p.setPen(ink)
        p.setFont(font(13))
        p.drawText(box.adjusted(48, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text_)
        p.end()


def head(icon, title, note):
    """Заголовок раздела: плитка со значком, название и пояснение."""
    row = QHBoxLayout()
    row.setSpacing(12)
    row.addWidget(lens.Round(icon, "", None, 38, "glass"), 0, Qt.AlignTop)
    words_ = QVBoxLayout()
    words_.setSpacing(1)
    words_.addWidget(label(title, "tiletitle"))
    words_.addWidget(label(note, "hint", True))
    row.addLayout(words_, 1)
    return row


class Toggle(QAbstractButton):
    """Переключатель-пилюля с плавным бегунком."""

    def __init__(self, on, slot):
        super().__init__()
        self.setFixedSize(48, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.on = on
        self.share = 1.0 if on else 0.0
        self.setAccessibleName("Включён" if on else "Выключен")
        self.slide = QVariantAnimation(self, duration=200)
        self.slide.valueChanged.connect(self.move_to)
        self.clicked.connect(lambda _=False: self.flip(slot))

    def move_to(self, value):
        self.share = value
        self.update()

    def flip(self, slot):
        self.on = not self.on
        self.slide.stop()
        self.slide.setStartValue(self.share)
        self.slide.setEndValue(1.0 if self.on else 0.0)
        self.slide.start()
        QTimer.singleShot(190, slot)   # дать бегунку доехать до перерисовки экрана

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 3, -1, -3)
        off, on = QColor(T["soft"]), QColor(T["fg"])
        mix = QColor.fromRgbF(*(a + (b - a) * self.share for a, b in
                                zip(off.getRgbF()[:3], on.getRgbF()[:3])))
        p.setPen(Qt.NoPen)
        p.setBrush(mix)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        r = box.height() - 6
        x = box.left() + 3 + (box.width() - r - 6) * self.share
        p.setBrush(QColor(T["bg"]) if self.share > .5 else QColor("#ffffff"))
        p.drawEllipse(QRectF(x, box.top() + 3, r, r))
        p.end()


class Waves(voicedock.Dock):
    """Те же ползунки «Волна», что в «Созвоне», без панели голосов."""
    HIGH = 2 * voicedock.PACE + 8

    def __init__(self, item):
        super().__init__(None, ())
        self.setFixedHeight(self.HIGH)
        self.setAccessibleName("Эмоции и скорость")
        self.speed, self.mood = item["speed"], item["mood"]
        for name in self.at:
            self.at[name] = self.rest(name)

    def place(self):
        pass

    def dress(self):
        pass

    def cells(self):
        return {}

    def under(self, point):
        return None

    def track(self):
        pad = voicedock.PAD
        return QRectF(pad + 78, voicedock.PACE + 8, self.width() - pad * 2 - 78, 34)

    def keyPressEvent(self, event):
        step = {Qt.Key_Down: -.1, Qt.Key_Up: .1}.get(event.key())
        if step:
            return self.set_speed(self.speed + step)
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step:
            return self.set_mood(self.mood + step)
        event.ignore()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        lens.slab(p, self.rect(), 18)
        self.paint_sliders(p)
        p.end()


class Wizard(Panel):
    """Настройка персоны по шагам. У готовой персоны шаги работают как вкладки."""

    def __init__(self, host):
        super().__init__(host)
        self.key, self.step, self.new, self.reached = "", 0, False, 4
        self.note = self.canvas = None
        self.reveal = ""  # только что нарисованная: проявить её в кадре
        self.failed = False
        self.halo = None
        self.setAcceptDrops(True)

    @property
    def item(self):
        return self.host.book.find(self.key)

    def show_for(self, key, step=0, new=False):
        self.key, self.step, self.new = key, step, new
        self.reached = 0 if new else len(STEPS) - 1
        self.open()
        self.build()

    def put(self, name, value):
        """Всё сохраняется сразу."""
        item = self.item
        if item is None or item.get(name) == value:
            return
        item[name] = value
        self.host.book.save()
        if name == "name":
            self.title.setText(value or "Без имени")
        if item["id"] == self.host.book.active_id:
            self.host.apply()

    def go(self, step):
        if not self.item["name"].strip():
            self.put("name", "Новая персона")
        self.step = step
        self.reached = max(self.reached, step)
        self.build()

    def build(self):
        item = self.item
        if item is None:
            return self.hide()
        column = self.fresh()
        self.note = self.canvas = None
        self.title.setText(item["name"])
        bar = StepBar(self.step, self.reached)
        bar.picked.connect(self.go)
        self.top.addWidget(bar)
        (self.voice_step, self.avatar_step, self.goal_step, self.skills_step,
         self.meet_step)[self.step](column, item)
        column.addStretch()  # лишнюю высоту забирает низ, а не промежутки между блоками
        if not self.new:
            self.foot.addWidget(lens.capsule("Удалить персону", "mini",
                                       lambda: self.host.delete(self.key)))
        self.foot.addStretch()
        if self.step:
            self.foot.addWidget(lens.capsule("Назад", "soft", lambda: self.go(self.step - 1)))
        if self.step < len(STEPS) - 1:
            self.foot.addWidget(lens.capsule("Далее", "go", lambda: self.go(self.step + 1)))
        else:
            self.foot.addWidget(lens.capsule("Готово", "go", self.finish))

    def finish(self):
        self.new = False
        self.host.select(self.key)
        self.dismiss()

    def closed(self):
        self.host.art.cancel()
        self.host.stop_sample()
        item = self.item
        blank = persona.fresh()
        if self.new and item and all(item[k] == blank[k] for k in
                                     ("name", "goal", "rules", "voice", "skills", "avatar", "orb")):
            self.host.book.remove(item["id"])  # открыл и передумал: пустую не оставляем
        super().closed()

    # 1. имя и голос
    def voice_step(self, column, item):
        column.addWidget(label("ИМЯ ПЕРСОНЫ"))
        name = QLineEdit("" if self.new and item["name"] == "Новая персона" else item["name"])
        name.setObjectName("field")
        name.setPlaceholderText("Например: Маэстро")
        name.setMaxLength(32)
        name.textChanged.connect(lambda text: self.put("name", text.strip()))
        column.addWidget(name)
        column.addWidget(label("ЦВЕТ ОФОРМЛЕНИЯ"))
        self.tints = []
        swatches = []
        for hexa in TINTS:
            dot = Swatch(hexa, item.get("tint", "") == hexa, lambda h=hexa: self.tint(h))
            self.tints.append(dot)
            swatches.append(dot)
        column.addLayout(row_of(*swatches))
        self.voice_chips = {}
        for title, numbers in (("ЖЕНСКИЕ ГОЛОСА", (0, 1, 2, 3, 4)),
                               ("МУЖСКИЕ ГОЛОСА", (7, 5, 6, 8, 9))):
            column.addWidget(label(title))
            chips = [VoiceChip(voices.name(n), n == item["voice"], lambda n=n: self.voice(n))
                     for n in numbers]
            self.voice_chips.update(zip(numbers, chips))
            column.addLayout(row_of(*chips))
        column.addWidget(label("КАК ГОВОРИТ"))
        waves = Waves(item)
        waves.felt.connect(lambda mood: (self.put("mood", mood), self.host.sample(self.item, later=True)))
        waves.paced.connect(lambda speed: (self.put("speed", speed), self.host.sample(self.item, later=True)))
        column.addWidget(waves)

    def tint(self, hexa):
        for dot in self.tints:
            dot.setChecked(dot.hexa == hexa)
            dot.update()
        self.put("tint", hexa)
        self.host.refresh()

    def voice(self, number):
        for n, chip in self.voice_chips.items():
            chip.setChecked(n == number)
        self.put("voice", number)
        self.host.sample(self.item, number)

    # 2. аватарка
    def avatar_step(self, column, item):
        side_ = 120  # аватарка всегда в кружке, небольшая
        drawing = self.host.art.running and self.host.art_for[0] == item["id"]
        reveal, self.reveal = self.reveal, ""
        frame = QWidget()
        top = QHBoxLayout(frame)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(18)
        fail, self.failed = self.failed, False
        if drawing or reveal:  # та же «проявка», что у картинок в чате
            self.canvas = parts.Develop(side_, side_, "")  # ход виден строкой рядом
            self.canvas.corner = side_ // 2
            if drawing:
                self.canvas.progress(self.host.art.share)
                self.canvas.start()
            else:
                self.canvas.finish(QImage(reveal))
            inner, mode = self.canvas, "work" if drawing else "done"
        else:
            inner, mode = Portrait(item, side_), "fail" if fail else "idle"
        self.halo = Halo(inner, side_, item.get("tint", ""), mode)
        if drawing:
            self.halo.set_share(self.host.art.share)
        top.addWidget(self.halo, 0, Qt.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(8)
        side.setContentsMargins(0, 0, 0, 0)
        side.addWidget(label("КОГО НАРИСОВАТЬ"))
        wish = QLineEdit(item["prompt"])
        wish.setObjectName("field")
        wish.setPlaceholderText("Пианистка в очках, тёмные волосы")
        wish.setMaxLength(200)
        wish.textChanged.connect(lambda text: self.put("prompt", text))
        wish.returnPressed.connect(self.draw)
        side.addWidget(wish)
        row = row_of(lens.capsule("Остановить" if drawing else "Нарисовать", "go",
                            self.host.art.cancel if drawing else self.draw))
        if item["avatar"] and not drawing:
            row.insertWidget(1, lens.capsule("Вернуть силуэт", "mini", self.silhouette))
        side.addLayout(row)
        self.note = label("Рисую…" if drawing else "Можно пропустить: останется силуэт по голосу.",
                          "muted", True)
        side.addWidget(self.note)
        side.addStretch()
        top.addLayout(side, 1)
        frame.setFixedHeight(max(side_ + Halo.PAD * 2, side.sizeHint().height()))  # без дыры под подписями
        column.addWidget(frame)
        column.addSpacing(6)
        column.addWidget(label("МОДЕЛЬ, КОТОРАЯ РИСУЕТ"))
        column.addWidget(self.art_models(item))
        column.addSpacing(6)
        column.addWidget(label("АНИМАЦИЯ В ЦЕНТРЕ ЧАТА"))
        self.orb_pills = lens.Pills(orbs.KINDS, item["orb"], icons=False, frost=True)
        self.orb_pills.picked.connect(self.orb)
        column.addWidget(self.orb_pills, 0, Qt.AlignLeft)
        column.addWidget(Swarm(kind=lambda: item["orb"], zoom=1.0), 0, Qt.AlignHCenter)

    def art_models(self, item):
        """Какой моделью рисуется аватарка: скачанные выбираются, остальные ведут в загрузку."""
        page = self.host.page
        ready = dict(page.ready("image"))
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        now = item.get("art") if item.get("art") in ready else \
            (page.picked.get("image") if page.picked.get("image") in ready else next(iter(ready), ""))
        self.model_chips = {}
        for i, model in enumerate(media.KINDS["image"]):
            key = model["key"]
            have = key in ready
            chip = pick(model["name"] if have else model["name"] + " · скачать", have and key == now,
                        (lambda key=key: self.art(key)) if have else self.get_model)
            chip.setEnabled(True)
            chip.setProperty("faded", not have)
            self.model_chips[key] = chip
            grid.addWidget(chip, i // 2, i % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        return box

    def art(self, key):
        for other, chip in self.model_chips.items():
            chip.setChecked(other == key)
        self.put("art", key)

    def orb(self, key):
        self.orb_pills.select(key)
        self.put("orb", key)

    def silhouette(self):
        self.host.forget_avatar(self.item)
        self.build()

    def draw(self):
        problem = self.host.draw(self.item)
        if problem == "model":
            self.note.setText("Сначала нужна модель картинок.")
            self.foot.insertWidget(0, lens.capsule("Скачать модель", "soft", self.get_model))
        elif problem:
            self.note.setText(problem)
        else:
            self.build()

    def get_model(self):
        self.dismiss()
        self.host.page.open_models("image")

    # 3. цель и правила
    RULES = ("Коротко", "Без воды", "С юмором", "На «ты»", "Спрашивать, если неясно",
             "Не выдумывать факты")

    def goal_step(self, column, item):
        column.addLayout(head("auto", "Цель", "Зачем эта персона: одна-две фразы."))
        goal = QPlainTextEdit(item["goal"])
        goal.setObjectName("field")
        goal.setPlaceholderText("Например: помогать мне делать радиоролики")
        goal.setFixedHeight(84)
        goal.setTabChangesFocus(True)
        goal.textChanged.connect(lambda: self.put("goal", goal.toPlainText()[:4000]))
        column.addWidget(goal)
        column.addSpacing(8)
        column.addLayout(head("text", "Правила общения",
                              "Как отвечать и чего не делать. Знакомство допишет сюда само."))
        rules = QPlainTextEdit(item["rules"])
        rules.setObjectName("field")
        rules.setPlaceholderText("Нажми на заготовку ниже или напиши своё")
        rules.setFixedHeight(190)
        rules.setTabChangesFocus(True)
        rules.textChanged.connect(lambda: self.put("rules", rules.toPlainText()[:4000]))
        column.addWidget(rules)
        from PySide6.QtWidgets import QGridLayout
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, text in enumerate(self.RULES):
            grid.addWidget(pick("+ " + text, False, lambda t=text: self.rule(rules, t)), i // 3, i % 3)
        column.addLayout(grid)

    def rule(self, area, text):
        """Заготовка правила дописывается новой строкой."""
        now = area.toPlainText().rstrip()
        if text.lower() in now.lower():
            return
        area.setPlainText((now + "\n" if now else "") + "· " + text)
        area.moveCursor(area.textCursor().MoveOperation.End)

    # 4. навыки и то, что помнит
    def skills_step(self, column, item):
        column.addLayout(head("pack", "Навыки", "Текстовые инструкции: что персона умеет и как это делает."))
        for skill in item["skills"]:
            toggle = Toggle(skill["on"], lambda s=skill: self.toggle_skill(s))
            kb = max(1, skill.get("size", 0) // 1024)
            note = skill.get("src") or f"Свой файл · {kb} КБ"
            edit = [lens.Round("pencil", "Править навык", lambda s=skill: self.write(s["name"]), 30)] \
                if skill.get("own") else []
            column.addWidget(tile("file", skill["name"], note, toggle, *edit,
                                  lens.Round("close", "Убрать навык",
                                             lambda s=skill: self.drop_skill(s), 30),
                                  hot=skill["on"]))
        if not item["skills"]:
            column.addWidget(tile("file", "Пока без навыков",
                                  "Прикрепи свой файл или найди готовые на GitHub: например «маркетолог»."))
        drop = QHBoxLayout()
        drop.setSpacing(10)
        attach = button("Прикрепить файл · .md или .txt\nМожно перетащить сюда", "drop", self.browse)
        attach.setMinimumWidth(0)
        attach.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        drop.addWidget(attach, 1)
        drop.addWidget(GitButton(self.git))
        drop.addWidget(GitButton(self.write, "Написать", "pencil"))
        column.addLayout(drop)
        column.addSpacing(8)
        column.addLayout(head("think", "Помнит только эта персона", "Факты, которые она запомнила о тебе."))
        if not item["facts"]:
            column.addWidget(tile("", "Пока пусто",
                                  "Напиши в чате «запомни…», когда она выбрана."))
        for fact in item["facts"]:
            column.addWidget(tile("", fact["text"], "",
                                  lens.Round("close", "Забыть", lambda f=fact: self.drop_fact(f), 30)))

    def write(self, old=""):
        from .gitsheet import WriteSheet
        if getattr(self, "writes", None) is None:
            self.writes = WriteSheet(self.host, self)
        self.writes.show_for(old if isinstance(old, str) else "")

    def git(self):
        from .gitsheet import GitSheet
        if getattr(self, "gits", None) is None:
            self.gits = GitSheet(self.host, self)
        self.gits.show_for()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Файлы навыков", "",
                                                "Навыки (*.md *.txt)")
        self.take_skills(paths)

    def take_skills(self, paths):
        problem = ""
        for path in paths:
            try:
                self.host.book.attach(self.item, path)
            except (OSError, ValueError) as error:
                problem = f"{os.path.basename(path)}: {error}"
        self.build()
        if problem:
            self.host.page.box.say(problem)

    def toggle_skill(self, skill):
        skill["on"] = not skill["on"]
        self.host.book.save()
        self.build()

    def drop_skill(self, skill):
        self.host.book.detach(self.item, skill["name"])
        self.build()

    def drop_fact(self, fact):
        self.item["facts"].remove(fact)
        self.host.book.save()
        self.build()

    def dragEnterEvent(self, event):
        if self.step == 3 and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.take_skills([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])
        event.acceptProposedAction()

    # 5. знакомство
    def meet_step(self, column, item):
        column.addWidget(label("Познакомимся заново?" if item["met"] else "Познакомимся?", "title"))
        column.addWidget(label("Персона задаст 30 вопросов — открытых и закрытых, потом подведёт "
                               "итог и допишет его в свои правила. Можно сказать «пропусти», "
                               "«назад» или «хватит».", "plain", True))
        column.addSpacing(6)
        for way, icon, title, note in (
                ("call", "call", "Созвоном", "Проще всего: вопросы голосом, отвечаешь вслух."),
                ("voice", "mic", "Голосовыми", "Вопрос в чате, ответ наговариваешь в микрофон."),
                ("text", "text", "Текстом", "Обычная переписка.")):
            column.addWidget(WayCard(icon, title, note, way == "call",
                                     lambda way=way: self.meet(way)))

    def meet(self, way):
        self.new = False
        self.host.select(self.key)
        self.dismiss()
        self.host.meet(way)


TINTS = ("", "#5b7cff", "#14b88a", "#a06bff", "#e5484d", "#f5a524", "#e255a1", "#1d1b18")


class Swatch(QAbstractButton):
    """Кружок цвета оформления; пустой — цвет LOVI по умолчанию."""

    def __init__(self, hexa, on, slot):
        super().__init__()
        self.hexa = hexa
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Цвет " + (hexa or "по умолчанию"))
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.hexa or T["ac"]))
        p.drawEllipse(QRectF(5, 5, 24, 24))
        if not self.hexa:
            p.setPen(QPen(QColor("#ffffff"), 2))
            p.drawLine(11, 23, 23, 11)
        if self.isChecked():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(self.hexa or T["ac"]), 2))
            p.drawEllipse(QRectF(1.5, 1.5, 31, 31))
        p.end()


class SkillsPanel(Panel):
    """«Навыки»: свои файлы персоны и поиск готовых навыков на GitHub."""
    got = Signal(object, str)
    saved = Signal(str, str)
    tab = "mine"
    query, status, results, busy = "", "", [], False

    def __init__(self, host):
        super().__init__(host)
        self.got.connect(self.on_found)
        self.saved.connect(self.on_saved)

    def build(self):
        column = self.fresh()
        self.title.setText("Навыки")
        column.addLayout(row_of(*(pick(name, self.tab == key, lambda key=key: self.show_tab(key))
                                  for key, name in (("mine", "Мои"), ("web", "Найти на GitHub")))))
        item = self.host.book.active
        if not item:
            column.addWidget(tile("file", "Сначала выбери персону",
                                  "Навыки живут внутри персоны: у каждой свой набор."))
        elif self.tab == "mine":
            self.mine(column, item)
        else:
            self.web(column, item)
        if self.status:
            column.addWidget(label(self.status, "hint", True))
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Готово", "go", self.dismiss))

    def show_tab(self, key):
        self.tab = key
        self.build()

    def mine(self, column, item):
        column.addWidget(label(f"НАВЫКИ ПЕРСОНЫ «{item['name']}»".upper()))
        for skill in item["skills"]:
            row = QHBoxLayout()
            row.addWidget(label(skill["name"], "plain"), 1)
            row.addWidget(pick("Включён" if skill["on"] else "Выключен", skill["on"],
                               lambda s=skill: self.flip(s)))
            row.addWidget(lens.Round("close", "Убрать", lambda s=skill: self.drop(s), 30))
            column.addLayout(row)
        if not item["skills"]:
            column.addWidget(tile("file", "Пока пусто",
                                  "Навык — текстовый файл (.md или .txt) с правилами для модели. "
                                  "Добавь свой или найди готовый на GitHub."))
        column.addLayout(row_of(lens.capsule("Добавить файл", "soft", self.add_file),
                                lens.capsule("Найти на GitHub", "go", lambda: self.show_tab("web"))))

    def flip(self, skill):
        skill["on"] = not skill["on"]
        self.host.book.save()
        self.build()

    def drop(self, skill):
        self.host.book.detach(self.host.book.active, skill["name"])
        self.build()

    def add_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Навыки", "", "Навыки (*.md *.txt)")
        for path in paths:
            try:
                self.host.book.attach(self.host.book.active, path)
            except (ValueError, OSError) as problem:
                self.status = str(problem)
        self.build()

    def web(self, column, item):
        field = QLineEdit(self.query)
        field.setObjectName("field")
        field.setPlaceholderText("Что нужно: pdf, дизайн, код, перевод…")
        field.textChanged.connect(lambda text: setattr(self, "query", text))
        field.returnPressed.connect(self.search)
        column.addLayout(row_of(field, lens.capsule("Найти", "go", self.search), stretch=False))
        column.addWidget(label("Навык — это текстовая инструкция для модели, код из репозитория не "
                               "запускается. Выше в списке самые популярные; смотри на лицензию.",
                               "hint", True))
        for r in self.results:
            column.addWidget(tile("link", f"{r['full']} · звёзд: {r['stars']:,}".replace(",", " "),
                                  f"{r['about'][:140]}\nЛицензия: {r['license']}",
                                  lens.capsule("Добавить", "soft", lambda r=r: self.get(r))))

    def search(self):
        if self.busy:
            return
        self.busy, self.status = True, "Ищу на GitHub…"
        self.build()
        import threading
        from . import github

        def work():
            try:
                self.got.emit(github.search(self.query), "")
            except Exception as problem:
                self.got.emit(None, f"Не получилось достучаться до GitHub: {problem}")

        threading.Thread(target=work, daemon=True).start()

    def on_found(self, results, error):
        self.busy = False
        if results is not None:
            self.results = results
        self.status = error or ("" if results else "Ничего не нашёл: попробуй другие слова.")
        self.build()

    def get(self, r):
        self.status = f"Скачиваю навык из {r['full']}…"
        self.build()
        import tempfile
        import threading
        from . import github

        def work():
            try:
                name, data = github.skill_file(r["full"], r["branch"])
                folder = tempfile.mkdtemp(prefix="lovi-skill-")
                path = os.path.join(folder, name)
                with open(path, "wb") as file:
                    file.write(data)
                self.saved.emit(path, "")
            except Exception as problem:
                self.saved.emit("", f"Навык не скачался: {problem}")

        threading.Thread(target=work, daemon=True).start()

    def on_saved(self, path, error):
        if path:
            try:
                self.host.book.attach(self.host.book.active, path)
                error = f"Добавил «{os.path.basename(path)}» персоне «{self.host.book.active['name']}»."
            except (ValueError, OSError) as problem:
                error = str(problem)
        self.status = error
        self.build()


class MemoryPanel(Panel):
    tab = "about"  # или "meet", "import", "commands"
    flash = ""

    def build(self):
        memory = self.host.memory
        column = self.fresh()
        self.title.setText("Память")
        column.addLayout(row_of(*(pick(name, self.tab == key, lambda key=key: self.show_tab(key))
                                  for key, name in (("about", "Обо мне"),
                                                    ("meet", "Познакомиться"),
                                                    ("import", "Импортировать"),
                                                    ("commands", "Команды")))))
        if self.tab == "commands":
            return self.commands(column)
        if self.tab == "meet":
            return self.meeting(column)
        if self.tab == "import":
            return self.importing(column)
        if self.flash:
            column.addWidget(label(self.flash, "plain", True))
            self.flash = ""
        column.addWidget(tile("text", "Что LOVI AI знает о тебе",
                              "Хранится только на этом компьютере. Прямые фразы о себе запоминаются сами: "
                              "«меня зовут…», «я люблю…», «у меня есть…», а ещё по слову «запомни»."))
        column.addWidget(tile("auto", "Пополнять из разговоров", "Ловить такие фразы по ходу чата",
                              pick("Включено" if memory.auto else "Выключено", memory.auto,
                                   lambda: (self.toggle(), self.build()))))
        column.addWidget(tile("think", "Модель сама выделяет факты",
                              "После ответа модель дочитывает сообщение и сохраняет важное. Дольше, но полнее",
                              pick("Включено" if memory.smart else "Выключено", memory.smart,
                                   lambda: (self.toggle_smart(), self.build()))))
        for category, items in memory.grouped():
            if not items:
                continue
            column.addWidget(label(category.upper()))
            for entry in items:
                field = QLineEdit(entry["text"])
                field.setObjectName("field")
                field.setCursorPosition(0)
                field.editingFinished.connect(
                    lambda field=field, key=entry["id"]: self.edit(key, field.text()))
                row = QHBoxLayout()
                row.addWidget(field, 1)
                if entry.get("new"):
                    row.addWidget(label("новое", "badge"), 0, Qt.AlignVCenter)
                row.addWidget(lens.Round("close", "Забыть", lambda k=entry["id"]: self.forget(k), 30))
                column.addLayout(row)
        if not memory.items:
            column.addSpacing(6)
            column.addWidget(tile("plus", "Пока я о тебе ничего не знаю",
                                  "Скажи это в любом чате, и я запомню:"))
            for phrase in ("«Запомни, что я пианист»", "«Меня зовут Влад, я живу в Павлодаре»",
                           "«Я не люблю длинные ответы»"):
                column.addWidget(label(phrase, "sample"), 0, Qt.AlignLeft)
            column.addSpacing(4)
            column.addLayout(row_of(lens.capsule("Познакомиться", "go", lambda: self.show_tab("meet")),
                                    lens.capsule("Импортировать из другой нейросети", "soft",
                                                 lambda: self.show_tab("import"))))
        if memory.items:
            self.foot.addWidget(lens.capsule("Стереть всё", "mini", self.wipe))
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Готово", "go", self.dismiss))

    def show_tab(self, key):
        self.tab = key
        self.build()

    def meeting(self, column):
        """Познакомиться: вопросы про самого человека (не про персону), три способа."""
        column.addWidget(label("Познакомимся?", "title"))
        column.addWidget(label("Несколько живых вопросов о тебе, без анкеты и допроса: чем живёшь, "
                               "что любишь, что бесит. Из ответов получится память, и обычный чат "
                               "станет дружелюднее. Можно «пропусти», «назад» или «хватит».",
                               "hint", True))
        column.addWidget(label("КАК ЗНАКОМИТЬСЯ"))
        for way, icon, title, note in (
                ("call", "call", "Созвоном", "Проще всего: вопросы голосом, отвечаешь вслух."),
                ("voice", "mic", "Голосовыми", "Вопрос в чате, ответ наговариваешь в микрофон."),
                ("text", "text", "Текстом", "Обычная переписка.")):
            start = lens.capsule("Начать", "go" if way == "call" else "soft",
                                 lambda way=way: self.start_meeting(way))
            column.addWidget(tile(icon, title, note, start, hot=way == "call"))
        column.addWidget(label("Персону для задач настраивают отдельно, в её собственном "
                               "знакомстве: там спрашивают про работу, навыки и поведение.",
                               "hint", True))
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Готово", "go", self.dismiss))

    def start_meeting(self, way):
        self.dismiss()
        self.host.meet(way, me=True)

    def importing(self, column):
        """Импортировать: запрос для другой нейросети и поле для её ответа."""
        column.addWidget(label("Перенеси память из другой нейросети", "title"))
        column.addWidget(label("1. Скопируй запрос и отправь его там, где тебя уже знают: "
                               "ChatGPT, Gemini, Claude или другой.\n2. Скопируй её ответ целиком "
                               "и вставь ниже.\n3. Нажми «Добавить в память». Повторы и пароли "
                               "пропускаются, а всё добавленное можно поправить на вкладке "
                               "«Обо мне».", "plain", True))
        ask = QPlainTextEdit(memport.PROMPT)
        ask.setObjectName("field")
        ask.setReadOnly(True)
        ask.setFixedHeight(120)
        ask.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(ask)
        self.copied = label("", "muted", True)
        row = QHBoxLayout()
        row.addWidget(lens.capsule("Скопировать запрос", "soft", self.copy_prompt))
        row.addWidget(self.copied, 1)
        column.addLayout(row)
        column.addWidget(label("ОТВЕТ ДРУГОЙ НЕЙРОСЕТИ"))
        self.reply_box = QPlainTextEdit()
        self.reply_box.setObjectName("field")
        self.reply_box.setPlaceholderText("Вставь сюда ответ (Ctrl+V)")
        self.reply_box.setFixedHeight(150)
        self.reply_box.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(self.reply_box)
        self.imported = label("", "muted", True)
        column.addWidget(self.imported)
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Добавить в память", "go", self.take_import))

    def copy_prompt(self):
        QApplication.clipboard().setText(memport.PROMPT)
        self.copied.setText("Скопировано")

    def take_import(self):
        text = self.reply_box.toPlainText()
        if not memport.parse(text):
            return self.imported.setText("Не нашёл в ответе ни одного факта. Вставь ответ "
                                         "нейросети целиком.")
        added, skipped = memport.apply(self.host.memory, text)
        self.flash = f"Добавил {added}" + (f", пропустил {skipped} (повторы и личные данные)"
                                            if skipped else "") + "."
        self.tab = "about"
        self.build()

    def commands(self, column):
        """Команды, что набираются через «/»: свои правятся здесь, встроенные — для справки."""
        column.addWidget(label("Набери «/» в поле ввода — и выбери из списка.", "muted", True))
        column.addWidget(label("СВОИ"))
        for name, text in slash.mine():
            field = QLineEdit(" ".join(text.split()))
            field.setObjectName("field")
            field.setCursorPosition(0)
            field.editingFinished.connect(
                lambda field=field, name=name: self.reword(name, field))
            row = QHBoxLayout()
            row.addWidget(label("/" + name, "plain"))
            row.addWidget(field, 1)
            row.addWidget(lens.Round("close", "Убрать команду",
                                     lambda name=name: self.uncommand(name), 30))
            column.addLayout(row)
        self.new_name, self.new_text = QLineEdit(), QLineEdit()
        for field, hint in ((self.new_name, "имя"), (self.new_text, "Что подставлять в поле")):
            field.setObjectName("field")
            field.setPlaceholderText(hint)
            field.returnPressed.connect(self.command)
        self.new_name.setFixedWidth(130)
        self.new_name.setMaxLength(25)
        row = QHBoxLayout()
        row.addWidget(self.new_name)
        row.addWidget(self.new_text, 1)
        row.addWidget(lens.Round("plus", "Добавить команду", self.command, 30))
        column.addLayout(row)
        self.wrong = label("", "muted", True)
        column.addWidget(self.wrong)
        column.addWidget(label("ВСТРОЕННЫЕ"))
        for name, text in slash.BUILT:
            row = QHBoxLayout()
            name_ = label("/" + name, "plain")
            name_.setFixedWidth(130)
            row.addWidget(name_)
            row.addWidget(label(" ".join(text.split()), "muted", True), 1)
            column.addLayout(row)
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Готово", "go", self.dismiss))

    def command(self):
        try:
            slash.save(self.new_name.text(), self.new_text.text())
        except (OSError, ValueError) as error:
            return self.wrong.setText(f"Не сохранил: {error}.")
        QTimer.singleShot(0, self, self.build)  # поле, из которого пришли, ещё живо

    def reword(self, name, field):
        old = dict(slash.mine()).get(name)
        if old is not None and field.isModified() and field.text().strip():
            slash.save(name, field.text() + ("\n" if old.endswith("\n") else ""))

    def uncommand(self, name):
        slash.remove(name)
        self.build()

    def toggle(self):
        self.host.memory.auto = not self.host.memory.auto
        self.host.memory.save()

    def toggle_smart(self):
        self.host.memory.smart = not self.host.memory.smart
        self.host.memory.save()

    def edit(self, key, text):
        entry = next((i for i in self.host.memory.items if i["id"] == key), None)
        if entry and entry["text"] != text.strip():
            self.host.memory.edit(key, text)

    def forget(self, key):
        self.host.memory.forget(key)
        self.build()

    def wipe(self):
        def go():
            self.host.memory.forget()
            self.build()
        sure.Ask(self.window(), "Стереть память?", "LOVI AI забудет всё, что знает о тебе.",
                "Стереть", "Оставить", go)

    def closed(self):
        for entry in self.host.memory.items:
            entry["new"] = False
        self.host.memory.save()
        super().closed()


class SummaryPanel(Panel):
    """Итог знакомства: можно поправить и только потом вставить в правила."""

    def __init__(self, host):
        super().__init__(host)
        self.key, self.area = "", None

    def build(self, key, text=None):
        self.key = key
        column = self.fresh()
        self.title.setText("Итог знакомства")
        self.area = None
        if text is None:
            column.addWidget(label("Подвожу итог…", "plain"))
            self.foot.addStretch()
            return
        column.addWidget(label("Проверь и поправь: это уйдёт в правила персоны.", "muted", True))
        self.area = QPlainTextEdit(text)
        self.area.setObjectName("field")
        self.area.setMinimumHeight(300)
        column.addWidget(self.area)
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Вставить в правила", "go", self.accept))

    def accept(self):
        item = self.host.book.find(self.key)
        if item:
            item["rules"] = "\n\n".join(t for t in (item["rules"].strip(),
                                                    self.area.toPlainText().strip()) if t)[:4000]
            item["met"] = True
            self.host.book.save()
        self.area = None
        self.hide()
        self.host.refresh()

    def closed(self):
        self.host.summing.cancel()
        super().closed()


# --- всё вместе -------------------------------------------------------------------------
class _Sample(QObject):
    ready = Signal(int, str)


class Host(QObject):
    """Связывает персоны и память со страницей LOVI AI."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.book, self.memory = persona.Book(), persona.Memory()
        self.meeting = None  # persona.Interview, пока идёт знакомство
        self.meeting_chat = ""
        self.art, self.summing = Work(self), Work(self)
        self.noting = Work(self)  # «умная» память читает сообщение после ответа
        self.noting.finished.connect(self.noted)
        self.noted_from = ""
        self.art.progress.connect(self.drawing)
        self.art.finished.connect(self.drawn)
        self.art_for = ("", "")
        self.summing.finished.connect(self.summed)
        self.wizard = self.recall = self.summary = None
        self.roster = self.badge = self.hero = self.bar = self.notice = None

    # --- образец голоса в мастере ---
    def sample(self, item, number=None, later=False):
        """Сказать приветствие выбранным голосом с настроением и темпом персоны."""
        if item is None:
            return
        if later:   # ползунки двигаются часто: говорим, когда отпустили
            timer = getattr(self, "sample_timer", None)
            if timer is None:
                timer = self.sample_timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(lambda: self.sample(self.sample_item))
            self.sample_item = item
            return timer.start(550)
        from . import aloud
        from .voicer import Voicer
        page = self.page
        key = aloud.voice_key(page)
        if key != "supertonic":
            if not key:   # голоса LOVI ещё не скачаны
                page.ask_voice(lambda: self.sample(item, number), only=("supertonic",))
            return
        number = item["voice"] if number is None else number
        self.stop_sample()
        turn = self.sample_turn = getattr(self, "sample_turn", 0) + 1
        mood = item.get("mood", voices.MOOD)
        who = item.get("name") if item.get("name") not in ("", "Новая персона") else None
        text = voices.tone(voices.pronounce(voices.hello(number, mood, who)), mood)
        voicer = self.sample_voicer = Voicer(page.models.place(key), number, item.get("speed", 1.0))
        if not hasattr(self, "sample_bridge"):
            self.sample_bridge = _Sample(self)
            self.sample_bridge.ready.connect(self.play_sample)

        def job():
            try:
                self.sample_bridge.ready.emit(turn, voicer.say(text))
            except Exception as error:
                self.sample_bridge.ready.emit(turn, "!" + str(error))

        import threading
        threading.Thread(target=job, daemon=True).start()

    def play_sample(self, turn, path):
        if turn != getattr(self, "sample_turn", 0):
            return
        if path.startswith("!"):
            return self.page.status_line.setText("Голос не получился: " + path[1:90])
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        if getattr(self, "sample_player", None) is None:
            self.sample_player, self.sample_out = QMediaPlayer(self), QAudioOutput(self)
            self.sample_player.setAudioOutput(self.sample_out)
        self.sample_player.setSource(QUrl.fromLocalFile(path))
        self.sample_player.play()

    def stop_sample(self):
        self.sample_turn = getattr(self, "sample_turn", 0) + 1
        if getattr(self, "sample_player", None) is not None:
            self.sample_player.stop()
        voicer, self.sample_voicer = getattr(self, "sample_voicer", None), None
        if voicer:
            voicer.close()

    def build(self):
        """Вызывается, когда поле ввода и боковая панель уже собраны."""
        page = self.page
        self.roster = Roster(self)
        page.drawer.layout().insertWidget(0, self.roster)
        self.badge = Badge(page.stack, self)
        self.badge.hide()
        main = page.center.layout()
        self.hero = Hero(self)
        main.insertWidget(0, self.hero)
        self.hero.hide()
        self.bar = MeetBar(self)
        main.insertWidget(main.indexOf(page.dock), self.bar, 0, Qt.AlignHCenter)
        self.bar.hide()
        self.notice = Notice(page.stack)
        self.apply(sync=False)

    # --- выбор персоны ---
    def apply(self, sync=True):
        """Голос, настроение и темп — от выбранной персоны, без неё — из настроек."""
        page, item = self.page, self.book.active
        if item:
            page.voice_no, page.emotion, page.speech = item["voice"], item["mood"], item["speed"]
        else:
            settings = page.box.host.settings
            try:
                page.voice_no = max(0, int(settings.get("llm_voice_no", 0) or 0))
                page.emotion = min(len(voices.MOODS) - 1,
                                   max(0, int(settings.get("llm_emotion", voices.MOOD))))
                page.speech = min(1.5, max(.5, float(settings.get("llm_speech", 1.0))))
            except (TypeError, ValueError):
                page.voice_no, page.emotion, page.speech = 0, voices.MOOD, 1.0
        if sync:
            page.sync()

    def keep(self, name, value):
        """Поменяли голос при выбранной персоне — меняется у неё, общие настройки целы."""
        item = self.book.active
        if not item:
            return False
        item[name] = value
        self.book.save()
        return True

    def select(self, key):
        if self.page.reply.running:
            return self.page.box.say("Дождись ответа или нажми «Стоп»")
        if self.meeting and self.meeting.key != key:
            self.meeting = None
        self.book.select(key)
        self.apply()

    def create(self):
        item = self.book.add()
        if item:
            self.roster.fill()
            self.edit(item["id"], new=True)

    def edit(self, key, step=0, new=False):
        if not self.book.find(key):
            return
        if self.wizard is None:
            self.wizard = Wizard(self)
        self.page.panel.hide()
        self.wizard.show_for(key, step, new)
        self.refresh()

    def delete(self, key):
        item = self.book.find(key)
        if item:
            sure.Ask(self.page.window(), f"Удалить «{item['name']}»?",
                    "Вместе с навыками и всем, что она помнит. Вернуть не получится.",
                    "Удалить", "Оставить", lambda: self.remove(key))

    def remove(self, key):
        if self.meeting and self.meeting.key == key:
            self.meeting = None
        self.book.remove(key)
        if self.wizard and self.wizard.key == key:
            self.wizard.hide()
        self.apply()

    def show_skills(self):
        if getattr(self, "skills_panel", None) is None:
            self.skills_panel = SkillsPanel(self)
        self.skills_panel.open()
        self.skills_panel.build()

    def show_memory(self):
        if self.recall is None:
            self.recall = MemoryPanel(self)
        self.recall.open()
        self.recall.build()

    def refresh(self):
        if self.roster is None:
            return
        item = self.book.active
        listening = self.page.ears.listening
        meeting = self.meeting is not None and self.meeting_chat == self.page.chat["id"]
        self.roster.fill()
        swarm.TINT = (item or {}).get("tint", "")
        self.badge.setVisible(item is not None and not listening)
        self.badge.fit()
        self.hero.setVisible(bool(item and not item["met"] and not meeting and not listening))
        if meeting:
            self.bar.show_step(self.meeting.step)
        self.bar.setVisible(meeting)

    # --- что получает модель ---
    def orb(self):
        item = self.book.active
        return item["orb"] if item else "swarm"

    def instructions(self):
        return persona.instructions(self.book, self.memory)

    # --- сообщения человека ---
    def take(self, said):
        """True — сообщение обработано здесь, модель не нужна."""
        if not said:
            return False
        if self.meeting and self.meeting_chat == self.page.chat["id"]:
            self.page.input.clear()
            self.answer(said)
            return True
        wish = persona.asked_to_remember(said)
        if wish:
            self.remember(said, wish)
            return True
        self.learn(said)
        return False

    def learn(self, said):
        found = persona.learn(self.memory, said)
        if found:
            keys = [i["id"] for i in found]

            def undo():
                for key in keys:
                    self.memory.forget(key)
                self.refresh()

            self.tell("Запомнил: " + "; ".join(i["text"] for i in found), undo)
            self.refresh()

    def reflect(self, said):
        """Ответ готов: пока модель свободна, пусть выделит факты о человеке."""
        memory, server = self.memory, self.page.server
        if not (memory.auto and memory.smart and server.alive and persona.worth_reading(said)) \
                or self.noting.running:
            return
        self.noted_from = said
        ask = [{"role": "system", "content": persona.EXTRACT}, {"role": "user", "content": said}]

        def job(_progress, cancelled):
            return server.chat(ask, False, lambda *_: None, cancelled, temperature=.1)[0]

        self.noting.start(job)

    def noted(self, answer, error, stopped):
        if error or stopped or not answer or not self.memory.auto:
            return
        found = persona.extracted(self.memory, self.noted_from, answer)
        if found:
            keys = [i["id"] for i in found]

            def undo():
                for key in keys:
                    self.memory.forget(key)
                self.refresh()

            self.tell("Запомнил: " + "; ".join(i["text"] for i in found), undo)
            self.refresh()

    def remember(self, said, wish):
        item = self.book.active
        undo = None
        if persona.secret(wish):
            reply = "Пароли и номера карт и документов я не запоминаю."
        elif item:
            fact = {"text": wish[:300], "date": persona.today()}
            item["facts"].append(fact)
            del item["facts"][:-100]
            self.book.save()
            reply = f"Запомнил в «{item['name']}»."

            def undo():
                if fact in item["facts"]:
                    item["facts"].remove(fact)
                    self.book.save()
        else:
            category = persona.sort_into(wish)
            entry = self.memory.add(category, wish[0].upper() + wish[1:])
            reply = f"Запомнил в «Память» → {category}." if entry else "Это я уже помню."
            if entry:
                def undo():
                    self.memory.forget(entry["id"])
                    self.refresh()
        self.page.input.clear()
        self.page.echo(said, reply)
        if undo:
            self.tell(reply, undo)
        self.refresh()

    # --- знакомство ---
    def tell(self, text, undo=None):
        """Плашка садится прямо над полем ввода (или над полоской знакомства)."""
        page = self.page
        lowest = self.bar if self.bar.isVisible() else page.dock
        self.notice.tell(text, undo, page.center.y() + lowest.y())

    def calling(self):
        return self.meeting is not None and self.meeting.way == "call"

    def meet(self, way, me=False):
        """me — знакомство из «Памяти»: персона не нужна, вопросы про самого человека."""
        page, item = self.page, self.book.active
        if not item and not me:
            return
        if page.reply.running:
            return page.box.say("Дождись ответа или нажми «Стоп»")
        key = "me" if me else item["id"]
        if self.meeting and self.meeting.key == key:
            self.meeting.way = way  # продолжаем с того же вопроса, только иначе
        else:
            self.meeting = persona.Interview(key, way, persona.ME_QUESTIONS if me else None)
        self.meeting_chat = page.chat["id"]
        self.notice.hide()
        if way == "call":
            if page.call is None:
                from .call import CallView
                page.call = CallView(page)
            problem = page.call.missing()
            if problem:
                self.meeting.way = "text"
                if not page.call.voice_key():  # голоса нет: окно выбора и скачивания
                    page.ask_voice(only=("supertonic",))
                    problem = "Нужен голос"
                page.status_line.setText(problem + ". Пока продолжим текстом.")
        elif way == "voice" and not page.models.path(hear.KEY):
            page.status_line.setText("Для голосовых нужно распознавание речи: нажми микрофон.")
        self.ask(first=True)
        if self.meeting.way == "call":
            page.open_call()

    def question(self):
        part, text = self.meeting.questions[self.meeting.step][:2]
        return f"**{self.meeting.step + 1} из {len(self.meeting.questions)} · {part}**\n\n{text}"

    def ask(self, first=False, said=None):
        """Показать очередной вопрос в чате (и ответ перед ним)."""
        text = self.question()
        if first and not self.meeting.step:
            text = (("Давай знакомиться по-человечески: без анкеты, несколько вопросов "
                     "разговором. Отвечай как хочешь, хоть одним словом. Скучное можно "
                     "«пропусти», вернуться «назад», закончить «хватит».\n\n")
                    if self.meeting.me else
                    ("Давай знакомиться. Отвечай как удобно; можно «пропусти», «назад» или "
                     "«хватит».\n\n")) + text
        self.page.echo(said, text, meet=True)
        self.refresh()
        if self.meeting.way == "voice" and self.page.models.path(hear.KEY):
            QTimer.singleShot(400, self.listen)

    def listen(self):
        page = self.page
        if self.meeting and self.meeting.way == "voice" and page.isVisible() \
                and not page.ears.listening and self.meeting_chat == page.chat["id"]:
            page.listen()

    def answer(self, said):
        """Ответ принят: следующий вопрос или итог."""
        meeting = self.meeting
        if meeting is None or self.page.reply.running:
            return
        if self.page.ears.listening:
            self.page.stop_hearing()
        meeting.hear(said)
        if not meeting.done:
            return self.ask(said=said)
        saved = 0
        if meeting.me:
            saved = sum(bool(self.memory.add(cat, text)) for cat, text in meeting.facts())
        thanks = ("Хорошо, в другой раз." if not meeting.answers else
                  f"Готово, запомнил {saved}. Всё лежит в «Памяти», там же можно поправить."
                  if meeting.me else "Спасибо, всё записал.")
        self.page.echo(said, thanks, meet=True)
        self.meeting = None
        if meeting.way == "call" and self.page.call is not None:
            self.page.call.finish()
        self.refresh()
        if meeting.answers and not meeting.me:
            self.conclude(meeting)

    def conclude(self, meeting):
        page = self.page
        if self.summary is None:
            self.summary = SummaryPanel(self)
        self.summary.open()
        path = page.models.path(page.model) if page.model else None
        self.plain = meeting.plain_summary()
        self.concluding = meeting.key
        if not path:
            return self.summary.build(meeting.key, self.plain)
        self.summary.build(meeting.key)
        history = [{"role": "system", "content": persona.SUMMARY},
                   {"role": "user", "content": meeting.talk()}]
        server = page.server
        page.idle.stop()

        def job(progress, cancelled):
            server.await_warm(path, progress, cancelled)
            server.start(path, progress, cancelled)
            pieces = []
            server.chat(history, False, lambda _, piece: pieces.append(piece or ""), cancelled)
            return "".join(pieces).strip()

        self.summing.start(job)

    def summed(self, text, _error, stopped):
        self.page.idle.start(180 * 1000)
        if not stopped and self.summary.isVisible():
            self.summary.build(self.concluding, text or self.plain)

    # --- аватарка ---
    def draw(self, item):
        """Пусто — начали; "model" — нет модели; иначе причина."""
        page = self.page
        try:
            prompt = persona.avatar_prompt(item, item["prompt"])
        except ValueError as error:
            return str(error)
        if page.reply.running or self.art.running:
            return "Дождись, пока закончится прошлое дело."
        ready = [key for key, _ in page.ready("image")]
        if not ready:
            return "model"
        problem = media.engine_problem()
        if problem:
            return "Не получится: " + problem
        model = item.get("art") if item.get("art") in ready else \
            (page.picked.get("image") if page.picked.get("image") in ready else ready[0])
        place = persona.folder() / item["id"]
        place.mkdir(parents=True, exist_ok=True)
        output = str(place / f"avatar-{int(time.time())}.png")
        preview = str(place / "preview.png")
        shape, side = "1:1", persona.RENDER  # лицу в кружке большой кадр не нужен
        models, server = page.models, page.server
        self.art_for = (item["id"], output)

        def job(progress, cancelled):
            server.cool()
            server.stop()  # память нужна картинке
            media.make_picture(models, model, prompt, shape, output, preview, progress, cancelled,
                               side)
            shrink(output)
            return output

        self.art.start(job)
        return ""

    def drawing(self, share, _caption):
        wizard = self.wizard
        if not (self.art.running and wizard and wizard.step == 1 and wizard.canvas):
            return
        wizard.canvas.progress(share)
        if wizard.halo:
            wizard.halo.set_share(share)
        draft = os.path.join(os.path.dirname(self.art_for[1]), "preview.png")
        if os.path.isfile(draft):
            wizard.canvas.preview(QImage(draft))
        if wizard.note:
            wizard.note.setText("Готовлю модель…" if share < .04 else
                                "Проявляю лицо…" if share > .9 else f"Рисую… {share:.0%}")

    def drawn(self, path, error, stopped):
        key, output = self.art_for
        item = self.book.find(key)
        try:
            os.remove(os.path.join(os.path.dirname(output), "preview.png"))
        except OSError:
            pass
        if path and item:
            self.forget_avatar(item)
            item["avatar"] = path
            self.book.save()
        if self.wizard and self.wizard.isVisible() and self.wizard.step == 1:
            if path and self.wizard.key == key:
                self.wizard.reveal = path
            self.wizard.failed = bool(error and not stopped)
            self.wizard.build()
            if error and not stopped:
                self.wizard.note.setText("Не получилось: " + error)
        self.refresh()
        if self.badge:
            self.badge.update()

    def forget_avatar(self, item):
        old, item["avatar"] = item["avatar"], ""
        if old and os.path.dirname(old) == str(persona.folder() / item["id"]):
            try:
                os.remove(old)
            except OSError:
                pass
        self.book.save()

    # --- общее ---
    def panels(self):
        return [p for p in (self.wizard, self.recall, self.summary) if p is not None]

    def escape(self):
        for panel in self.panels():
            if panel.isVisible():
                panel.dismiss()
                return True
        return False

    def shutdown(self):
        for work in (self.art, self.summing, self.noting):
            work.cancel()
            if work.thread:
                work.thread.join(3)
