"""Общее для «Мозаики», «Фильтра» и «Сборки»: клетки, цвет, плавный ход,
список с мягкими краями и итог. Сцены нарисованы в клетке 936×640."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QWidget

from .parts import font
from .typeface import display
from .widgets import T, WINDOW, button, window_shape

W, H, MID = 936, 640, 468
BAD = "#E5484D"
COLORS = {"img": ("#ffb25c", "#c2415a"), "vid": ("#7a5cff", "#2b1150"),
          "aud": ("#2fc9a0", "#14606e"), "pdf": ("#4f9dff", "#173a7a")}
KIND_NAMES = {"img": "фото", "vid": "видео", "aud": "звук", "pdf": "PDF"}

CY = 350                       # середина списка
LEFT, RIGHT, WIDE, HIGH = 58, 618, 260, 76
STEP = 88                      # шаг, пока карточек три и меньше
OFFSET, ALPHA = (0, 87, 156, 205), (1.0, .74, .27, 0.0)
BLUR, SCALE = (0, .7, 5, 11), (1.0, .955, .87, .8)


# --- числа и цвета -----------------------------------------------------------
def clamp(x, low=0.0, high=1.0):
    return min(max(x, low), high)


def mix(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease(t):
    return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def out(t):
    return 1 - (1 - t) ** 3


def back(t):
    return max(1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2, 0.0)


def frac(x):
    return x - math.floor(x)


def noise(i):
    return frac(math.sin(i * 127.1) * 43758.5453)


def damp(value, goal, speed, dt):
    return value + (goal - value) * (1 - math.exp(-speed * dt))


def track(d, keys):
    """Плавное значение по расстоянию до середины списка."""
    x = min(abs(d), len(keys) - 1.001)
    i = int(x)
    return mix(keys[i], keys[i + 1], smooth(x - i))


def color(name, alpha=1.0):
    item = QColor(T.get(name, name)) if isinstance(name, str) else QColor(name)
    item.setAlphaF(clamp(alpha) * item.alphaF())
    return item


def blend(a, b, t):
    """Смесь двух цветов напрямую."""
    t = clamp(t)
    a, b = color(a), color(b)
    return QColor.fromRgbF(mix(a.redF(), b.redF(), t), mix(a.greenF(), b.greenF(), t),
                           mix(a.blueF(), b.blueF(), t))


def around(a, b, t):
    """Смесь по цветовому кругу: между синим и коралловым без серой грязи."""
    t = clamp(t)
    x, y = color(a), color(b)
    if x.hslSaturationF() < .25 or y.hslSaturationF() < .25:
        return blend(x, y, t)
    turn = (y.hslHueF() - x.hslHueF() + .5) % 1 - .5
    return QColor.fromHslF((x.hslHueF() + turn * t) % 1,
                           clamp(mix(x.hslSaturationF(), y.hslSaturationF(), t)),
                           clamp(mix(x.lightnessF(), y.lightnessF(), t)))


# --- подписи -----------------------------------------------------------------
def clock(seconds):
    value = max(1, round(seconds))
    return f"{value // 60} мин {value % 60:02d} с" if value >= 60 else f"{value} с"


def weight(size):
    if size >= 1073741824:
        return f"{size / 1073741824:.2f}".replace(".", ",") + " ГБ"
    if size >= 1048576:
        value = size / 1048576
        return (f"{value:.1f}".replace(".", ",") if value < 400 else f"{value:.0f}") + " МБ"
    return f"{max(round(size / 1024), 1)} КБ"


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


# --- рисование ---------------------------------------------------------------
def text(p, value, x, y, size, ink, bold=True, align="center", room=None, big=False):
    """Строка, отцентрованная по вертикали в точке (x, y)."""
    p.setFont(display(size) if big else font(size, bold))
    metrics = QFontMetricsF(p.font())
    if room and metrics.horizontalAdvance(value) > room:
        value = metrics.elidedText(value, Qt.ElideRight, room)
    width = metrics.horizontalAdvance(value)
    left = x - width / 2 if align == "center" else x - width if align == "right" else x
    p.setPen(ink)
    p.drawText(QPointF(left, y + (metrics.ascent() - metrics.descent()) / 2), value)
    return width


def box(p, x, y, w, h, r, fill=None, line=None, thick=1.5):
    p.setBrush(fill if fill is not None else Qt.NoBrush)
    p.setPen(QPen(line, thick) if line is not None else Qt.NoPen)
    r = min(r, w / 2, h / 2)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def shape(x, y, w, h, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def tick(p, x, y, size, ink, progress=1.0):
    a, b = clamp(progress * 2), clamp(progress * 2 - 1)
    path = QPainterPath(QPointF(x - size * .4, y))
    path.lineTo(x - size * .4 + size * .28 * a, y + size * .28 * a)
    if b:
        path.lineTo(x - size * .12 + size * .55 * b, y + size * .28 - size * .55 * b)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ink, size * .16, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


def glow(p, x, y, radius, ink, alpha):
    if alpha <= .004:
        return
    light = QRadialGradient(x, y, radius)
    light.setColorAt(0, color(ink, alpha))
    light.setColorAt(1, color(ink, 0))
    p.fillRect(QRectF(x - radius, y - radius, radius * 2, radius * 2), light)


def tile(p, x, y, size, ink, turn=0.0, squeeze=1.0):
    """Клетка мозаики: скруглённый квадратик, повёрнутый и «перевернувшийся»."""
    if size <= .4 or ink.alpha() < 3:
        return
    p.save()
    p.translate(x, y)
    if turn:
        p.rotate(math.degrees(turn))
    if squeeze != 1.0:
        p.scale(squeeze, 1)
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    p.drawRoundedRect(QRectF(-size / 2, -size / 2, size, size), size * .27, size * .27)
    p.restore()


def badge(p, kind, label, x, y, size, accent=False):
    if accent:
        box(p, x, y, size, size, size * .3, color("ac"))
    else:
        fill = QLinearGradient(x, y, x + size, y + size)
        fill.setColorAt(0, QColor(COLORS[kind][0]))
        fill.setColorAt(1, QColor(COLORS[kind][1]))
        box(p, x, y, size, size, size * .3, fill)
    text(p, label, x + size / 2, y + size / 2, max(8, int(size * .25)),
         color("on") if accent else QColor("#FFFFFF"), room=size - 4)


def blurred(image, amount):
    """Мягкое размытие: картинку несколько раз уменьшают и возвращают в размер."""
    if amount < .3:
        return image
    goal = 1 + amount * .75
    small, done = image, 1.0
    while done < goal - .01:
        step = min(goal / done, 2.0)
        done *= step
        small = small.scaled(max(round(image.width() / done), 1), max(round(image.height() / done), 1),
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    while small.width() * 2 < image.width():
        small = small.scaled(small.width() * 2, small.height() * 2,
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small


def soft_copy(image, amount):
    """Та же сила, что у blurred(image, amount), но гауссом: без ступенек и квадратиков."""
    return gaussian(image, 1.9 * (1 + amount * .75))


def gaussian(image, radius):
    """Честное гауссово размытие без ступенек, для картинок, что рисуются один раз.
    radius — в пикселях самой картинки; края считаются прозрачными, поэтому рисуйте с запасом."""
    if radius < .5:
        return image
    from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene
    ratio = image.devicePixelRatio()
    flat = QImage(image)
    flat.setDevicePixelRatio(1)
    pad = int(radius * 1.5) + 2 if not flat.hasAlphaChannel() else 0
    if pad:  # непрозрачная картинка: края продлеваем, иначе к ним размытие светлеет
        wide = QImage(flat.width() + 2 * pad, flat.height() + 2 * pad, QImage.Format_RGB32)
        q = QPainter(wide)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = flat.width(), flat.height()
        q.drawImage(pad, pad, flat)
        q.drawImage(QRectF(pad, 0, w, pad), flat.copy(0, 0, w, 1))
        q.drawImage(QRectF(pad, pad + h, w, pad), flat.copy(0, h - 1, w, 1))
        q.drawImage(QRectF(0, 0, pad, h + 2 * pad), wide.copy(pad, 0, 1, h + 2 * pad))
        q.drawImage(QRectF(pad + w, 0, pad, h + 2 * pad), wide.copy(pad + w - 1, 0, 1, h + 2 * pad))
        q.end()
        flat = wide
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(QPixmap.fromImage(flat))
    effect = QGraphicsBlurEffect()
    effect.setBlurHints(QGraphicsBlurEffect.QualityHint)
    effect.setBlurRadius(radius)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    out = QImage(flat.width() - 2 * pad, flat.height() - 2 * pad, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    whole = QRectF(0, 0, flat.width() - 2 * pad, flat.height() - 2 * pad)
    scene.render(p, whole, QRectF(pad, pad, whole.width(), whole.height()))
    p.end()
    scene.clear()
    out.setDevicePixelRatio(ratio)
    return out


def layer(width, height, ratio, paint):
    """Рисует в прозрачную картинку с запасом по плотности."""
    image = QImage(max(round(width * ratio), 1), max(round(height * ratio), 1),
                   QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                     | QPainter.SmoothPixmapTransform)
    p.scale(ratio, ratio)
    paint(p)
    p.end()
    return image


class Eased:
    """Показанный ход: только вперёд и без рывков, как бы редко ни приходил настоящий."""

    def __init__(self):
        self.show, self.speed, self.clock, self.rate = 0.0, 0.0, 0.0, 0.0
        self.seen, self.heard = 0.0, 0.0

    def advance(self, dt, real, done, floor=.8):
        """floor — с какой скоростью (долей в секунду) доигрывать готовое."""
        self.clock += dt
        if real > self.seen:
            self.seen, self.heard = real, self.clock
            self.rate = real / max(self.clock, .6)
        if done:
            lead, top = 1.0, max(floor, self.rate * 2.5)
            want = max((lead - self.show) * 5, floor * .5)
        else:
            rate = max(self.rate, .012)
            # чуть вперёд настоящего, но недалеко: пауза не должна выглядеть зависанием
            lead = min(max(self.seen + min(rate * 1.2, .12), min(self.clock * .02, .05)), .99)
            top = max(rate * 2.5, .05)
            want = max((lead - self.show) * 1.1, 0.0)
        self.speed = damp(self.speed, min(want, top), 3 if not done else 8, dt)
        self.show = max(self.show, min(lead, self.show + self.speed * dt))
        if done and self.show > .995:
            self.show = 1.0


class ListStage(QWidget):
    """Экран хода работы: список едет пружиной и тает по краям, потом итог.

    Наследник описывает карточки (pair), эффект между ними (effect), шапку и итог."""

    settled = Signal()  # всё доиграно, итог на экране

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.units = []
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.cancel_btn = button("Отменить", "soft")
        self.again_btn = button("Ещё файлы", "soft")
        for item in (self.cancel_btn, self.again_btn):
            item.setParent(self)
            item.hide()
        self.row = []  # [(кнопка, ширина)] под итогом
        self.clear_run()

    def clear_run(self):
        self.timer.stop()
        self.units, self.cards = [], []
        self.clock, self.flow, self.over = 0.0, 0.0, -1
        self.index, self.scroll, self.drift = 0, 0.0, 0.0
        self.shown, self.eta, self.end, self.report = 0.0, None, None, None
        self.took, self.began, self.hot = 0.0, 0.0, []

    def reset(self):
        self.clear_run()
        for item in (self.cancel_btn, self.again_btn, *(b for b, _ in self.row)):
            item.hide()
        self.unsetCursor()

    def run(self, units):
        self.reset()
        self.units = units
        self.cards = [{"ease": Eased(), "done": False, "glow": 0.0, "since": 0.0} for _ in units]
        self.began = self.last = time.monotonic()
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.show()
        self.layout_buttons()
        self.show()
        self.timer.start(16)

    def work_done(self):
        """Настоящая работа закончена: засекаем время для итога."""
        self.took = time.monotonic() - self.began
        self.cancel_btn.hide()

    def recolor(self):
        self.update()

    # --- ход -----------------------------------------------------------------
    def step(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, .05), now
        self.advance(dt)
        self.update()

    def advance(self, dt):
        self.clock += dt
        self.flow += dt
        waiting = sum(u.state in ("done", "fail") and not c["done"]
                      for u, c in zip(self.units, self.cards))
        floor = max(.8, waiting * .7)  # сотня мелочи не должна ехать сто секунд
        count = len(self.units)
        while self.index < count:
            unit, card = self.units[self.index], self.cards[self.index]
            if unit.state == "wait":
                break
            ready = unit.state in ("done", "fail")
            card["ease"].advance(dt, 1.0 if ready else unit.progress, ready, floor)
            if not (ready and card["ease"].show >= 1):
                break
            card["done"] = True
            self.index += 1
            if waiting < 3:
                break
        for i, card in enumerate(self.cards):
            running = i == self.index and self.units[i].state != "wait"
            card["glow"] = damp(card["glow"], 1.0 if running else 0.0, 7, dt)
            if card["done"]:
                card["since"] += dt
        goal = max(min(self.index, count - 1), 0)
        for _ in range(2):  # пружина: список едет мягко
            self.drift += ((goal - self.scroll) * 38 - self.drift * 11) * dt / 2
            self.scroll += self.drift * dt / 2
        weights = [max(getattr(u, "size", 0), 1) for u in self.units]
        done = sum(w * (1.0 if c["done"] else c["ease"].show) for w, c in zip(weights, self.cards))
        self.shown = max(self.shown, done / max(sum(weights), 1))
        passed = time.monotonic() - self.began
        if self.shown > .06 and passed > 2:
            left = passed * (1 - self.shown) / self.shown
            self.eta = left if self.eta is None else damp(self.eta, left, .8, dt)
        if count and self.index >= count:
            if self.end is None:
                self.end = self.clock
                self.took = self.took or time.monotonic() - self.began
            if self.report is None and self.since() >= 0:
                self.finish()
            if self.since() > 1.6:
                self.timer.stop()

    def since(self):
        """Сколько идёт итог; до него — отрицательное."""
        return -9.0 if self.end is None else self.clock - self.end - .8

    def finish(self):
        self.report = self.clock
        self.cancel_btn.hide()
        self.show_buttons()
        self.again_btn.show()
        self.layout_buttons()
        self.settled.emit()

    def show_buttons(self):
        pass

    # --- места ----------------------------------------------------------------
    def frame(self):
        scale = min(self.width() / W, self.height() / H) or 1.0
        return scale, (self.width() - W * scale) / 2, (self.height() - H * scale) / 2

    def spot(self, x, y, w, h):
        scale, left, top = self.frame()
        return QRectF(left + x * scale, top + y * scale, w * scale, h * scale).toRect()

    def layout_buttons(self):
        self.cancel_btn.setGeometry(self.spot(MID - 80, 566, 160, 42))
        row = list(self.row)
        if all(b is not self.again_btn for b, _ in row):
            row.append((self.again_btn, 150))
        row = [(b, w) for b, w in row if not b.isHidden()]
        x = MID - (sum(w for _, w in row) + 10 * (len(row) - 1)) / 2
        for item, width in row:
            item.setGeometry(self.spot(x, 566, width, 44))
            x += width + 10

    def resizeEvent(self, _):
        self.layout_buttons()

    def point(self, position):
        scale, left, top = self.frame()
        return QPointF((position.x() - left) / scale, (position.y() - top) / scale)

    def hit(self, position):
        where = self.point(position)
        return next((i for i, (rect, _) in enumerate(self.hot) if rect.contains(where)), -1)

    def mouseMoveEvent(self, event):
        over = self.hit(event.position()) if self.report is not None else -1
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over >= 0 else Qt.ArrowCursor)
            self.setToolTip("Открыть файл" if over >= 0 else "")
            self.update()

    def mousePressEvent(self, event):
        over = self.hit(event.position()) if self.report is not None else -1
        if over >= 0 and event.button() == Qt.LeftButton:
            self.hot[over][1]()

    # --- рисование -------------------------------------------------------------
    def rows(self):
        """Где какая карточка: (номер, y, прозрачность, размытие, масштаб)."""
        count = len(self.units)
        if count <= 3:
            return [(i, CY + (i - (count - 1) / 2) * STEP, 1.0, 0.0, 1.0) for i in range(count)]
        near = range(max(int(self.scroll) - 3, 0), min(int(self.scroll) + 5, count))
        found = []
        for i in sorted(near, key=lambda i: -abs(i - self.scroll)):
            d = i - self.scroll
            if abs(d) < 2.98:
                found.append((i, CY + math.copysign(track(d, OFFSET), d), track(d, ALPHA),
                              track(d, BLUR), track(d, SCALE)))
        return found

    def row_of(self, index):
        count = len(self.units)
        if count <= 3:
            return CY + (index - (count - 1) / 2) * STEP
        d = index - self.scroll
        return CY + math.copysign(track(d, OFFSET), d)

    def deep(self, p, ratio):
        """Список: дальние карточки целиком тают в размытии, без обрезки."""
        pad = 24
        for i, y, alpha, blur, scale in self.rows():
            if scale == 1.0 and blur == 0 and alpha == 1.0:
                p.save()
                self.pair(p, i, y)
                p.restore()
                continue
            for left in (LEFT, RIGHT):
                def paint(q, i=i, left=left):
                    q.translate(pad - left, pad + HIGH / 2)
                    q.setClipRect(QRectF(left - pad, -HIGH / 2 - pad, WIDE + pad * 2, HIGH + pad * 2))
                    self.pair(q, i, 0)

                image = layer(WIDE + pad * 2, HIGH + pad * 2, ratio, paint)
                image = blurred(image, blur)
                cx = left + WIDE / 2
                wide, high = (WIDE + pad * 2) * scale, (HIGH + pad * 2) * scale
                p.setOpacity(alpha)
                p.drawImage(QRectF(cx - wide / 2, y - high / 2, wide, high), image)
                p.setOpacity(1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        p.fillPath(window_shape(self.rect(), 0 if self.window().isMaximized() else WINDOW["radius"]),
                   color("bg"))
        if not self.units:
            return
        scale, left, top = self.frame()
        p.translate(left, top)
        p.scale(scale, scale)
        ratio = scale * self.devicePixelRatioF()
        leave = 0.0 if self.end is None else clamp((self.clock - self.end - .45) / .75)
        if leave <= 0:
            self.deep(p, ratio)
        elif leave < 1:  # список растворяется
            image = layer(W, H, ratio, lambda q: self.deep(q, ratio))
            p.setOpacity(1 - ease(leave))
            p.drawImage(QRectF(0, -20 * leave, W, H), blurred(image, leave * 12))
            p.setOpacity(1)
        if self.end is None:
            for i, card in enumerate(self.cards):
                if card["glow"] > .02 and (len(self.units) <= 3 or abs(i - self.scroll) < 1.6):
                    p.save()
                    self.effect(p, i, self.row_of(i), card["glow"], card["ease"].show)
                    p.restore()
        self.head(p)
        self.hot = []
        if self.since() >= 0:
            self.summary(p, self.since())

    def head(self, p):
        if self.end is not None:
            enter = clamp((self.clock - self.end) / .6)
            good = any(u.state == "done" for u in self.units)
            title = self.title(good)
            p.setFont(display(36))
            width = QFontMetricsF(p.font()).horizontalAdvance(title)
            x = MID - (width + 62) / 2
            p.save()
            p.translate(x + 24, 96)
            p.scale(back(enter), back(enter))
            p.setPen(Qt.NoPen)
            p.setBrush(color("ac" if good else BAD))
            p.drawEllipse(QPointF(), 24, 24)
            if good:
                tick(p, 0, 1, 24, color("on"), enter)
            else:
                text(p, "✕", 0, 1, 22, color("on"))
            p.restore()
            p.setOpacity(enter)
            text(p, title, x + 62, 96, 36, color("fg"), align="left", big=True)
            p.setOpacity(1)
            return
        text(p, f"{int(self.shown * 100)}%", MID, 80, 54, color("fg"), big=True)
        text(p, self.status(), MID, 124, 15, color("mu"), False)
        box(p, MID - 100, 144, 200, 4, 2, color("ac", .2))
        box(p, MID - 100, 144, max(200 * self.shown, 4), 4, 2, color("ac"))

    def title(self, good):
        return "Готово" if good else "Не вышло"

    def status(self):
        if not self.cancel_btn.isEnabled():
            return "Останавливаю…"
        count = len(self.units)
        lead = f"готово {min(self.index, count)} из {count} · " if count > 1 else ""
        if self.shown > .97:
            return lead + "почти всё"
        if self.eta is None:
            return lead + "прикидываю, сколько ждать"
        return lead + (f"ещё около {clock(self.eta)}" if self.eta > 1.5 else "почти всё")

    def rise(self, p, since, delay, paint):
        """Блок итога выезжает снизу со своей задержкой."""
        k = clamp((since - delay) / .55)
        if not k:
            return
        p.save()
        p.setOpacity(out(k))
        p.translate(0, 28 * (1 - back(k)))
        paint()
        p.restore()

    def tiles_row(self, p, since, y, items):
        """Три крупные цифры: [(подпись, значение, цвет)]."""
        for i, (caption, value, ink) in enumerate(items):
            def paint(i=i, caption=caption, value=value, ink=ink):
                x = 168 + i * 204
                box(p, x, y, 192, 96, 28, color("card"))
                text(p, caption, x + 96, y + 26, 12, color("mu"))
                text(p, value, x + 96, y + 63, 27 if len(value) <= 8 else 20, color(ink),
                     room=180, big=True)

            self.rise(p, since, i * .08, paint)

    def bars(self, p, y, was, now, count, label, note, better):
        """«Было» и «Стало» с долей разницы."""
        box(p, 168, y, 600, 106, 28, color("card"))
        big = max(was, now, 1)
        for caption, value, ink, line in (("Было", was, "soft", y + 30), ("Стало", now, "ac", y + 62)):
            text(p, caption, 192, line, 12, color("mu"), align="left")
            box(p, 244, line - 7, 292, 14, 7, color("soft", .45))
            box(p, 244, line - 7, max(14, 292 * value / big * count), 14, 7, color(ink))
            text(p, weight(value), 548, line, 13, color("fg"), align="left", room=92)
        box(p, 650, y + 22, 100, 36, 18, color("ok" if better else "ac", .2))
        text(p, label, 700, y + 40, 15, color("ok" if better else "ac"))
        text(p, note, MID - 12, y + 88, 12, color("mu"))

    def chip(self, p, x, y, w, kind, mark, title, sub, action):
        """Плашка в итоге; если есть действие, по ней можно щёлкнуть."""
        live = action is not None
        over = live and len(self.hot) == self.over
        box(p, x, y, w, 52, 20, color("card"), color("ac") if over else None)
        badge(p, kind, mark, x + 9, y + 9, 34, True)
        text(p, title, x + 52, y + 18, 13, color("fg"), align="left", room=w - 60)
        text(p, sub, x + 52, y + 36, 11, color("mu"), align="left", room=w - 60)
        if live:
            self.hot.append((QRectF(x, y, w, 52), action))
