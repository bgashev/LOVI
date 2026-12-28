"""«Убрать фон»: пока нейросеть ищет человека, вокруг фото переливается сияние, а потом фон уходит «Дымкой».

Сияние — маленькая картинка (STEP точек экрана в одной её точке), посчитанная на кадр и растянутая: оно и должно быть мягким,
а стоит долю миллисекунды на любом экране. Сама картинка всё это время стоит на своём месте: ни наклонов, ни стёкол. Работу делает инструмент, отсюда только вид."""
import threading
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QConicalGradient, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .lazynp import np

from . import pace
from .haze import SIDE, UP, Cloud, field
from .layers import soft
from .widgets import reduced_motion

ROUND = 16
OPEN, CLOSE = .7, .42           # сияние разгорается и уходит вспышкой
DUST = 450_000                  # пикселей в расчёте частиц: при 1,4 млн кадр стоил ~25 мс и разлёт шёл рывками
STEP, MARGIN = 9, 72            # точек экрана в одной точке сияния; на сколько оно выходит за фото
TONES = ("#5AC8FA", "#6E7BFF", "#B06CFF", "#FF5FA8", "#FF8A5C", "#FFC46B", "#FF6FB5", "#8C7BFF", "#5AC8FA")


def ramp():
    """Круг цветов: 512 оттенков без стыка."""
    marks = np.array([QColor(tone).getRgb()[:3] for tone in TONES], np.float32)
    at = np.linspace(0, len(marks) - 1, 513)[:-1]
    low = at.astype(int)
    return marks[low] + (marks[low + 1] - marks[low]) * (at - low)[:, None]


class Glow:
    """Поле сияния вокруг прямоугольника wide×high."""

    def __init__(self, wide, high):
        self.w, self.h = int((wide + 2 * MARGIN) / STEP) + 1, int((high + 2 * MARGIN) / STEP) + 1
        y, x = np.mgrid[0:self.h, 0:self.w].astype(np.float32) * STEP - MARGIN + STEP / 2
        a, b = np.abs(x - wide / 2) - wide / 2 + ROUND, np.abs(y - high / 2) - high / 2 + ROUND
        self.gap = np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - ROUND      # до края: внутри минус
        self.turn = np.arctan2((y - high / 2) / high, (x - wide / 2) / wide) / 6.2832
        self.x, self.y, self.ramp = x / 150, y / 150, ramp()
        self.deep = np.clip(-self.gap / (min(wide, high) * .5), 0, 1)

    def frame(self, t, light, flash):
        """t — секунды, light — насколько горит, flash — вспышка на прощание."""
        one = field(self.x + t * .22, self.y - t * .31, 3)
        two = field(self.x * 1.7 - t * .34, self.y * 1.7 + t * .2, 4)
        reach = 20 + 46 * one + 60 * flash                          # свет заходит внутрь языками
        rim = np.where(self.gap < 0, np.exp(-(self.gap / reach) ** 2), np.exp(-(self.gap / (15 + 14 * two + 12 * flash)) ** 2))
        veil = (.05 + .17 * np.clip(two * 1.6 - .5, 0, 1)) * (self.gap < 0) * (1 - .35 * self.deep)       # и ходит волнами по всему фото
        alpha = np.clip((rim * (.62 + .38 * two) + veil + .30 * flash * (self.gap < 0)) * light, 0, 1)
        tone = self.ramp[((self.turn + t * .11 + one * .22 + two * .07) * 512).astype(int) & 511]
        out = np.empty((self.h, self.w, 4), np.uint8)
        out[..., :3] = (tone + (255 - tone) * .45 * flash)[..., ::-1] * alpha[..., None]
        out[..., 3] = alpha * 255
        self.kept = out
        return QImage(out.data, self.w, self.h, self.w * 4, QImage.Format_ARGB32_Premultiplied)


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
        self.photo, self.glow = self.fit(picture), Glow(self.flat.width(), self.flat.height())
        self.t = self.at = 0.0
        self.light, self.goal, self.leaving = 0.0, 1.0, False
        self.floor = self.front = self.cloud = self.dust = None
        self.state, self.last, self.run_ = "run", time.perf_counter(), object()
        self.show()
        self.raise_()
        self.clock.start()
        return True

    def finish(self, front, floor):
        """Готово: front — предмет без фона, floor — как место будет выглядеть. Фон распадётся сам."""
        if self.state != "run" or self.leaving:
            return False
        self.leaving, self.goal = True, 0.0
        self.front, self.floor = self.fit(front), self.fit(floor)    # fit: подложка того же размера, что фото, и на масштабе 150% тоже
        shot = self.photo.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
        p = QPainter(shot)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)      # от фото остаётся один фон
        p.drawPixmap(0, 0, self.front)
        p.end()
        self.ground = QPixmap.fromImage(shot)
        self.ground.setDevicePixelRatio(self.photo.devicePixelRatio())
        token, ratio = self.run_, self.photo.devicePixelRatio()

        def work():
            try:
                cloud = Cloud(shot, ratio, DUST)
                cloud.hollow = True
                self.made.emit(token, ("cloud", cloud))
            except Exception:
                self.made.emit(token, ("cloud", None))
        threading.Thread(target=work, daemon=True).start()
        return True

    def take(self, token, what):
        if token is not self.run_:
            return
        _, thing = what
        if thing is None:
            self.end()
        else:
            self.cloud = thing

    def stop(self):
        """Остановили или не вышло: сияние гаснет, фото остаётся."""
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
        dt, self.last = min(.04, now - self.last), now         # программа задумалась — свет не прыгает, а продолжает с того же места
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
        self.update(self.flat.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN).toAlignedRect())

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
                top = cloud.deep / ratio                        # куда волна не дошла, фон лежит чётким
                if top:
                    whole = self.ground.devicePixelRatio()
                    p.drawPixmap(QRectF(spot.x(), spot.y(), self.flat.width(), top), self.ground,
                                 QRectF(0, 0, self.ground.width(), top * whole))
                p.drawImage(QRectF(spot.x() - SIDE, spot.y() - UP, cloud.w / ratio, cloud.h / ratio), self.dust)
            p.drawPixmap(spot, self.front)                      # предмет стоит впереди дыма
            return p.end()
        p.drawPixmap(spot, self.photo)
        self.shine(p)
        p.end()

    def shine(self, p):
        """Мягкое сияние и поверх него тонкая яркая кромка тех же цветов."""
        done = self.leaving and self.cloud is not False
        flash = soft(1 - self.light) * soft(self.light * 3) if done else 0.0
        light = soft(self.light * 1.8) if done else soft(self.light)
        flat = self.flat
        image = self.glow.frame(self.at, light, flash)
        p.drawImage(QRectF(flat.left() - MARGIN, flat.top() - MARGIN, image.width() * STEP, image.height() * STEP), image)
        wheel = QConicalGradient(flat.center(), -self.at * 40)
        for n, tone in enumerate(TONES):
            wheel.setColorAt(n / (len(TONES) - 1), QColor(tone).lighter(118))
        p.setBrush(Qt.NoBrush)
        for wide, strong in ((5.0, .28), (2.0, .95)):
            p.setOpacity(light * strong)
            p.setPen(QPen(wheel, wide))
            p.drawRoundedRect(flat.adjusted(.5, .5, -.5, -.5), ROUND, ROUND)
        p.setOpacity(1)
