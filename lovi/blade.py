"""Сцена «Лезвие» для «Удалить голос»: луч идёт по песне и расслаивает волну,
голос уезжает вверх, минус вниз, летят осколки. Рисуется в поле 936×640 и подгоняется
под окно. Ход сцены догоняет настоящий ход работы плавно, без рывков."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from .parts import font
from .toolparts import heading, painter
from .widgets import T, WINDOW, button, window_shape

BARS, LEFT, WIDE, MID = 130, 70.0, 796.0, 335.0
SHIFT, SPARKS = 98.0, 120
VOICE = {True: "#8f7bff", False: "#6a52e8"}  # цвет голоса: тёмная и светлая тема


def rnd(i, k=1.0):
    v = math.sin(i * 127.1 * k + k * 31.7) * 43758.5453
    return v - math.floor(v)


def clamp(v, low=0.0, high=1.0):
    return min(max(v, low), high)


def ease(t):
    return 4 * t * t * t if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def heights(peaks):
    """По столбикам песни: (всё вместе, голос, минус) в долях от высоты."""
    result = []
    for i in range(BARS):
        if peaks:
            a = i * len(peaks) // BARS
            level = max(peaks[a:max((i + 1) * len(peaks) // BARS, a + 1)])
        else:
            level = .25 + .6 * rnd(i, 2)
        wave = math.sin(i / 9) + math.sin(i / 23)
        sung = (.25 + .75 * rnd(i, 3)) * clamp(wave) if wave > .1 else .05
        result.append((level, level * sung, level * (.45 + .45 * rnd(i, 5))))
    return result


class Blade(QWidget):
    cancel = Signal()
    listen = Signal()
    folder = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.share = self.p = self.t = self.stamp = 0.0
        self.caption, self.done, self.bars = "", False, heights([])
        self.stop_btn = button("Отменить", "soft", self.cancel.emit)
        self.listen_btn = button("Послушать", "acc", self.listen.emit)
        self.folder_btn = button("Папка", "soft", self.folder.emit)
        for item in (self.stop_btn, self.listen_btn, self.folder_btn):
            item.setParent(self)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.hide()

    def begin(self, peaks):
        self.share = self.p = self.t = 0.0
        self.caption, self.done, self.bars = "", False, heights(peaks)
        self.stamp = time.monotonic()
        self.buttons()
        self.show()
        self.raise_()
        self.clock.start(30)

    def report(self, share, caption):
        # пока качается нейросеть или читается файл, луч стоит в начале
        self.caption = caption
        self.share = clamp(share)

    def finish(self):
        self.done, self.share = True, 1.0
        self.buttons()
        if not self.clock.isActive():
            self.stamp = time.monotonic()
            self.clock.start(30)
        self.update()

    def end(self):
        self.clock.stop()
        self.hide()

    def waiting(self):
        return not self.done and self.caption.startswith(("Качаю", "Читаю"))

    def tick(self):
        now = time.monotonic()
        passed, self.stamp = min(now - self.stamp, .1), now
        self.t += passed
        goal = 0.0 if self.waiting() else self.share
        if goal > self.p:
            step = (goal - self.p) * min(passed * 2.2, 1)
            if self.done:  # конец дорисовываем бодро
                step = max(step, passed * .7)
            self.p = min(self.p + step, goal)
        self.update()
        if self.done and self.p >= 1:  # картинка встала: перерисовывать нечего
            self.clock.stop()

    def showEvent(self, _):
        self.stamp = time.monotonic()
        if not (self.done and self.p >= 1):
            self.clock.start(30)

    def hideEvent(self, _):
        self.clock.stop()

    # --- вид ---
    def frame(self):
        """Масштаб и левый верхний угол поля 936×640 внутри виджета."""
        room = max(self.height() - 72, 200)  # внизу «Остров»
        scale = min(self.width() / 900, room / 590, 1.25)
        return scale, QPointF((self.width() - 936 * scale) / 2,
                              max((room - 590 * scale) / 2, 0) - 36 * scale)

    def buttons(self):
        scale, origin = self.frame()
        y = int(origin.y() + 572 * scale)
        middle = self.width() // 2
        self.stop_btn.setVisible(not self.done)
        self.listen_btn.setVisible(self.done)
        self.folder_btn.setVisible(self.done)
        self.stop_btn.setFixedSize(130, 40)
        self.listen_btn.setFixedSize(170, 40)
        self.folder_btn.setFixedSize(120, 40)
        self.stop_btn.move(middle - 65, y)
        self.listen_btn.move(middle - 150, y)
        self.folder_btn.move(middle + 30, y)

    def resizeEvent(self, _):
        self.buttons()

    def paintEvent(self, _):
        p = painter(self)
        # сцена начинается ниже шапки: скругляются только нижние углы окна
        radius = 0 if self.window().isMaximized() else WINDOW["radius"]
        p.setClipPath(window_shape(self.rect().adjusted(0, -radius, 0, 0), radius))
        p.fillRect(self.rect(), QColor(T["bg"]))
        scale, origin = self.frame()
        p.translate(origin)
        p.scale(scale, scale)
        self.paint_header(p)
        self.paint_wave(p)

    def text(self, p, words, rect, size, color, bold=True, align=Qt.AlignCenter):
        face = heading(10) if bold else font(10, False)
        face.setPixelSize(size)
        p.setFont(face)
        p.setPen(QColor(color))
        p.drawText(rect, align, words)

    def paint_header(self, p):
        over = self.done and self.p >= 1
        shown = self.share if self.waiting() else self.p
        self.text(p, "Готово" if over else f"{min(int(shown * 100), 99)}%",
                  QRectF(168, 40, 600, 48), 40, T["fg"])
        if over:
            note = "минус и голос лежат рядом с песней"
        else:
            tail = self.caption.rstrip(" ·")
            if self.waiting() or not tail:
                note = (tail or "Готовлюсь").lower()
            else:
                note = "отделяю голос · " + tail[:1].lower() + tail[1:]
        self.text(p, note, QRectF(118, 91, 700, 22), 13, T["mu"], False)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(QRectF(398, 118, 140, 3), 1.5, 1.5)
        p.setBrush(QColor("#2fc57e" if over else T["ac"]))
        p.drawRoundedRect(QRectF(398, 118, max(140 * clamp(shown), 3), 3), 1.5, 1.5)

    def paint_wave(self, p):
        done, t = self.p, self.t
        sx = LEFT + (WIDE + 130) * done
        accent, fg = QColor(T["ac"]), QColor(T["fg"])
        voice = QColor(VOICE[QColor(T["bg"]).lightness() < 128])
        thick = WIDE / BARS - 2.4
        p.setPen(Qt.NoPen)
        for i, (whole, sung, music) in enumerate(self.bars):
            x = LEFT + i / BARS * WIDE
            k = ease(clamp((sx - x) / 110))
            if k <= 0:
                high = max(whole * 150, 3)
                p.setBrush(fg)
                p.drawRoundedRect(QRectF(x, MID - high / 2, thick, high), 1.8, 1.8)
                continue
            top, low = max(sung * 96, 3), max(music * 96, 3)
            apart = k * SHIFT
            bob = math.sin(t * 5 - i * .25) * 2 * (1 - clamp((sx - x) / 260))
            p.setOpacity(.25 + .75 * k)
            p.setBrush(voice)
            p.drawRoundedRect(QRectF(x, MID - apart - top / 2 + bob, thick, top), 1.8, 1.8)
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(x, MID + apart - low / 2 - bob, thick, low), 1.8, 1.8)
            p.setOpacity(1)
        p.setOpacity(clamp(done * 8))
        self.text(p, "ГОЛОС", QRectF(LEFT, MID - 178, 120, 20), 12, voice.name(), True,
                  Qt.AlignLeft | Qt.AlignVCenter)
        self.text(p, "МИНУС", QRectF(LEFT, MID + 160, 120, 20), 12, accent.name(), True,
                  Qt.AlignLeft | Qt.AlignVCenter)
        p.setOpacity(1)
        if done >= 1 or sx >= LEFT + WIDE + 20:
            return
        glow = QRadialGradient(QPointF(sx, MID), 120)
        inner, outer = QColor(fg), QColor(fg)
        inner.setAlphaF(.16)
        outer.setAlphaF(0)
        glow.setColorAt(0, inner)
        glow.setColorAt(1, outer)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(sx, MID), 120, 120)
        line = QLinearGradient(0, MID - 190, 0, MID + 190)
        line.setColorAt(0, outer)
        line.setColorAt(.5, fg)
        line.setColorAt(1, outer)
        p.fillRect(QRectF(sx - 1.5, MID - 190, 3, 380), line)
        p.setRenderHint(QPainter.Antialiasing)
        for i in range(SPARKS):
            u = (t * (.9 + rnd(i)) + rnd(i, 2)) % 1
            side = 1 if i % 2 else -1
            x = sx - u * u * 130 - rnd(i, 3) * 14
            y = MID + side * (u * 150 * (.3 + rnd(i, 4))) + (rnd(i, 5) - .5) * 20
            size = 2 + 5 * (1 - u) * rnd(i, 6)
            p.save()
            p.setOpacity(1 - u)
            p.translate(x, y)
            p.rotate(math.degrees(u * 8 + i))
            p.setBrush(voice if side < 0 else accent)
            p.drawRoundedRect(QRectF(-size / 2, -size / 2, size, size), size * .3, size * .3)
            p.restore()
