"""Замок на поле ввода: пока нет ни одной модели, вместо поля — капсула «Скачать».
Внутри плывут мелкие частички, по обводке по часовой бежит огонёк. Во время загрузки капсула
заливается акцентом, а когда модель на месте — раскрывается в поле ввода."""
import math
import random
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..parts import font
from ..widgets import T
from .lens import dark

WIDE, HIGH = 280, 56
AIR = 12              # поле под свечение обводки
LAP, BUSY = 7.1, 3.4  # секунд на круг огонька
MORPH = .7            # секунд на раскрытие в поле
TAIL, STEPS = .2, 26  # длина хвоста огонька (доля контура) и его плавность
LINK = "другая модель"


def around(rect, radius):
    """Контур капсулы строго по часовой: по нему бежит огонёк."""
    r = min(radius, rect.height() / 2, rect.width() / 2)
    d = 2 * r
    path = QPainterPath(QPointF(rect.left() + r, rect.top()))
    path.lineTo(rect.right() - r, rect.top())
    path.arcTo(rect.right() - d, rect.top(), d, d, 90, -90)
    path.lineTo(rect.right(), rect.bottom() - r)
    path.arcTo(rect.right() - d, rect.bottom() - d, d, d, 0, -90)
    path.lineTo(rect.left() + r, rect.bottom())
    path.arcTo(rect.left(), rect.bottom() - d, d, d, 270, -90)
    path.lineTo(rect.left(), rect.top() + r)
    path.arcTo(rect.left(), rect.top(), d, d, 180, -90)
    return path


def mix(a, b, k):
    return a + (b - a) * k


class Gate(QWidget):
    def __init__(self, dock, size, name, press, other):
        """size() и name() — вес и имя модели под этот компьютер; press() — скачать или отменить;
        other() — открыть каталог."""
        super().__init__(dock.parentWidget())
        self.dock, self.size_of, self.press, self.other = dock, size, press, other
        self.name_of = name
        self.locked = False
        self.share = None      # None — ждём; 0…1 — качается
        self.opening = None    # когда началось раскрытие
        self.head, self.last = 0.0, time.monotonic()
        self.over = None
        self.kick = 0.0        # когда дёрнули капсулу
        rnd = random.Random(7)
        self.dust = [[rnd.random(), rnd.random(), .5 + rnd.random() * 1.1, .012 + rnd.random() * .035,
                      rnd.random() * 7, rnd.random() < .25] for _ in range(90)]
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Скачать LOVI AI")
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)
        keep = dock.sizePolicy()
        keep.setRetainSizeWhenHidden(True)   # место поля остаётся за капсулой
        dock.setSizePolicy(keep)
        dock.installEventFilter(self)
        self.hide()

    # --- состояние -------------------------------------------------------------------
    def lock(self, locked, share=None):
        if locked:
            self.share, self.opening = share, None
            if not self.locked:
                self.locked = True
                self.last = time.monotonic()
                self.dock.hide()
                self.place()
                self.show()
                self.clock.start()
            self.update()
        elif self.locked:
            self.locked = False
            # у свёрнутого окна isVisible() остаётся True, а часы стоят: раскрывать некому
            if self.isVisible() and self.clock.isActive():
                self.opening = time.monotonic()
                self.unsetCursor()
            else:
                self.unlock()

    def unlock(self):
        self.opening = None
        self.clock.stop()
        self.hide()
        self.dock.show()

    def nudge(self):
        self.kick = time.monotonic()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Move, QEvent.Resize) and (self.locked or self.opening):
            self.place()
        return False

    def spot(self):
        return self.dock.geometry().adjusted(-AIR, -AIR, AIR, AIR)

    def place(self):
        self.setGeometry(self.spot())
        self.raise_()

    def showEvent(self, event):
        if self.locked or self.opening:   # раскрытие, прерванное уходом с экрана, доводим до конца
            self.last = time.monotonic()
            self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def step(self):
        if pace.rest(self.clock) and self.share is None and not self.opening:
            return                          # идёт скачивание — ход показываем и в фоне, только реже
        now = time.monotonic()
        gap, self.last = min(.1, now - self.last), now
        fast = self.share is not None
        self.head = (self.head + gap / (BUSY if fast else LAP)) % 1.0
        for mote in self.dust:
            mote[0] = (mote[0] + mote[3] * gap * (6 if fast else 1)) % 1.0
            if not fast:
                mote[1] = (mote[1] - mote[3] * gap * 1.6) % 1.0
        if self.opening and now - self.opening >= MORPH:
            return self.unlock()
        # скрытое поле не присылает Move/Resize: при растягивании окна сверяемся сами
        if self.geometry() != self.spot():
            self.place()
        if not pace.stretching():
            self.update()

    # --- геометрия и мышь ------------------------------------------------------------
    def field(self):
        return QRectF(self.rect()).adjusted(AIR, AIR, -AIR, -AIR)

    def capsule(self):
        field = self.field()
        wide = min(WIDE, field.width())
        t = (time.monotonic() - self.kick) / .45
        shake = math.sin(t * math.pi * 5) * 10 * (1 - t) if 0 <= t < 1 else 0.0
        return QRectF(field.center().x() - wide / 2 + shake, field.top() + max(0.0, (field.height() - HIGH - 24) / 2),
                      wide, HIGH)

    def link(self):
        pill = self.capsule()
        wide = min(360, self.width())
        return QRectF(pill.center().x() - wide / 2, pill.bottom() + 6, wide, 20)

    def at(self, pos):
        if self.opening:
            return None
        if self.capsule().contains(pos):
            return "pill"
        return "link" if self.link().contains(pos) else None

    def mouseMoveEvent(self, event):
        over = self.at(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        hit = self.at(event.position())
        if hit == "pill":
            self.press()
        elif hit == "link":
            self.other()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.press()
        super().keyPressEvent(event)

    # --- рисунок ---------------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        night = dark()
        k = 0.0
        if self.opening:
            k = min(1.0, (time.monotonic() - self.opening) / MORPH)
            k = 1 - (1 - k) ** 3
        pill, field = self.capsule(), self.field()
        box = QRectF(mix(pill.x(), field.x(), k), mix(pill.y(), field.y(), k),
                     mix(pill.width(), field.width(), k), mix(pill.height(), field.height(), k))
        radius = mix(HIGH / 2, 32, k)
        shape = around(box, radius)
        base = QColor(0, 0, 0) if night else QColor(T["fg"])
        goal = QColor(0, 0, 0) if night else QColor(T["card"])
        tint = min(1.0, k * 2.2)   # цвет доходит раньше формы, без грязной середины
        p.fillPath(shape, QColor(*(int(mix(a, b, tint)) for a, b in
                                   zip(base.getRgb()[:3], goal.getRgb()[:3]))))
        ink = QColor(T["fg"]) if night else QColor(T["bg"])
        p.save()
        p.setClipPath(shape)
        share = 1.0 if self.opening else self.share
        if share:
            fill = QColor(T["ac"])
            fill.setAlphaF(1 - tint)
            p.fillRect(QRectF(box.x(), box.y(), box.width() * share, box.height()), fill)
        self.motes(p, box, share, 1 - k)
        p.restore()
        if night:
            p.setPen(QPen(QColor(255, 255, 255, 24), 1))
            p.drawPath(shape)
        self.comet(p, shape, QColor("#ffffff") if share else QColor(T["ac"]), 1 - k)
        if k < 1:
            self.words(p, box, ink, max(0.0, 1 - k * 2.5))

    def motes(self, p, box, share, alpha):
        now = time.monotonic()
        p.setPen(Qt.NoPen)
        for x, y, r, _, phase, white in self.dust:
            px = x * box.width()
            py = (y * box.height() + math.sin(now * .7 + phase) * 4) % box.height()
            near = max(0.0, min(1.0, min(px, box.width() - px) / 30))
            twinkle = .5 + .5 * math.sin(now * (1.2 + r) + phase * 3)
            behind = 18 < py < 38 and 45 < px < box.width() - 45   # под надписью частички тише
            tone = QColor("#ffffff" if white or (share and px < box.width() * share) else T["ac"])
            tone.setAlphaF(max(0.0, min(1.0, (.15 + .75 * twinkle) * near * (.3 if behind else 1) * alpha)))
            p.setBrush(tone)
            p.drawEllipse(QPointF(box.x() + px, box.y() + py), r, r)

    def comet(self, p, shape, colour, alpha):
        p.setBrush(Qt.NoBrush)
        tones = QColor(colour)
        points = [shape.pointAtPercent((self.head - TAIL + TAIL * i / STEPS) % 1.0)
                  for i in range(STEPS + 1)]
        for width, strength in ((11, .04), (6, .10), (2, 1.0)):
            for i in range(STEPS):
                tones.setAlphaF(strength * ((i + 1) / STEPS) ** 1.8 * alpha)
                p.setPen(QPen(tones, width, Qt.SolidLine, Qt.FlatCap))
                p.drawLine(points[i], points[i + 1])

    def words(self, p, box, ink, alpha):
        if self.opening:
            text = "Готово"
        elif self.share is None:
            text = f"↓  Скачать LOVI AI · {self.size_of()}"
        elif self.over == "pill":
            text = "Отменить загрузку"
        else:
            text = f"Качаю · {int(self.share * 100)}%"
        p.setOpacity(alpha)
        p.setFont(font(13))
        p.setPen(QColor("#ffffff") if self.share else ink)
        p.drawText(box, Qt.AlignCenter, text)
        if not self.opening:
            p.setFont(font(11, False))
            p.setPen(QColor(T["ac"] if self.over == "link" else T["mu"]))
            # пока не качаем, говорим, что именно советуем этому компьютеру
            advice = f"{self.name_of()} под твой ПК · " if self.share is None else ""
            p.drawText(self.link(), Qt.AlignCenter, advice + LINK)
        p.setOpacity(1.0)
