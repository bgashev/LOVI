"""«Убрать фон»: пока нейросеть ищет человека, по фото ходит линия сканера и проявляет контуры, а потом фон уходит «Дымкой».

Сама картинка всё это время стоит на своём месте: ни наклонов, ни стёкол. Работу делает инструмент, отсюда только вид."""
import math
import threading
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget

from . import pace
from .haze import LOW, SIDE, UP, Cloud
from .layers import soft, tinted
from .layershow import sketch
from .widgets import T, reduced_motion

ROUND = 16
COURSE = 2.6                    # секунд на проход вниз и обратно
OPEN, CLOSE = .45, .28          # линия проступает и гаснет
SLICES = 14


class Scan(QWidget):
    """state: "" — не играет, run — ищет, haze — фон улетает."""
    over = Signal()
    made = Signal(object, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.state, self.run_, self.cloud, self.dust = "", None, None, None
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.beat)
        self.made.connect(self.take)
        self.hide()

    @property
    def playing(self):
        return bool(self.state)

    # --- управление ---
    def start(self, picture, flat):
        """picture — фото (QImage), flat — где оно лежит. False — человек просил без движения."""
        if picture is None or picture.isNull() or reduced_motion():
            return False
        self.flat = QRectF(flat)
        self.photo, self.lines = self.fit(picture), None
        self.t = self.at = 0.0
        self.light, self.goal, self.leaving = 0.0, 1.0, False
        self.floor = self.front = self.cloud = self.dust = None
        self.state, self.last, self.run_ = "run", time.perf_counter(), object()
        self.drawn = None
        token = self.run_

        def work():
            try:
                self.made.emit(token, ("lines", sketch(picture, (255, 255, 255))))
            except Exception:               # без контуров обойдёмся
                pass
        threading.Thread(target=work, daemon=True).start()
        self.show()
        self.raise_()
        self.clock.start()
        return True

    def finish(self, front, floor):
        """Готово: front — предмет без фона, floor — как место будет выглядеть. Фон распадётся сам."""
        if self.state != "run" or self.leaving:
            return False
        self.leaving, self.goal = True, 0.0
        self.front, self.floor = self.fit(front), QPixmap.fromImage(floor)
        shot = self.photo.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
        p = QPainter(shot)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)      # от фото остаётся один фон
        p.drawPixmap(0, 0, self.front)
        p.end()
        token, ratio = self.run_, self.photo.devicePixelRatio()

        def work():
            try:
                self.made.emit(token, ("cloud", Cloud(shot, ratio, 1_400_000)))
            except Exception:
                self.made.emit(token, ("cloud", None))
        threading.Thread(target=work, daemon=True).start()
        return True

    def take(self, token, what):
        if token is not self.run_:
            return
        name, thing = what
        if name == "lines":
            self.lines = self.fit(thing)
        elif thing is None:
            self.end()
        else:
            self.cloud = thing

    def stop(self):
        """Остановили или не вышло: линия гаснет, фото остаётся."""
        if self.state == "run" and not self.leaving:
            self.leaving, self.goal, self.cloud = True, 0.0, False

    def drop(self):
        self.clock.stop()
        self.state, self.run_, self.cloud, self.dust = "", None, None, None
        self.hide()

    def end(self):
        self.drop()
        self.over.emit()

    def hideEvent(self, event):
        if self.state and not self.isVisibleTo(self.parentWidget()):
            self.drop()
        super().hideEvent(event)

    # --- кадры ---
    def beat(self):
        now = time.perf_counter()
        dt, self.last = min(.04, now - self.last), now         # программа задумалась — линия не прыгает, а продолжает с того же места
        self.t += dt
        if self.state == "haze":
            self.dust = self.cloud.frame(self.t)
            return self.update() if self.dust is not None else self.end()
        self.at += dt
        step = dt / (OPEN if self.goal else CLOSE)
        self.light = min(1.0, self.light + step) if self.goal else max(0.0, self.light - step)
        if not self.light and self.leaving:
            if self.cloud is False:
                return self.end()
            if self.cloud is not None:
                self.state, self.t, self.dust = "haze", 0.0, self.cloud.frame(0.0)
                return self.update()
        if self.light < 1 or self.drawn is None:
            return self.update()
        spot = self.band()                                      # дальше меняется только полоса у линии
        self.update(spot.united(self.drawn).toAlignedRect())

    def course(self):
        """Где линия (0…1) и куда идёт (−1…1). На разворотах замедляется сама."""
        turn = self.at / COURSE * math.tau
        return .5 - .5 * math.cos(turn), math.sin(turn)

    def band(self):
        y, way = self.course()
        line, tail = self.flat.top() + self.flat.height() * y, self.flat.height() * .30 * way
        return QRectF(self.flat.left() - 2, min(line, line - tail) - 14, self.flat.width() + 4, abs(tail) + 28)

    def fit(self, image):
        """Картинка в точках экрана с теми же скруглениями, что у фото: каждый кадр её не сжимаем."""
        ratio = self.devicePixelRatioF()
        out = QPixmap(max(2, round(self.flat.width() * ratio)), max(2, round(self.flat.height() * ratio)))
        out.fill(Qt.transparent)
        small = image.scaled(out.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(out.rect()), ROUND * ratio, ROUND * ratio)
        p.setClipPath(shape)
        p.drawImage(0, 0, small) if isinstance(small, QImage) else p.drawPixmap(0, 0, small)
        p.end()
        out.setDevicePixelRatio(ratio)
        return out

    def paintEvent(self, _):
        if not self.state:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        spot = self.flat.topLeft()
        if self.state == "haze":
            p.drawPixmap(spot, self.floor)
            ratio, cloud = self.cloud.ratio, self.cloud
            if self.dust is not None:
                p.drawImage(QRectF(spot.x() - SIDE, spot.y() - UP, cloud.w / ratio, cloud.h / ratio), self.dust)
            p.drawPixmap(spot, self.front)                      # предмет стоит впереди дыма
            return p.end()
        p.drawPixmap(spot, self.photo)
        self.sweep(p, soft(self.light))
        p.end()

    def sweep(self, p, light):
        """Линия, за ней хвост света, а в хвосте — найденные контуры."""
        self.drawn = self.band()
        y, way = self.course()
        flat, accent = self.flat, QColor(T["ac"])
        line, tail = flat.top() + flat.height() * y, flat.height() * .30 * way
        shape = QPainterPath()
        shape.addRoundedRect(flat, ROUND, ROUND)
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        if abs(tail) > 1:
            glow = QLinearGradient(0, line - tail, 0, line)
            glow.setColorAt(0, tinted(accent, 0))
            glow.setColorAt(1, tinted(accent, .42 * light))
            p.fillRect(QRectF(flat.left(), min(line, line - tail), flat.width(), abs(tail)), glow)
            if self.lines is not None:
                ratio, wide = self.lines.devicePixelRatio(), self.lines.width()
                for n in range(SLICES):
                    a, b = line - tail * (1 - n / SLICES), line - tail * (1 - (n + 1) / SLICES)
                    top, low = round(min(a, b) * ratio) / ratio, round(max(a, b) * ratio) / ratio
                    if low > top:
                        p.setOpacity(light * ((n + 1) / SLICES) ** 1.4)
                        p.drawPixmap(QRectF(flat.left(), top, flat.width(), low - top), self.lines, QRectF(0, (top - flat.top()) * ratio, wide, (low - top) * ratio))
                p.setOpacity(1)
        for grow, strong in ((11, .10), (5, .22), (1, 1.0)):     # свечение и сама линия
            p.fillRect(QRectF(flat.left(), line - grow, flat.width(), 2 * grow), tinted(QColor("#FFFFFF") if grow == 1 else accent, strong * light))
        p.restore()
