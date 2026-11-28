"""«Сборка»: пока тяжёлый файл качается, обложка складывается из прилетающих клеток.
Сколько скачано, столько и видно. Быстрые загрузки эту сцену не открывают."""
import math
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from . import comet
from .mosaic import (H, MID, W, Eased, around, blurred, box, clamp, clock, color, ease,
                     frac, glow, layer, mix, noise, out, shape, smooth, text, tile, track, weight)
from .parts import font
from .widgets import T, WINDOW, button, window_shape

WARM = 1.0    # секунд меряем скорость, прежде чем решить
LONG = 3.0    # сцена нужна, только если качать ещё дольше
SINGLE = (168, 170, 600, 338, 24)
LIST = (198, 168, 540, 304, 24)
CELL = 37.5   # сторона клетки: кадр 600×338 даёт сетку 16×9
FLY = .085    # доля хода, за которую клетка долетает
SITES = {"YouTube": "#ff4343", "VK": "#3d8bff", "Instagram": "#c64bd6", "TikTok": "#25d0c8",
         "Pinterest": "#e0404f", "X": "#9aa4b0", "Facebook": "#4a7cff", "Threads": "#b9b2a8",
         "Reddit": "#ff6a2a", "Vimeo": "#2fb9e8", "SoundCloud": "#ff8a1f", "Telegram": "#2fa5e0"}
OTHER = "#7a8cff"
QUEUE_AT = (0, 150, 282, 392, 478)


def remaining(task, playlist, now=None):
    """Сколько ещё качать в секундах; None — пока неизвестно."""
    if not task.first or task.progress <= 0:
        return None
    if not playlist and task.eta is not None:
        return float(task.eta)
    passed = (now or time.monotonic()) - task.first
    return passed * (1 - task.progress) / task.progress


def worth(task, playlist):
    """Пора ли открывать сцену: скорость измерена, а ждать ещё заметно."""
    if task.status != "run" or task.second or task.stage in comet.MERGING:
        return False
    if not task.first or time.monotonic() - task.first < WARM:
        return False
    left = remaining(task, playlist)
    return left is not None and left > LONG and task.progress < .9


def fitted(pix, width, height, ink):
    """Обложка, заполнившая кадр; без картинки — переход цвета площадки."""
    image = QImage(max(width, 1), max(height, 1), QImage.Format_RGB32)
    p = QPainter(image)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if pix is None or pix.isNull():
        fill = QLinearGradient(0, 0, width, height)
        fill.setColorAt(0, QColor(ink))
        fill.setColorAt(1, QColor(ink).darker(300))
        p.fillRect(image.rect(), fill)
    else:
        k = max(width / pix.width(), height / pix.height())
        wide, high = pix.width() * k, pix.height() * k
        p.drawPixmap(QRectF((width - wide) / 2, (height - high) / 2, wide, high), pix,
                     QRectF(pix.rect()))
    p.end()
    return image


def dimmed(image):
    """Приглушённая подложка: размытая, почти бесцветная и тёмная."""
    small = image.scaledToWidth(36, Qt.SmoothTransformation)
    soft = small.scaled(image.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    grey = soft.convertToFormat(QImage.Format_Grayscale8)
    p = QPainter(soft)
    p.setOpacity(.45)
    p.drawImage(0, 0, grey)
    p.setOpacity(1)
    p.fillRect(soft.rect(), QColor(0, 0, 0, 115))
    p.end()
    return soft


class Scene(QWidget):
    leave = Signal()  # пора показывать то, что под сценой

    def __init__(self, panel, task, poster, site, items=()):
        """poster — обложка в окне выбора; items — [(номер, название, картинка)] плейлиста."""
        super().__init__(panel)
        self.cancel_btn = button("Отменить", "soft", task.stop)
        self.cancel_btn.setParent(self)
        self.task, self.poster, self.site = task, poster, site
        self.items = list(items)
        self.ink = SITES.get(site, OTHER)
        self.eased, self.shown = Eased(), 0.0
        self.t, self.since, self.flow = 0.0, 0.0, 0.0
        self.leaving, self.quick = None, False
        self.finished = False
        self.landing = None  # куда улетать, если обложка в окне переехала
        self.scroll, self.drift = float(self.current()), 0.0
        self.cache = {}
        self.under = panel.grab()  # окно выбора, которое растает под сценой
        self.home = self.poster_rect()
        # открыли на середине загрузки: мозаика быстро собирает уже скачанное
        self.eased.show = min(self.part(), .98) * .6
        self.eased.clock = time.monotonic() - (task.first or time.monotonic())
        panel.installEventFilter(self)
        self.setGeometry(panel.rect())
        self.last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)
        self.show()
        self.raise_()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(watched.rect())
            if self.leaving is not None:
                self.home = self.poster_rect()
        return False

    # --- что показывать --------------------------------------------------------
    def active(self):
        marks = self.task.marks
        return next((n for n, m in marks.items() if m[0] == "run"), None)

    def current(self):
        """Место текущего ролика в очереди."""
        if not self.items:
            return 0
        n = self.active()
        at = next((i for i, item in enumerate(self.items) if item[0] == n), None)
        if at is not None:
            return at
        step = self.task.step
        return max(min((step[0] if step else 1) - 1, len(self.items) - 1), 0)

    def merging(self):
        task = self.task
        return not self.items and (task.second or task.stage in comet.MERGING)

    def part(self):
        """Доля того, что сейчас собирается на экране."""
        if self.finished:
            return 1.0
        if self.items:
            mark = self.task.marks.get(self.items[self.current()][0])
            return mark[1] if mark else 0.0
        return 1.0 if self.merging() else self.task.progress

    def finish(self):
        """Файл готов: доигрываем мозаику и уходим."""
        if not self.finished:
            self.finished = True
            self.cancel_btn.hide()

    def drop(self):
        """Отмена или ошибка: уходим сразу."""
        if self.leaving is None:
            self.quick = True
            self.go()

    def go(self):
        self.leaving = 0.0
        self.timer.start(16)
        self.cancel_btn.hide()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.home = self.poster_rect()
        self.leave.emit()

    def step(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, .05), now
        self.advance(dt)
        self.update()

    def advance(self, dt):
        self.t += dt
        self.flow += dt * (.45 if self.merging() else 1)
        if self.leaving is not None:
            self.leaving += dt
            if self.leaving >= (.45 if self.quick else .9):
                self.timer.stop()
                self.hide()
                self.deleteLater()
            return
        index = self.current()
        if self.items and not self.finished and index != self.cache.get("index", index):
            self.eased = Eased()  # новый ролик собирается с нуля
        self.cache["index"] = index
        done = self.finished or self.merging()
        self.eased.advance(dt, self.part(), done, 1.4)
        total = 1.0 if self.finished else self.task.progress if self.items else self.eased.show
        self.shown = max(self.shown, total) if self.items else total
        for _ in range(2):  # пружина очереди
            self.drift += ((index - self.scroll) * 38 - self.drift * 11) * dt / 2
            self.scroll += self.drift * dt / 2
        if self.finished and self.eased.show >= 1 and self.t > .9:
            self.go()

    # --- места -----------------------------------------------------------------
    def frame(self):
        scale = min(self.width() / W, self.height() / H) or 1.0
        return scale, (self.width() - W * scale) / 2, (self.height() - H * scale) / 2

    def resizeEvent(self, _):
        scale, left, top = self.frame()
        self.cancel_btn.setGeometry(QRectF(left + 398 * scale, top + 578 * scale,
                                           140 * scale, 40 * scale).toRect())

    def poster_rect(self):
        """Где обложка стоит в окне выбора, в клетках сцены."""
        if not isinstance(self.poster, QWidget):  # открыто из «Улова»: переезжать некуда
            return self.stage_rect()
        try:
            spot = (self.landing() if self.landing else
                    QRect(self.poster.mapTo(self.parentWidget(), QPoint()), self.poster.size()))
        except RuntimeError:
            return QRectF(*SINGLE[:4])
        if self.items:
            spot.setHeight(spot.height() - 28)
        scale, left, top = self.frame() if self.width() > 100 else (1.0, 0.0, 0.0)
        return QRectF((spot.x() - left) / scale, (spot.y() - top) / scale,
                      spot.width() / scale, spot.height() / scale)

    def stage_rect(self):
        if self.items:
            return QRectF(*LIST[:4])
        pix = self.cover()
        if pix is not None and not pix.isNull() and pix.width() < pix.height() * 1.15:
            high = SINGLE[3]  # квадратные и вертикальные обложки не обрезаем в полоску
            wide = max(min(high * pix.width() / pix.height(), SINGLE[2]), 220)
            return QRectF(MID - wide / 2, SINGLE[1], wide, high)
        return QRectF(*SINGLE[:4])

    def cover(self):
        if self.items:
            pix = self.items[self.current()][2]()
            if pix is not None and not pix.isNull():
                return pix
        try:
            return self.poster.pix
        except RuntimeError:
            return None

    def pictures(self, rect, ratio):
        """(резкая, приглушённая) обложка в размере кадра; считаются один раз."""
        pix = self.cover()
        wide, high = round(rect.width() * ratio), round(rect.height() * ratio)
        key = (pix.cacheKey() if pix is not None else 0, wide, high)
        if self.cache.get("key") != key:
            sharp = fitted(pix, wide, high, self.ink)
            self.cache.update(key=key, pair=(sharp, dimmed(sharp)))
        return self.cache["pair"]

    # --- рисование ---------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        radius = 0 if self.window().isMaximized() else WINDOW["radius"]
        window = window_shape(self.rect(), radius)
        p.setClipPath(window)
        gone = 0.0 if self.leaving is None else clamp(self.leaving / .45)
        p.setOpacity(1 - ease(gone))
        p.fillPath(window, color("bg"))
        p.setOpacity(1)
        scale, left, top = self.frame()
        p.translate(left, top)
        p.scale(scale, scale)
        ratio = scale * self.devicePixelRatioF()
        enter = clamp(self.t / .8)
        rect = self.stage_rect()
        if self.leaving is None and enter < 1:  # окно выбора тает в размытии
            fade = 1 - smooth(enter * 1.6)
            if fade > 0:
                image = self.under.toImage()
                image.setDevicePixelRatio(1)
                p.setOpacity(fade)
                p.drawImage(QRectF(-left / scale, -top / scale, self.width() / scale,
                                   self.height() / scale), blurred(image, enter * 16))
                p.setOpacity(1)
        seen = smooth((enter - .35) / .65) * (1 - ease(gone))
        if seen >= 1:
            self.scene(p, rect, ratio)
        elif seen > 0:
            image = layer(W, H, ratio, lambda q: self.scene(q, rect, ratio))
            soft = (1 - enter) * 10 if self.leaving is None else gone * 16
            p.setOpacity(seen)
            drop = 24 * (1 - enter) if self.leaving is None else 0
            p.drawImage(QRectF(0, drop, W, H), blurred(image, soft))
            p.setOpacity(1)
        # обложка переезжает из окна выбора на сцену и обратно
        if self.leaving is None and enter < .85:
            self.morph(p, self.home, rect, ease(clamp(self.t / .64)),
                       1 - smooth((enter - .6) / .25), enter > .5, ratio)
        elif self.leaving is not None and not self.quick and self.leaving < .9:
            self.morph(p, rect, self.home, ease(clamp(self.leaving / .72)),
                       1 - smooth((self.leaving - .72) / .18), False, ratio)

    def morph(self, p, a, b, t, alpha, soft, ratio):
        if alpha <= 0:
            return
        spot = QRectF(mix(a.x(), b.x(), t), mix(a.y(), b.y(), t),
                      mix(a.width(), b.width(), t), mix(a.height(), b.height(), t))
        sharp, dim = self.pictures(self.stage_rect(), ratio)
        image = dim if soft else sharp
        k = max(spot.width() / image.width(), spot.height() / image.height())
        wide, high = spot.width() / k, spot.height() / k
        p.save()
        p.setOpacity(alpha)
        p.setClipPath(shape(spot.x(), spot.y(), spot.width(), spot.height(), 24), Qt.IntersectClip)
        p.drawImage(spot, image, QRectF((image.width() - wide) / 2, (image.height() - high) / 2,
                                        wide, high))
        p.restore()

    def tone(self, t):
        return around(self.ink, T["ac"], smooth(t))

    def scene(self, p, rect, ratio):
        show = self.eased.show
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        glow(p, MID, y + h / 2, 470, self.tone(show), .17)
        self.mosaic(p, x, y, w, h, show, ratio)
        if self.t > .5 and show < .96:  # пыль из клеток тянется слева
            for i in range(26):
                u = frac(self.flow * (.22 + noise(i) * .2) + noise(i + 3))
                tile(p, mix(20, x + 20, u), y + h * noise(i + 6) + math.sin(u * 5 + i) * 18,
                     4 + noise(i) * 8, color(self.ink, math.sin(u * math.pi) * .55), u * 5 + i)
        box(p, x, y, w, h, 24, None, color(self.tone(show), .75), 2)
        self.chip(p, x + 14, y + 14)
        self.pill(p, x + w, y + h)
        self.head(p)
        if len(self.items) > 1:
            self.queue(p, ratio)

    def mosaic(self, p, x, y, w, h, show, ratio):
        sharp, dim = self.pictures(QRectF(x, y, w, h), ratio)
        cols, rows = max(round(w / CELL), 4), max(round(h / CELL), 3)
        tw, th = w / cols, h / rows
        sw, sh = sharp.width() / cols, sharp.height() / rows
        flying = []
        p.save()
        p.setClipPath(shape(x, y, w, h, 24), Qt.IntersectClip)
        p.drawImage(QRectF(x, y, w, h), dim)
        for r in range(rows):
            for q in range(cols):
                i = r * cols + q
                at = (q / cols * .62 + noise(i + 2) * .38) * (1 - FLY)
                landed = clamp((show - at) / FLY)
                if landed >= 1:
                    p.drawImage(QRectF(x + q * tw, y + r * th, tw + .6, th + .6), sharp,
                                QRectF(q * sw, r * sh, sw, sh))
                    flash = clamp(1 - (show - at - FLY) / .05)
                    if flash > 0 and show < 1:
                        p.fillRect(QRectF(x + q * tw, y + r * th, tw, th), color("ac", flash * .32))
                elif landed > 0:
                    flying.append((q, r, i, landed))
        p.restore()
        for q, r, i, landed in flying:
            e = out(landed)
            tx, ty = x + q * tw + tw / 2, y + r * th + th / 2
            sx, sy = x - 90 - noise(i) * 60, ty + (noise(i + 5) - .5) * 330
            px = mix(sx, tx, e)
            py = mix(sy, ty, e) - math.sin(e * math.pi) * (noise(i + 8) - .5) * 90
            size = mix(10, tw + .5, e)
            p.save()
            p.translate(px, py)
            p.rotate(math.degrees((1 - e) * (noise(i + 4) - .5) * 5))
            p.setOpacity(min(landed * 4, 1))
            box(p, -size / 2, -size / 2, size, size, size * .28 * (1 - e), self.tone(e))
            piece = smooth((e - .6) / .4)
            if piece > 0:
                p.setOpacity(piece)
                p.drawImage(QRectF(-size / 2, -size / 2, size, size), sharp,
                            QRectF(q * sw, r * sh, sw, sh))
            p.restore()

    def chip(self, p, x, y):
        wide = QFontMetricsF(font(12, True)).horizontalAdvance(self.site) + 34
        box(p, x, y, wide, 26, 13, QColor(0, 0, 0, 170))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.ink))
        p.drawEllipse(QPointF(x + 14, y + 13), 4.5, 4.5)
        text(p, self.site, x + 24, y + 13, 12, QColor("#FFFFFF"), align="left")

    def downloaded(self):
        task = self.task
        if not self.items and not task.second and task.bytes and task.progress > .01:
            return task.past + task.bytes / task.progress * self.eased.show
        return task.past + task.bytes

    def pill(self, p, right, bottom):
        size = self.downloaded()
        if size <= 0:
            return
        box(p, right - 142, bottom - 48, 128, 34, 17, QColor(0, 0, 0, 176))
        text(p, weight(size), right - 78, bottom - 31, 16, QColor("#FFFFFF"), room=116, big=True)

    def head(self, p):
        task = self.task
        merge = self.merging() and not self.finished
        waiting = not self.finished and not merge and task.progress <= 0
        if waiting:
            text(p, "Стучусь на сервер", MID, 84, 30, color("fg"), big=True)
        else:
            text(p, f"{int(self.shown * 100)}%", MID, 78, 52, color("fg"), big=True)
        if merge:
            line = "Склеиваю видео и звук…"
        elif waiting:
            line = "сейчас пойдут первые байты"
        else:
            parts = []
            if self.items:
                at, count = task.step or (1, len(self.items))
                parts.append(f"ролик {at} из {count}")
            if task.speed and not self.finished:
                speed = task.speed / 1048576
                parts.append((f"{speed:.0f}" if speed >= 10 else f"{speed:.1f}".replace(".", ","))
                             + " МБ/с")
            left = None if self.finished else remaining(task, bool(self.items))
            parts.append(f"ещё около {clock(left)}" if left and left > 1.5 else "почти всё")
            line = " · ".join(parts)
        text(p, line, MID, 118, 14, color("mu"), False)
        box(p, MID - 100, 136, 200, 4, 2, color("ac", .2))
        if merge:
            u = frac(self.t * .8)
            p.save()
            p.setClipPath(shape(MID - 100, 136, 200, 4, 2), Qt.IntersectClip)
            box(p, MID - 170 + 270 * u, 136, 70, 4, 2, color("ac"))
            p.restore()
        elif self.shown > .01:
            box(p, MID - 100, 136, max(4, 200 * self.shown), 4, 2, color("ac"))

    def queue(self, p, ratio):
        """Очередь плейлиста: карточки уплывают в мягкую глубину."""
        now = self.current()
        near = range(max(int(self.scroll) - 4, 0), min(int(self.scroll) + 6, len(self.items)))
        for i in sorted(near, key=lambda i: -abs(i - self.scroll)):
            d = i - self.scroll
            if abs(d) >= 3.9:
                continue
            number, title, picture = self.items[i]
            mark = self.task.marks.get(number, ("", 0))[0]
            done, failed = mark == "ok", mark == "fail"
            status = ("готово" if done else "не вышло" if failed
                      else "качаю" if i == now and not self.finished else "в очереди")
            edge = color("ac", .8) if done else color(self.ink, .6)
            image = picture()

            def paint(q, image=image, edge=edge, title=title, status=status, done=done):
                q.translate(80, 37)
                box(q, -68, -25, 136, 50, 18, color("card"), edge)
                if image is not None and not image.isNull():
                    q.save()
                    q.setClipPath(shape(-60, -17, 56, 34, 9), Qt.IntersectClip)
                    k = max(56 / image.width(), 34 / image.height())
                    wide, high = image.width() * k, image.height() * k
                    q.drawPixmap(QRectF(-32 - wide / 2, -high / 2, wide, high), image,
                                 QRectF(image.rect()))
                    q.restore()
                else:
                    box(q, -60, -17, 56, 34, 9, color("soft"))
                text(q, title, 4, -8, 11, color("fg"), align="left", room=58)
                text(q, status, 4, 9, 10, color("ok" if done else "mu"), False, align="left",
                     room=60)

            card = blurred(layer(160, 74, ratio, paint), track(d, [0, 0, 1.5, 5, 9]))
            k = track(d, [1, .88, .82, .76, .7])
            cx = MID + math.copysign(track(d, QUEUE_AT), d)
            p.setOpacity(track(d, [1, .8, .55, .22, 0]))
            p.drawImage(QRectF(cx - 80 * k, 532 - 37 * k, 160 * k, 74 * k), card)
            p.setOpacity(1)
