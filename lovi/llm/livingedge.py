"""«Живая кромка»: по краю панели бежит луч цвета модели, а в верхнюю кромку вписано,
кто сейчас работает и ходит ли он в интернет. Смена названия — через размытие."""
import math
import time

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFontMetricsF, QPainter, QPen,
                           QPixmap, QRegion)
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T

SIDE, TOP = 10, 14       # поля вокруг панели под свечение и подпись
IDLE, BUSY = 10.0, 2.6   # секунд на круг луча
MORPH = .55              # секунд на смену названия
COLOURS = {"image": "#8B5CF6", "video": "#2F8CFF", "voice": "#11A37F", "music": "#E8458B"}
NET = "#2F8CFF"
AMBER, AMBER_INK = "#d9b86a", "#8a6d3b"   # нет сети: тёплая янтарная плашка
NOTE = "нет сети · думаю у себя"


def tinted(colour, alpha=1.0):
    tone = QColor(colour or T["ac"])
    tone.setAlphaF(alpha)
    return tone


class Hit(QWidget):
    """Невидимая кнопка над плашкой модели: сама кромка мышь пропускает."""

    def __init__(self, parent, edge):
        super().__init__(parent)
        self.edge = edge
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")

    def busy(self):
        now = self.edge.now   # во время скачивания модели каталог открывать можно
        return bool(now and now[3] and now[1] != "скачивается")

    def enterEvent(self, _):
        self.edge.hot = True
        self.setCursor(Qt.ArrowCursor if self.busy() else Qt.PointingHandCursor)
        self.setToolTip("Модель занята: дождись конца работы" if self.busy()
                        else "Выбрать другую модель")
        self.edge.update()

    def leaveEvent(self, _):
        self.edge.hot = False
        self.edge.update()

    def mouseReleaseEvent(self, event):
        if self.rect().contains(event.position().toPoint()) and not self.busy() \
                and self.edge.click:
            self.edge.click()


class LivingEdge(QWidget):
    """state() → (название, что делает, вид модели, занята, в интернете)."""

    def __init__(self, dock, state, click=None, calm=None, offline=None):
        super().__init__(dock.parentWidget())
        self.dock, self.state, self.click = dock, state, click
        self.offline, self.off = offline, 0.0   # offline() — сети нет; off — плавная доля 0…1
        self.calm, self.calm_share = calm, 0.0   # calm() — чат в покое: луч на полную, иначе приглушён
        self.hot, self.rect_now = False, QRectF()
        self.label_was = QRect()
        self.under = None      # нижняя строка панели: сколько места остаётся плашке
        self.cache = {}        # готовые подписи: заново их рисовать на каждом кадре незачем
        self.hit = Hit(dock.parentWidget(), self)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.now, self.was = None, None
        self.changed = 0.0
        self.angle, self.last, self.net = 0.0, time.monotonic(), 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        dock.installEventFilter(self)
        self.place()
        self.refresh()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide):
            self.place()
        return False

    def place(self):
        self.setGeometry(self.dock.geometry().adjusted(-SIDE, -TOP, SIDE, SIDE))
        self.setVisible(not self.dock.isHidden())
        self.raise_()

    def showEvent(self, event):
        self.last = time.monotonic()
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        self.hit.hide()
        super().hideEvent(event)

    def refresh(self):
        fresh = self.state()
        if fresh != self.now:
            if self.now is None or fresh[:2] != self.now[:2]:
                self.was, self.changed = self.now, time.monotonic()
            self.now = fresh
            self.setAccessibleName(" ".join(filter(None, (
                fresh[0], fresh[1], "в интернете" if fresh[4] else ""))))

    def tick(self):
        if not self.rect_now.isEmpty():
            spot = self.rect_now.translated(self.x(), self.y()).toRect().adjusted(-3, -3, 3, 3)
            if self.hit.geometry() != spot:
                self.hit.setGeometry(spot)
            self.hit.setVisible(self.isVisible())
            self.hit.raise_()
        stamp = time.monotonic()
        gap, self.last = min(.2, stamp - self.last), stamp
        self.refresh()
        busy, web = self.now[3], self.now[4]
        self.angle = (self.angle - 360 * gap / (BUSY if busy else IDLE)) % 360
        self.net += ((1.0 if web else 0.0) - self.net) * min(1.0, gap * 7)
        gone = 1.0 if (self.offline and self.offline()) else 0.0
        self.off += (gone - self.off) * min(1.0, gap * 5)
        if abs(gone - self.off) < .004:
            self.off = gone
        # луч светится всегда: ярче и быстрее, пока модель работает; на время набора текста приглушён
        quiet = 1.0 if busy or self.calm is None or self.calm() else .45
        self.calm_share += (quiet - self.calm_share) * min(1.0, gap * 4)   # плавно зажигается и гаснет
        if abs(quiet - self.calm_share) < .004:
            self.calm_share = quiet
        self.clock.setInterval(16 if busy or self.hot or self.net > .02
                               or self.now_morphing() else 33)
        self.update(self.busy_area())

    def busy_area(self):
        """Что на самом деле меняется: рамка с лучом и подписи. Середина поля от кадра к кадру та же,
        и перерисовывать её вместе со всем, что под ней, 60 раз в секунду незачем."""
        dock = QRect(SIDE, TOP, self.dock.width(), self.dock.height())
        turn = int(self.dock.radius) + 2
        still = QRegion(dock.adjusted(turn, 12, -turn, -12)) | QRegion(dock.adjusted(12, turn, -12, -turn))
        area = QRegion(self.rect()) - still
        label = self.rect_now.toAlignedRect().adjusted(-4, -4, 4, 4)
        if self.now_morphing() or label != self.label_was:   # подпись сменила ширину: чистим и прежнее место
            area |= QRegion(self.label_was | QRect(SIDE + 8, dock.bottom() - 46, dock.width() // 2, 34))
        self.label_was = label
        area |= label
        if self.net > .001:
            area |= QRect(SIDE, 0, 180, TOP + 16)
        return area

    def now_morphing(self):
        return time.monotonic() - self.changed < MORPH + .05

    # --- краски ---------------------------------------------------------------
    def colour(self, kind):
        base = COLOURS.get(kind) or T["ac"]
        if self.off > .01:   # без сети кромка и точка теплеют до янтарного
            return QColor(base).name() if self.off < .5 else AMBER
        return base

    def beam(self, p, rect, radius):
        _, _, kind, busy, _ = self.now
        k = self.calm_share
        if k < .01:
            return
        main = self.colour(kind)
        sweep = QConicalGradient(rect.center(), self.angle)
        clear = tinted(main, 0)
        sweep.setColorAt(0, clear)
        sweep.setColorAt(.30, tinted(main, (1.0 if busy else .7) * k))
        sweep.setColorAt(.52, clear)
        if self.net > .02:  # второй, синий луч: пошёл в интернет
            sweep.setColorAt(.66, tinted(NET, 0))
            sweep.setColorAt(.80, tinted(NET, self.net * k))
            sweep.setColorAt(.94, tinted(NET, 0))
        sweep.setColorAt(1, clear)
        p.setBrush(Qt.NoBrush)
        breathe = .8 + .2 * math.sin(time.monotonic() * (5 if busy else 1.6))
        for width, alpha in ((12, .05), (7, .10), (4, .18)):
            p.setOpacity(alpha * breathe * (1.6 if busy else 1.0))
            p.setPen(QPen(QBrush(sweep), width))
            p.drawRoundedRect(rect, radius, radius)
        p.setOpacity(1.0)
        p.setPen(QPen(QBrush(sweep), 1.8))
        p.drawRoundedRect(rect, radius, radius)

    def words(self, state) -> QPixmap:
        key = (state[0], state[1], T["fg"], T["mu"], round(self.devicePixelRatioF(), 2))
        if key not in self.cache:
            if len(self.cache) > 8:
                self.cache.clear()
            self.cache[key] = self.draw_words(state)
        return self.cache[key]

    def draw_words(self, state) -> QPixmap:
        name, verb = state[0], state[1]
        bold, thin = font(11), font(11, False)
        first = QFontMetricsF(bold).horizontalAdvance(name)
        second = QFontMetricsF(thin).horizontalAdvance(verb) + 6 if verb else 0
        ratio = self.devicePixelRatioF()
        pix = QPixmap(math.ceil((first + second + 2) * ratio), math.ceil(20 * ratio))
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(bold)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, 0, first + 2, 20), Qt.AlignLeft | Qt.AlignVCenter, name)
        if verb:
            p.setFont(thin)
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(first + 6, 0, second, 20), Qt.AlignLeft | Qt.AlignVCenter, verb)
        p.end()
        return pix

    @staticmethod
    def blurred(p, pix, x, y, blur, opacity):
        """Размытие как у Apple: уменьшить и растянуть обратно."""
        if opacity <= 0:
            return
        wide = pix.width() / pix.devicePixelRatio()
        high = pix.height() / pix.devicePixelRatio()
        if blur > .02:
            share = 1 + 7 * blur
            pix = pix.scaled(max(1, round(pix.width() / share)), max(1, round(pix.height() / share)),
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.setOpacity(opacity)
        p.drawPixmap(QRectF(x, y, wide, high), pix, QRectF(pix.rect()))
        p.setOpacity(1.0)

    def plate(self, p, rect, outline=False):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        if outline:   # тонкий контур: плашка читается как кнопка
            busy = bool(self.now and self.now[3])
            line = QColor(T["ac"] if self.hot and not busy else T["fg"])
            line.setAlphaF(.9 if self.hot and not busy else .2)
            p.setPen(QPen(line, 1))
            p.setBrush(Qt.NoBrush)
            edge = rect.adjusted(.5, .5, -.5, -.5)
            p.drawRoundedRect(edge, edge.height() / 2, edge.height() / 2)
            if self.hot and not busy:
                glow = QColor(T["ac"])
                glow.setAlphaF(.14)
                p.setPen(QPen(glow, 3))
                p.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), rect.height() / 2 + 1, rect.height() / 2 + 1)

    def label(self, p):
        t = min(1.0, (time.monotonic() - self.changed) / MORPH)
        ease = 1 - (1 - t) ** 3
        new = self.words(self.now)
        wide = new.width() / new.devicePixelRatio()
        old = self.words(self.was) if self.was and t < 1 else None
        if old is not None:
            before = old.width() / old.devicePixelRatio()
            wide = before + (wide - before) * ease
        main = self.colour(self.now[2])
        # тихий чип внутри поля, слева в ряду режимов: без рамки, при наведении — акцентный
        note = QFontMetricsF(font(11)).horizontalAdvance(NOTE) + 10
        full = wide + 46 + note * self.off
        if self.under is not None:   # длинное имя укорачивается, а не лезет на соседние плашки
            room = self.under.plate_room() - 16 - 8
            full = min(full, max(70, room))
        plate = QRectF(SIDE + 16, TOP + self.dock.height() - 39, full, 24)
        busy = bool(self.now[3])
        fill = QColor(T["ac"] if self.hot and not busy else T["fg"])
        fill.setAlphaF(.12 if self.hot and not busy else .045)
        if self.off > .01:   # янтарная капсула: тёплая заливка и тонкий контур
            warm = QColor("#F3E7CF")
            warm.setAlphaF(self.off)
            fill = QColor(fill)
            fill.setAlphaF(fill.alphaF() * (1 - self.off))
            p.setPen(Qt.NoPen)
            p.setBrush(warm)
            p.drawRoundedRect(plate, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(plate, 12, 12)
        if self.off > .01:
            rim = QColor("#E4CB98")
            rim.setAlphaF(self.off)
            p.setPen(QPen(rim, 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(plate.adjusted(.6, .6, -.6, -.6), 11.4, 11.4)
        self.rect_now = plate
        centre = QPointF(plate.x() + 12, plate.center().y())
        p.setPen(Qt.NoPen)
        dot = tinted(main)
        dot.setAlphaF(1 - self.off)
        p.setBrush(dot)
        p.drawEllipse(centre, 4.5 * (1 - self.off * .6), 4.5 * (1 - self.off * .6))
        if self.off > .01:
            self.nosignal(p, centre)
        if self.now[3]:  # занята: вокруг точки бежит дуга
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tinted(main), 1.5, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(centre.x() - 8, centre.y() - 8, 16, 16),
                      round(self.angle * 2 * 16), 110 * 16)
        p.save()
        p.setClipRect(plate)
        x, y = plate.x() + 22, plate.y() + 2
        dim = .55 if busy else 1.0   # занята: тускнеет только текст, точка остаётся яркой
        if old is not None:
            self.blurred(p, old, x, y - 10 * ease, ease, (1 - ease) * dim)
        self.blurred(p, new, x, y + 10 * (1 - ease), 1 - ease, ease * dim)
        if self.off > .01:   # пометка выезжает вслед за названием
            p.setFont(font(11, False))
            ink = QColor(AMBER_INK)
            ink.setAlphaF(self.off)
            p.setPen(ink)
            p.drawText(QRectF(x + wide + 6, plate.y(), note, plate.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, NOTE)
        p.restore()
        if not busy:   # стрелка выбора: нажимать можно
            line = QColor(T["ac"] if self.hot else T["fg"])
            line.setAlphaF(.9 if self.hot else .55)
            p.setPen(QPen(line, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            mid = QPointF(plate.right() - 14, plate.center().y() - 1)
            p.drawPolyline([mid + QPointF(-3, -1.5), mid + QPointF(0, 1.5), mid + QPointF(3, -1.5)])
        if self.net > .02:
            self.online(p, SIDE + 24)

    def nosignal(self, p, centre):
        """Значок «нет сети»: три дуги, точка и косая черта; чуть покачивается."""
        sway = math.sin(time.monotonic() * 2.6) * 1.4
        ink = QColor(AMBER_INK)
        ink.setAlphaF(self.off)
        p.save()
        p.translate(centre.x(), centre.y() + 3 + sway * .35)
        p.rotate(sway * 2.2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 1.5, Qt.SolidLine, Qt.RoundCap))
        for r in (3.5, 6.5, 9.5):
            p.drawArc(QRectF(-r, -r - 1, r * 2, r * 2), 45 * 16, 90 * 16)
        p.drawPoint(QPointF(0, -1))
        p.drawLine(QPointF(-7, -9), QPointF(7, 5))
        p.restore()

    def online(self, p, left):
        text = "В интернете"
        bold = font(11)
        wide = QFontMetricsF(bold).horizontalAdvance(text) + 32
        plate = QRectF(left - 8 * (1 - self.net), TOP - 11, wide, 22)
        p.setOpacity(self.net)
        self.plate(p, plate)
        centre = QPointF(plate.x() + 12, plate.center().y())
        p.setPen(QPen(QColor(NET), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(centre, 5.5, 5.5)
        spin = abs(math.cos(time.monotonic() * 2.2))  # глобус вращается
        p.drawEllipse(centre, 5.5 * spin, 5.5)
        p.drawLine(centre - QPointF(5.5, 0), centre + QPointF(5.5, 0))
        p.setFont(bold)
        p.setPen(QColor(NET))
        p.drawText(plate.adjusted(22, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, text)
        p.setOpacity(1.0)

    def paintEvent(self, _):
        if self.now is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = QRectF(SIDE, TOP, self.dock.width(), self.dock.height())
        self.beam(p, rect.adjusted(.5, .5, -.5, -.5), self.dock.radius)
        self.label(p)
