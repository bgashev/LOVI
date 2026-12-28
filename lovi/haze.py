"""«Дымка»: удалённое тает снизу вверх и уходит дымком. Одна на всю программу.

puff() — просто растворить кусок экрана, когда список сам умеет смыкаться. remove() — растворить и сомкнуть соседей за него.

Приём тот же, что у сообщений в мессенджерах: снимок распадается на точки, у каждой своё время и свой путь. Всё, что
можно, посчитано заранее, на кадр остаётся сложение массивов. Точки, до которых волна не дошла, стоят на своих местах,
поэтому подмена живого снимком не видна."""
import time

from .lazynp import np
from PySide6.QtCore import QEasingCurve, QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QRegion, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QWidget

from .pace import tune
from .widgets import animate, reduced_motion

SPAN = .8                     # с: за сколько волна проходит снизу доверху
QUICK = 1.9                   # в списках, где убирают часто, — вдвое быстрее
SIDE, UP, LOW = 70, 150, 30   # сколько места дыму вокруг снимка
MOST, AREA = 60_000, 400_000   # точек и пикселей; у большого виджета точка крупнее


def field(x, y, seed=0):
    """Плавный шум 0…1 в точках (x, y)."""
    table = np.random.default_rng(seed).random((64, 64), dtype=np.float32)
    a, b = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - a, y - b
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    at = lambda i, j: table[(b + j) & 63, (a + i) & 63]
    return ((at(0, 0) * (1 - u) + at(1, 0) * u) * (1 - v) + (at(0, 1) * (1 - u) + at(1, 1) * u) * v).astype(np.float32)


class Cloud:
    """Точки одного снимка. frame(секунда) → QImage с полями вокруг или None, когда всё растаяло."""

    hollow = False                # нетронутый верх рисует сам хозяин (из чёткой картинки): в кадр его не кладём

    def __init__(self, shot, ratio, area=AREA):
        extra = (shot.width() * shot.height() / area) ** .5
        if extra > 1:                                              # огромный виджет: снимок чуть мельче, зато кадры не теряются
            shot, ratio = shot.scaled(round(shot.width() / extra), round(shot.height() / extra), Qt.IgnoreAspectRatio, Qt.SmoothTransformation), ratio / extra
        image = shot.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        w, h = image.width(), image.height()
        source = np.frombuffer(image.constBits(), np.uint32).reshape(h, image.bytesPerLine() // 4)[:, :w]
        cell = max(1, round(ratio * 1.2))
        while (w // cell) * (h // cell) > MOST:
            cell += 1
        ys, xs = np.mgrid[0:h // cell * cell:cell, 0:w // cell * cell:cell].reshape(2, -1)
        there = (source[ys, xs] >> 24) + (source[ys + cell - 1, xs + cell - 1] >> 24) > 0          # пустые углы не считаем
        ys, xs = ys[there], xs[there]
        rng = np.random.default_rng(5)
        a, b, k = rng.random((3, len(xs)), dtype=np.float32)
        x, y = xs.astype(np.float32) / ratio, ys.astype(np.float32) / ratio
        wait = ((1 - y / (h / ratio)) * .82 + field(x / 26, y / 26) * .16 + a * .04) * SPAN
        order = np.argsort(wait, kind="stable")                    # бледные рисуем первыми, плотные ложатся поверх
        xs, ys, x, y, wait, a, b, k = (v[order] for v in (xs, ys, x, y, wait, a, b, k))
        self.wait, self.life = wait, .95 + k * .45
        far = (.25 + a * a) * 16
        self.dx, self.dy = np.cos(b * 6.2832) * far * ratio, np.sin(b * 6.2832) * far * ratio
        self.sway, self.wave = field(x / 38, y / 38, 1) * 6.2832, y / 30
        self.rise = (78 + 46 * k) * ratio
        self.ratio, self.cell = ratio, cell
        self.left, self.top = round(SIDE * ratio), round(UP * ratio)
        self.w, self.h = w + 2 * self.left, h + self.top + round(LOW * ratio)
        self.x, self.y = xs + self.left, ys + self.top
        bytes_ = source.view(np.uint8).reshape(h, w, 4) if source.flags["C_CONTIGUOUS"] else np.ascontiguousarray(source).view(np.uint8).reshape(h, w, 4)
        self.subs = [(i + j * self.w, i + j, bytes_[ys + j, xs + i].copy()) for j in range(cell) for i in range(cell)]
        self.long = float((wait + self.life).max())
        # сверху долго стоит нетронутый кусок: его копируем целиком, а не по точкам. calm[n] — когда тронется что-то из первых n+1 рядов
        row = np.full(max(1, h // cell), 99.0, np.float32)
        np.minimum.at(row, ys // cell, wait)
        self.calm, self.source = np.minimum.accumulate(row), bytes_.copy()

    def frame(self, t):
        if t >= self.long:
            return None
        out = np.zeros((self.h * self.w, 4), np.uint8)
        begun = int(np.searchsorted(self.wait, t))                 # дальше ещё никто не тронулся
        rows = int(np.searchsorted(-self.calm, -t, "right"))                 # столько рядов сверху ещё целы
        deep = self.deep = rows * self.cell
        if deep and not self.hollow:
            out.reshape(self.h, self.w, 4)[self.top:self.top + deep, self.left:self.left + self.source.shape[1]] = self.source[:deep]
        rest = begun + np.flatnonzero(self.y[begun:] >= self.top + deep) if deep else slice(begun, None)
        still = self.y[rest] * self.w + self.x[rest]
        p = np.minimum((t - self.wait[:begun]) / self.life[:begun], 1)
        some = np.flatnonzero(p < .98)
        p = p[some]
        e = 1 - (1 - p) ** 2.2
        px = self.x[some] + self.dx[some] * e + (np.sin(self.sway[some] + p * 2.6) * 30 + np.sin(self.wave[some] + p * 5) * 9) * p * self.ratio
        py = self.y[some] + self.dy[some] * e - (self.rise[some] * p + 10 * self.ratio) * p
        px, py = px.astype(np.int32), py.astype(np.int32)
        fine = (px >= 0) & (px < self.w - self.cell) & (py >= 0) & (py < self.h - self.cell)
        some, p, at = some[fine], p[fine], (py * self.w + px)[fine]
        fade = np.clip((1 - p) / .7, 0, 1)
        fade = (fade * fade * (3 - 2 * fade) * 256).astype(np.uint16)[:, None]
        small = p > .5                                              # к концу точка мельчает
        for shift, corner, colour in self.subs:
            pick = slice(None) if corner == 0 else ~small
            out[at[pick] + shift] = (colour[some[pick]] * fade[pick]) >> 8
            out[still + shift] = colour[rest]
        self.kept = out                                             # картинка смотрит в этот массив
        return QImage(out.data, self.w, self.h, self.w * 4, QImage.Format_ARGB32_Premultiplied)


class Haze(QWidget):
    """Дымок поверх окна (host) или прямо на рабочем столе (host=None). box — где стоял снимок."""

    def __init__(self, host, shot, box, done=None, quick=False, above=False):
        flags = Qt.FramelessWindowHint | Qt.Tool | (Qt.WindowStaysOnTopHint if above else Qt.WindowStaysOnBottomHint) | Qt.NoDropShadowWindowHint | Qt.WindowTransparentForInput
        super().__init__(host, Qt.Widget if host is not None else flags)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        if host is None:
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        ratio = shot.devicePixelRatio()
        self.cloud, self.done, self.speed = Cloud(shot.toImage(), ratio), done, QUICK if quick else 1.0
        self.at, self.last = 0.0, time.perf_counter()
        self.picture = self.cloud.frame(0.0)
        self.setGeometry(QRect(box.topLeft() - QPoint(SIDE, UP), box.size()).adjusted(0, 0, 2 * SIDE, UP + LOW))
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.step)
        self.show()
        if host is not None:
            self.raise_()
        self.timer.start()

    @classmethod
    def over(cls, host, shot, box, done=None, quick=False, above=False):
        """None — человек просил поменьше движения или снимать нечего."""
        return None if reduced_motion() or shot.isNull() or shot.width() < 8 else cls(host, shot, box, done, quick, above)

    def step(self):
        now = time.perf_counter()
        self.at, self.last = self.at + min(.04, now - self.last) * self.speed, now
        self.picture = self.cloud.frame(self.at)
        if self.picture is None:
            self.timer.stop()
            self.hide()
            self.deleteLater()
            return self.done() if self.done else None
        self.update()

    def paintEvent(self, _):
        if self.picture is None:
            return
        p = QPainter(self)
        ratio = self.cloud.ratio
        p.drawImage(QRectF(0, 0, self.cloud.w / ratio, self.cloud.h / ratio), self.picture)
        p.end()


def seen_part(widget, rect):
    """Что из rect видно на самом деле: уехавшее за край списка не дымит."""
    return QRectF(rect).toAlignedRect().intersected(widget.visibleRegion().boundingRect())


def clear_shot(widget, box):
    """Снимок без подложки: только то, что виджет нарисовал сам. Обычный grab заливает фон, и круглое тает квадратом."""
    ratio = widget.devicePixelRatioF()
    shot = QPixmap(round(box.width() * ratio), round(box.height() * ratio))
    shot.setDevicePixelRatio(ratio)
    shot.fill(Qt.transparent)
    widget.render(shot, QPoint(), QRegion(box), QWidget.DrawChildren)
    return shot


def puff(widget, rect=None, quick=False, above=False, clear=False):
    """Растворить кусок widget. Звать до того, как он исчезнет. None — растворять нечего или движения не просили.

    above — окошко тесное (Dock): дым идёт поверх экрана, а не внутри окна."""
    if reduced_motion() or not widget.isVisible() or widget.window().isMinimized():
        return None
    box = seen_part(widget, widget.rect() if rect is None else rect)
    if box.width() < 8 or box.height() < 8:
        return None
    host = widget.window()
    shot = clear_shot(widget, box) if clear else widget.grab(box)
    if above:
        return Haze.over(None, shot, QRect(widget.mapToGlobal(box.topLeft()), box.size()), quick=quick, above=True)
    return Haze.over(host, shot, QRect(widget.mapTo(host, box.topLeft()), box.size()), quick=quick)


class Cover(QWidget):
    """Пока удалённое тает, список под ним уже перестроен. Прикрываем его прежним видом с пустым местом, а потом смыкаем."""

    def __init__(self, area, region, hole, tone, rows, quick):
        host = area.window()
        super().__init__(host)
        self.area, self.region, self.hole, self.tone, self.rows = area, region, hole.translated(-region.topLeft()), QColor(tone), rows
        self.old, self.new, self.t, self.quick = area.grab(region), None, 0.0, quick
        self.setGeometry(QRect(area.mapTo(host, region.topLeft()), region.size()))
        self.show()
        self.raise_()

    def start(self, step):
        """step — на сколько сомкнутся строки."""
        self.step_ = step
        QTimer.singleShot(150 if self.quick else 430, self, self.close_up)

    def close_up(self):
        if not self.area.isVisible():
            return self.finish()
        self.new = self.area.grab(self.region)
        animate(self, 0.0, 1.0, 220 if self.quick else 340, self.go, QEasingCurve.InOutCubic, self.finish)

    def go(self, t):
        self.t = t
        self.update()

    def finish(self):
        self.hide()
        self.deleteLater()

    def mousePressEvent(self, _):
        self.finish()                        # человек не хочет ждать

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), self.tone)
        around = QRegion(self.rect()) - QRegion(self.hole)
        if self.new is None:
            p.setClipRegion(around)
            p.drawPixmap(0, 0, self.old)
        elif self.rows:                      # строки снизу подъезжают, верх стоит
            top = self.hole.top()
            p.setClipRect(QRect(0, 0, self.width(), top))
            p.drawPixmap(0, 0, self.new)
            p.setClipRect(QRect(0, top, self.width(), self.height() - top))
            p.drawPixmap(0, round((1 - self.t) * self.step_), self.new)
        else:                                # плитки: прежний порядок перетекает в новый
            p.setOpacity(self.t)
            p.drawPixmap(0, 0, self.new)
            p.setOpacity(1 - self.t)
            p.setClipRegion(around)
            p.drawPixmap(0, 0, self.old)
        p.end()


def remove(widget, rect, act, rows=True, gap=6, quick=False, tone=None):
    """Убрать строку или плитку: rect тает, act() меняет список, соседи занимают место. Работает и без движения — тогда просто act()."""
    box = seen_part(widget, rect) if widget.isVisible() else QRect()
    if reduced_motion() or box.width() < 8 or box.height() < 8:
        return act()
    area = widget
    while area.parentWidget() is not None and not area.isWindow():
        if isinstance(area.parentWidget(), QAbstractScrollArea):
            break
        area = area.parentWidget()
    area = area if isinstance(area.parentWidget(), QAbstractScrollArea) else widget
    hole = QRect(widget.mapTo(area, box.topLeft()), box.size())
    bar = area.parentWidget().verticalScrollBar() if area is not widget else None
    was = bar.value() if bar else 0
    if tone is None:                         # фон — то, что видно между строками
        spot = widget.mapTo(widget.window(), QPoint(box.center().x(), min(box.bottom() + max(1, gap // 2), widget.visibleRegion().boundingRect().bottom())))
        tone = widget.window().grab(QRect(spot, spot)).toImage().pixelColor(0, 0)
    cover = Cover(area, area.visibleRegion().boundingRect(), hole, tone, rows, quick)
    puff(widget, rect, quick)
    act()
    if bar and bar.value() != was:           # список прокрутился сам: ехать на высоту строки уже неверно
        cover.rows = False
    cover.start(QRectF(rect).height() + gap)
