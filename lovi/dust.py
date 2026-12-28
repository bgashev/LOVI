"""Рассыпание в пыль: снимок любой части экрана распадается на крупинки, и их уносит.

Своя реализация на numpy: всё считается сразу для всех крупинок, поэтому кадр стоит пару миллисекунд."""
from .lazynp import np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage

LIFE, WAVE = .85, .55       # секунд живёт крупинка; за сколько волна проходит картинку
MARGIN = 46                 # поле вокруг, куда крупинки разлетаются
MOST = 15000


class Dust:
    """image — снимок (с devicePixelRatio), at — где его левый верхний угол."""
    whole = LIFE + WAVE + .12

    def __init__(self, image, at, seed=None):
        rnd = np.random.default_rng(seed)
        self.ratio = image.devicePixelRatio() or 1.0
        image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        w, h = image.width(), image.height()
        raw = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())[:, :w * 4].reshape(h, w, 4)
        self.side = max(1, round(self.ratio), int(np.ceil(np.sqrt(w * h / MOST))))
        grain = raw[self.side // 2::self.side, self.side // 2::self.side]
        ys, xs = np.nonzero(grain[..., 3] > 8)
        self.colour = grain[ys, xs].astype(np.float32)
        self.x, self.y = xs.astype(np.float32) * self.side, ys.astype(np.float32) * self.side
        n, k = len(xs), self.ratio
        self.wait = self.x / max(1, w) * WAVE + rnd.random(n, np.float32) * .12
        turn = rnd.random(n, np.float32) * 2 * np.pi
        fast = (18 + 74 * rnd.random(n, np.float32) ** 2) * k
        self.vx, self.vy = np.cos(turn) * fast + 26 * k, np.sin(turn) * fast * .8 - 16 * k
        self.curl = rnd.random(n, np.float32) * 2 * np.pi
        self.life = LIFE * (.55 + .45 * rnd.random(n, np.float32))
        self.pad = round(MARGIN * k)
        self.size = h + 2 * self.pad, w + 2 * self.pad
        self.at, self.t = QPointF(at), 0.0
        self.kept = None

    @property
    def done(self):
        return self.t >= self.whole

    def step(self, d):
        self.t += d

    def frame(self):
        """Кадр прямо сейчас: прозрачная картинка с крупинками."""
        high, wide = self.size
        out = np.zeros((high, wide, 4), np.uint8)
        age = np.maximum(0.0, self.t - self.wait)
        live = age < self.life
        age = age[live]
        share = age / self.life[live]
        go = age * (1.6 - .6 * share)              # рвутся с места и тормозят
        swirl = np.sin(self.curl[live] + age * 6) * share * 7 * self.ratio
        x = (self.x[live] + self.vx[live] * go + swirl).astype(np.int32) + self.pad
        y = (self.y[live] + self.vy[live] * go - 40 * self.ratio * age * age).astype(np.int32) + self.pad
        fade = (1 - share ** 1.6)[:, None]
        colour = (self.colour[live] * fade).astype(np.uint8)
        side = np.where(share > .55, max(1, self.side - 1), self.side)       # к концу мельчают
        for a in range(self.side):
            for b in range(self.side):
                ok = (side > a) & (side > b) & (x + b >= 0) & (x + b < wide) & (y + a >= 0) & (y + a < high)
                out[y[ok] + a, x[ok] + b] = colour[ok]
        self.kept = out                            # QImage не копирует буфер
        image = QImage(out.data, wide, high, wide * 4, QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(self.ratio)
        return image

    def paint(self, p):
        image = self.frame()
        margin = self.pad / self.ratio
        p.drawImage(self.at - QPointF(margin, margin), image)

    def rect(self):
        high, wide = self.size
        margin = self.pad / self.ratio
        return QRectF(self.at.x() - margin, self.at.y() - margin, wide / self.ratio, high / self.ratio)
