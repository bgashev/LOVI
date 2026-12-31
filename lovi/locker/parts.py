"""Детали экрана Locker: живой навесной замок, всплывающая карточка поверх страницы, окно PIN и Face ID."""
import math
import threading
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from shiboken6 import isValid

from .. import pace
from ..lock import core as lovi_lock
from ..lock.pad import PinPad
from ..studio import text
from ..toolparts import painter
from ..widgets import T, button, reduced_motion
from .keys import Wait
from .vault import Refused

RING = 132


def styles():
    """Кнопки карточек: невысокие и по размеру слов."""
    return ("QPushButton#soft, QPushButton#go { min-height: 38px; max-height: 38px; border-radius: 19px; "
            "padding: 0 18px; font-size: 13px; font-weight: 700; }"
            f"QLineEdit {{ background: {T['soft']}; color: {T['fg']}; border: 1px solid {T['line']}; border-radius: 14px; "
            "padding: 9px 12px; font-size: 14px; font-weight: 700; }"
            f"QLineEdit:focus {{ border: 1px solid {T['ac']}; }}")


def padlock(p, box, opened=0.0, color=None, body=None):
    """Замок в квадрате box. opened 0..1 — дужка поднимается и отворачивается."""
    s = box.width() / 24.0
    color = QColor(color or T["ac"])
    p.save()
    p.translate(box.topLeft())
    p.scale(s, s)
    lift = min(opened * 1.6, 1.0) * 3.2
    swing = max(opened - .35, 0.0) / .65
    p.save()
    p.translate(16.5, 0)
    p.scale(1 - 1.9 * swing, 1)         # дужка поворачивается вокруг правой ноги
    p.translate(-16.5, 0)
    p.setPen(QPen(color, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    shackle = QPainterPath(QPointF(7.5, 11.5 - lift * (1 - swing * .25)))
    shackle.lineTo(7.5, 8 - lift)
    shackle.arcTo(QRectF(7.5, 3.5 - lift, 9, 9), 180, -180)
    shackle.lineTo(16.5, 11.5)
    p.drawPath(shackle)
    p.restore()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(4.5, 10.5, 15, 11), 3.6, 3.6)
    p.setBrush(QColor(body or T["card"]))
    p.drawEllipse(QPointF(12, 15), 1.7, 1.7)
    p.drawRoundedRect(QRectF(11.2, 15, 1.6, 3.6), .8, .8)
    p.restore()


class Lock(QWidget):
    """Большой замок: щёлкает, когда меняется состояние."""

    def __init__(self, side=72, parent=None, opened=0.0):
        super().__init__(parent)
        self.setFixedSize(side, side)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.at = self.to = float(opened)
        self.speed, self.ticked, self.tone = 0.0, 0.0, "ac"
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)

    def show_state(self, opened, tone="ac"):
        self.to, self.tone = 1.0 if opened else 0.0, tone
        if reduced_motion():
            self.at = self.to
        else:
            self.ticked = time.monotonic()
            self.clock.start()
        self.update()

    def tick(self):
        now = time.monotonic()
        dt, self.ticked = min(now - self.ticked, .05), now
        self.speed += ((self.to - self.at) * 190 - self.speed * 17) * dt
        self.at += self.speed * dt
        if abs(self.to - self.at) < .002 and abs(self.speed) < .02:
            self.at, self.speed = self.to, 0.0
            self.clock.stop()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        side = self.width()
        halo = QColor(T[self.tone])
        halo.setAlphaF(.13)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(0, 0, side, side))
        squash = 1 + min(abs(self.speed) * .012, .08)
        inner = side * .58 * squash
        padlock(p, QRectF((side - inner) / 2, (side - inner) / 2, inner, inner), self.at, T[self.tone], T["card"])


_running = set()        # дела держим, пока итог не дошёл: иначе объект исчезнет вместе с ним


class Task(QObject):
    """Долгое дело в фоне: ход и итог приходят в поток окна, если хозяин ещё жив."""
    progress = Signal(float)
    done = Signal(object, str)

    def __init__(self, owner, work, done, progress=None):
        super().__init__()
        self.owner, self.finished, self.moved = owner, done, progress
        _running.add(self)
        self.done.connect(self._deliver, Qt.QueuedConnection)
        self.progress.connect(self._step, Qt.QueuedConnection)
        self.thread = threading.Thread(target=self._body, args=(work,), daemon=False)
        self._shown = 0.0
        self.thread.start()

    @Slot(object, str)
    def _deliver(self, value, why):
        _running.discard(self)
        if isValid(self.owner):
            self.finished(value, why)

    @Slot(float)
    def _step(self, share):
        if self.moved and isValid(self.owner):
            self.moved(share)

    def report(self, share):
        if share - self._shown >= .005 or share >= 1:
            self._shown = share
            self.progress.emit(share)

    def _body(self, work):
        value, why = None, ""
        try:
            value = work(self.report)
        except Refused as error:
            why = str(error)
        except PermissionError:
            why = "Нет доступа: файл открыт в другой программе или защищён"
        except OSError as error:
            why = error.strerror or "Ошибка диска"
        except Exception as error:      # неожиданное тоже должно дойти до окна
            why = f"Не получилось: {type(error).__name__}"
        self.done.emit(value, why)


class Sheet(QWidget):
    """Карточка поверх страницы: фон темнеет, карточка приподнимается. Esc и клик мимо закрывают."""
    closed = Signal()

    def __init__(self, parent, wide=380, keep=False):
        super().__init__(parent)
        self.keep = keep                # не закрывать нечаянно (код восстановления)
        self.dim = True                 # затемнять то, что под карточкой
        self.setStyleSheet(styles())
        self.setFocusPolicy(Qt.StrongFocus)
        self.card = QWidget(self)
        self.card.setFixedWidth(wide)
        self.layout_ = QVBoxLayout(self.card)
        self.layout_.setContentsMargins(24, 22, 24, 20)
        self.layout_.setSpacing(10)
        self.shown, self.born = 0.0, time.monotonic()
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        parent.installEventFilter(self)

    # --- наполнение ---
    def label(self, words, size=13, tone="fg", weight=600, center=True):
        item = QLabel(words)
        item.setWordWrap(True)
        item.setTextFormat(Qt.PlainText)
        item.setAlignment(Qt.AlignCenter if center else Qt.AlignLeft)
        item.setStyleSheet(f"color: {T[tone]}; font-size: {size}px; font-weight: {weight}; background: transparent;")
        self.layout_.addWidget(item)
        return item

    def add(self, widget, center=True):
        self.layout_.addWidget(widget, 0, Qt.AlignHCenter if center else Qt.Alignment())
        return widget

    def buttons(self, *items):
        """(подпись, вид, действие)"""
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        made = []
        for words, kind, slot in items:
            made.append(button(words, kind, slot))
            row.addWidget(made[-1])
        row.addStretch(1)
        self.layout_.addSpacing(6)
        self.layout_.addLayout(row)
        return made

    # --- показ ---
    def open(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.born = time.monotonic()
        self.shown = 1.0 if reduced_motion() else 0.0
        self.place()
        self.clock.start()
        return self

    def place(self):
        self.layout_.activate()
        self.card.setFixedHeight(self.layout_.totalHeightForWidth(self.card.width())
                                 if self.layout_.hasHeightForWidth() else self.layout_.sizeHint().height())
        self.layout_.invalidate()       # иначе после смены содержимого детали остаются на местах от прежней высоты
        self.layout_.setGeometry(self.card.rect())
        lift = 0 if reduced_motion() else round(22 * (1 - self.shown) ** 2)
        self.card.move((self.width() - self.card.width()) // 2,
                       max(8, (self.height() - self.card.height()) // 2 + lift))

    def tick(self):
        k = min((time.monotonic() - self.born) / .26, 1.0)
        self.shown = 1 - (1 - k) ** 3
        self.place()
        self.update()
        if k >= 1:
            self.clock.stop()

    def close_(self):
        if not self.isHidden():
            self.hide()
            self.parentWidget().removeEventFilter(self)
            self.closed.emit()
            self.deleteLater()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and watched is self.parentWidget():
            self.setGeometry(watched.rect())
            self.place()
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and not self.keep:
            self.close_()
        event.accept()

    def mousePressEvent(self, event):
        if not self.keep and not self.card.geometry().contains(event.position().toPoint()):
            self.close_()
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        if self.dim:
            p.fillRect(self.rect(), QColor(0, 0, 0, round(130 * self.shown)))
        p.setOpacity(min(self.shown * 1.4, 1.0))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.card.geometry()).adjusted(-.5, -.5, .5, .5), 26, 26)


def confirm(page, title, words, yes, slot, cancelled=None):
    sheet = Sheet(page, 360, keep=True)     # щелчок мимо не должен молча отменять замок
    sheet.add(Lock(60, opened=0.0))
    sheet.label(title, 17, weight=800)
    sheet.label(words, 12, "mu")

    def go():
        sheet.close_()
        slot()
    def no():
        sheet.close_()
        if cancelled:
            cancelled()
    sheet.buttons(("Отмена", "soft", no), (yes, "go", go))
    return sheet.open()


class FaceRing(QWidget):
    """Круг с камерой: проверка живого лица из замка LOVI (узнать и дождаться моргания)."""
    passed = Signal()
    failed = Signal(str)

    def __init__(self, host, parent=None):
        super().__init__(parent)
        from ..lock import camera
        self.setFixedSize(RING + 40, RING + 46)
        self.words, self.share, self.over = "Смотрю на тебя", 0.0, False
        self.eye = camera.Eye(host, self)
        self.eye.seen.connect(self.seen)
        self.eye.broke.connect(self.broke)
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.update)

    def start(self):
        known, views = lovi_lock.face()
        self.over = False
        self.clock.start()
        self.eye.verify(known, views)

    def stop(self):
        self.over = True
        self.clock.stop()
        self.eye.stop()

    def seen(self, shot):
        got = shot.get("check")
        if got is None or self.over or not self.eye.on:
            return
        from ..lock import screen
        stage = got["stage"]
        self.share = 1.0 if stage == "done" else max(self.share, .6 if stage == "act" else 0.0)
        if stage == "act":
            self.words = screen.HINTS.get(got["hint"], screen.WORDS[got["action"]][0])
        elif stage == "find":
            self.words = screen.HINTS.get(got["hint"], "Лицо в круге")
        if stage == "done":
            lovi_lock.face_result(True)
            self.stop()
            self.passed.emit()
        elif stage == "failed":
            if got["reason"] in screen.COUNTED:
                lovi_lock.face_result(False)
            self.stop()
            self.failed.emit(screen.REASONS.get(got["reason"], "Не получилось"))

    def broke(self, words):
        if not self.over:
            self.stop()
            self.failed.emit(words)

    def paintEvent(self, _):
        p = painter(self)
        circle = QRectF((self.width() - RING) / 2, 6, RING, RING)
        clip = QPainterPath()
        clip.addEllipse(circle)
        p.save()
        p.setClipPath(clip)
        p.fillRect(circle, QColor(T["soft"]))
        image = self.eye.preview
        if image is not None:
            side = min(image.width(), image.height())
            p.drawImage(circle, image, QRectF((image.width() - side) / 2, (image.height() - side) / 2, side, side))
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 4))
        p.drawEllipse(circle.adjusted(-4, -4, 4, 4))
        p.setPen(QPen(QColor(T["ok"]), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(circle.adjusted(-4, -4, 4, 4), 90 * 16, -round(360 * 16 * self.share))
        if self.share == 0 and not reduced_motion():
            p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(circle.adjusted(-4, -4, 4, 4), -round(time.monotonic() * 260 % 360) * 16, 50 * 16)
        text(p, QRectF(0, RING + 18, self.width(), 24), self.words, 12, T["fg"], 700)


class Option(QAbstractButton):
    """Строка настроек: значок на плашке, что это и короткое пояснение; справа стрелка или тумблер.
    Без slot — просто заголовок со значком."""

    def __init__(self, sign, title, note="", slot=None, on=None):
        super().__init__()
        self.sign, self.note, self.slot, self.on = sign, note, slot, on
        self.setText(title)
        self.setAccessibleName(title)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(54 if note else 46)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.TabFocus if slot else Qt.NoFocus)
        if slot:
            self.setCursor(Qt.PointingHandCursor)
            self.clicked.connect(lambda _=False: slot())

    def sizeHint(self):
        return QSize(300, self.height())

    def paintEvent(self, _):
        from ..prefs.kit import draw_icon, glass_switch, tile     # не тянуть настройки в окно PIN у программ
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if self.slot:
            p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
            p.setBrush(QColor(T["soft"]) if self.underMouse() else Qt.NoBrush)
            p.drawRoundedRect(box, 14, 14)
        if isinstance(self.sign, str):
            tile(p, self.sign, 8, (self.height() - 32) / 2)
        else:                       # значок самой программы
            p.drawPixmap(QRectF(10, (self.height() - 28) / 2, 28, 28).toRect(), self.sign)
        right = 64 if self.on is not None else 28 if self.slot else 4
        wide = self.width() - 52 - right
        if self.note:
            text(p, QRectF(52, 6, wide, 17), self.text(), 13, T["fg"], 800, align=Qt.AlignLeft | Qt.AlignVCenter)
            text(p, QRectF(52, 24, wide, 28), self.note, 11, T["mu"], 600,
                 align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
        else:
            text(p, QRectF(52, 0, wide, self.height()), self.text(), 13, T["fg"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        if self.on is not None:
            glass_switch(p, QRectF(self.width() - 56, (self.height() - 28) / 2, 48, 28), 1.0 if self.on else 0.0)
        elif self.slot:
            draw_icon(p, "next", self.width() - 24, self.height() / 2 - 8, 16, "mu")


class PinCard:
    """Наполнение карточки: замок, слова, клавиши PIN и при желании лицо.

    check(pin) → ответ или Refused; face() → ответ после того, как камера узнала хозяина."""

    def __init__(self, sheet, title, words, check, done, face=None, host=None, forgot=None, icon=None):
        self.sheet, self.check, self.done, self.face, self.host = sheet, check, done, face, host
        sheet.pin_card = self       # держит нас, пока открыта: иначе кнопки PIN молча перестают отвечать
        self.lock = icon or Lock(64)
        sheet.add(self.lock)
        self.title = sheet.label(title, 17, weight=800)
        self.words = sheet.label(words, 12, "mu")
        self.ring = None
        self.pad = PinPad(0)
        sheet.add(self.pad)
        items = []
        if face is not None and lovi_lock.face_allowed():
            items.append(("Лицом", "soft", self.look))
        if forgot is not None:
            items.append(("Забыл PIN", "soft", forgot))
        items.append(("Отмена", "soft", sheet.close_))
        sheet.buttons(*items)
        self.pad.done.connect(self.enter)
        sheet.setFocusProxy(self.pad)
        sheet.closed.connect(self.stop)

    def say(self, words, bad=False):
        self.words.setText(words)
        self.words.setStyleSheet(f"color: {T['bad' if bad else 'mu']}; font-size: 12px; font-weight: 600; background: transparent;")
        if not self.sheet.isHidden():
            self.sheet.place()

    def enter(self, pin):
        try:
            value = self.check(pin)
        except Wait as error:
            self.pad.refuse()
            self.say(str(error), True)
        except Refused as error:
            self.pad.refuse()
            self.say(str(error), True)
        else:
            self.success(value)

    def success(self, value):
        self.stop()
        self.pad.accept()
        if isinstance(self.lock, Lock):
            self.lock.show_state(True, "ok")

        def finish():
            done = self.done
            self.sheet.close_()
            done(value)
        QTimer.singleShot(60 if reduced_motion() else 420, self.sheet, finish)

    def look(self):
        if self.ring is not None:
            return
        self.ring = FaceRing(self.host)
        self.sheet.layout_.insertWidget(self.sheet.layout_.indexOf(self.pad), self.ring, 0, Qt.AlignHCenter)
        self.pad.hide()
        self.lock.hide()
        self.ring.show()        # без этого layout покажет круг позже и карточка посчитает высоту без него
        self.ring.passed.connect(self.recognised)
        self.ring.failed.connect(self.unrecognised)
        self.sheet.place()
        self.ring.start()

    def _back(self):
        if self.ring is not None:
            self.ring.stop()
            self.ring.hide()
            self.ring.deleteLater()
            self.ring = None
        self.pad.show()
        self.lock.show()
        self.sheet.place()

    def recognised(self):
        self._back()
        try:
            value = self.face()
        except Refused as error:
            self.say(str(error), True)
        else:
            self.success(value)

    def unrecognised(self, why):
        self._back()
        self.say(f"{why}. Введи PIN", True)

    def stop(self):
        if self.ring is not None:
            self.ring.stop()
