"""«Слои»: лист наклоняется и расходится на бумагу, линейки и чернила, а сверху на строку падает занавес света.

Общая для сканеров механика. Split разбирает картинку листа на слои в своём потоке, Flow ведёт лист по шагам
(прилетел, выпрямился, читается, сложился), Caption пишет под ним, что происходит. Сами по себе они ничего не знают
об инструменте: ход чтения им дают снаружи."""
import math
import threading

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient, QTransform)

from .widgets import T, reduced_motion
from . import journal

LAND, RISE, FOLD, GO = 1.45, 1.1, .6, .95           # лёг на стёкла, слои поднялись, слои сошлись, улетел в ленту; секунд
LEAST, HURRY = 1.8, 1.25                            # читаем на виду не меньше стольких секунд; если ждёт следующий лист — меньше
SIDE = 1100                                         # высота листа, с которой делаем слои


def soft(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def out(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


def part(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


def spring(x):
    """Стёкла расходятся с мягкой отдачей."""
    return 0.0 if x <= 0 else 1.0 if x >= 1 else 1 - math.exp(-5.2 * x) * math.cos(5.4 * x) * (1 - x * x)


def tinted(colour, alpha):
    made = QColor(colour)
    made.setAlphaF(max(0.0, min(1.0, alpha)))
    return made


def mixed(a, b, k):
    return a + (b - a) * k


def dark_theme():
    return QColor(T["bg"]).lightness() < 128


# --- слои ---------------------------------------------------------------------------------
class Split:
    """Слои одного листа. Готовы, когда ready; до этого лист показывают целиком."""

    def __init__(self, picture):
        self.ready, self.middle, self.rows = False, False, [(.06, .94, .1, .9)]
        self.size = picture.size()
        threading.Thread(target=self.work, args=(picture.copy(),), daemon=True).start()

    def work(self, picture):
        try:
            self.cut(picture)
        except Exception:
            journal.note()                        # без слоёв лист просто полежит целым
        self.ready = hasattr(self, "ink")

    def cut(self, picture):
        import numpy as np
        from scipy import ndimage
        small = picture.scaledToHeight(min(SIDE, picture.height()), Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB888)
        w, h = small.width(), small.height()
        rgb = np.frombuffer(small.constBits(), np.uint8).reshape(h, small.bytesPerLine())[:, :w * 3].reshape(h, w, 3).astype(np.int16)
        grey = rgb.min(axis=2)
        paper = ndimage.uniform_filter(ndimage.grey_dilation(grey, size=(9, 9)).astype(np.float32), 25)     # тень на бумаге — не чернила
        dark = np.clip((paper * .93 - grey) * 255 / np.maximum(paper * .55, 40), 0, 255)
        colour = rgb.max(axis=2) - rgb.min(axis=2)
        blue = ndimage.binary_opening((colour > 30) & (rgb[..., 2] > rgb[..., 0] + 14), iterations=1)
        stamp = np.where(ndimage.binary_dilation(blue, iterations=3), dark, 0)      # печать и подпись синие
        long = ndimage.grey_opening(dark, size=(1, max(9, w // 14)))                      # линейки стана и линии таблицы
        self.middle = bool((long > 60).mean() > .002 or (stamp > 60).mean() > .0012)
        thick = ndimage.grey_dilation(long, size=(3, 1))
        ink = np.clip(dark - np.where(thick > 40, thick, 0), 0, 255)
        ink = np.where(stamp > 0, 0, ink)
        if (long > 60).mean() > .002:                 # стёрли линейку — штили и головки не должны остаться с прорезью
            ink = np.maximum(ink, np.minimum(ndimage.grey_closing(ink, size=(max(5, h // 150) | 1, 1)), dark))
        self.own = self.sheet(stamp, (70, 104, 214))
        self.lines, self.pale_lines = self.sheet(long, (30, 26, 24)), self.sheet(long, (214, 206, 196))
        self.rows = self.find_rows(dark, h, w)
        self.pale, self.ink = self.sheet(ink, (246, 241, 234)), self.sheet(ink, (28, 24, 22))

    @staticmethod
    def sheet(alpha, colour):
        import numpy as np
        a = alpha.astype(np.uint32)
        made = np.empty((*a.shape, 4), np.uint8)
        made[..., 3] = a
        for n, value in enumerate(reversed(colour)):        # ARGB32_Premultiplied в памяти идёт как BGRA
            made[..., n] = a * value // 255
        return QImage(made.tobytes(), a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format_ARGB32_Premultiplied).copy()

    @staticmethod
    def find_rows(dark, h, w):
        """Строки листа: где по высоте есть чернила. [(верх, низ, левый край, правый край)] долями."""
        import numpy as np
        full = (dark > 70).mean(axis=1) > .004
        found, start, gap = [], None, max(3, h // 190)
        blank = 0
        for y in range(h):
            if full[y]:
                start = y if start is None else start
                blank = 0
            elif start is not None:
                blank += 1
                if blank > gap:
                    found.append((start, y - blank))
                    start = None
        if start is not None:
            found.append((start, h - 1))
        rows = []
        for a, b in found:
            if b - a < h * .005:
                continue
            across = np.flatnonzero((dark[a:b + 1] > 70).any(axis=0))
            rows.append((a / h, b / h, across[0] / w, across[-1] / w))
        big = [r for r in rows if r[1] - r[0] > .045]        # системы нот заметно выше подписей: по ним и читаем
        return (big if len(big) >= 2 else rows) or [(.06, .94, .1, .9)]

    def place(self, share):
        """Где на листе сейчас чтение: (x, y, строка)."""
        at = max(0.0, min(.9999, share)) * len(self.rows)
        row = self.rows[int(at)]
        return mixed(row[2], row[3], at % 1), (row[0] + row[1]) / 2, row


# --- наклонённый лист -----------------------------------------------------------------------
class Tilt:
    """Перевод точек листа (от его середины) на экран для слоя, поднятого на lift."""

    def __init__(self, centre, tilt, look=(0.0, 0.0)):
        self.centre, self.turn = centre, -28.6 * tilt + look[0] * 6.9 * tilt
        self.squash, self.size = mixed(1, .56, tilt) - look[1] * .05 * tilt, mixed(1, .94, tilt)

    def at(self, lift):
        return (QTransform().translate(self.centre.x(), self.centre.y() - lift).scale(1, self.squash).rotate(self.turn)
                .scale(self.size, self.size))


def plate(p, where, box, fill, edge, wide=1.5):
    p.save()
    p.setTransform(where, True)
    path = QPainterPath()
    path.addRoundedRect(box, 10, 10)
    if fill is not None:
        p.fillPath(path, fill)
    if edge is not None:
        p.setPen(QPen(edge, wide))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.restore()


def curtain(p, lower, upper, box, x, y, strength):
    """Занавес: тонкое лезвие света падает сверху на всю строку, ярче там, где сейчас чтение. lower — верхний слой, upper — высоко над ним."""
    dark = dark_theme()
    left, right = box.left() + box.width() * .03, box.right() - box.width() * .03
    line = box.top() + box.height() * y
    p.save()
    if dark:
        p.setCompositionMode(QPainter.CompositionMode_Plus)
    p.setPen(Qt.NoPen)
    p.setRenderHint(QPainter.Antialiasing, False)       # соседние полосы сходятся без волосков
    steps = 30
    warm, hot = QColor("#FFBE9B") if dark else QColor("#FF7854"), QColor(T["ac"])
    for n in range(steps):
        a, b, m = mixed(left, right, n / steps), mixed(left, right, (n + 1) / steps), (n + .5) / steps
        glow = (.10 + .34 * math.exp(-((m - x) / .17) ** 2)) * math.sin(math.pi * m) ** .6 * strength
        if glow < .006:
            continue
        top, base = upper.map(QPointF(a, line)), lower.map(QPointF(a, line))
        fall = QLinearGradient(top, base)
        fall.setColorAt(0, tinted(warm, 0))
        fall.setColorAt(1, tinted(hot, glow))
        p.setBrush(fall)
        p.drawPolygon(QPolygonF([top, upper.map(QPointF(b, line)), lower.map(QPointF(b, line)), base]))
    p.setRenderHint(QPainter.Antialiasing, True)
    a, b = lower.map(QPointF(left, line)), lower.map(QPointF(right, line))
    core = QColor("#FFD6BE") if dark else QColor("#FF5430")
    for wide, alpha in ((9, .16), (2, .95)):
        beam = QLinearGradient(a, b)
        beam.setColorAt(0, tinted(hot, 0))
        beam.setColorAt(max(.12, min(.88, x)), tinted(core, alpha * strength))
        beam.setColorAt(1, tinted(hot, 0))
        p.setPen(QPen(beam, wide, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(a, b)
    p.restore()


# --- ход одного листа ------------------------------------------------------------------------
class Flow:
    """Листы по очереди, одним движением без остановок. Три стекла на сцене всегда. Снимок ложится на них, на ходу
    выпрямляясь и белея, стёкла под ним сжимаются, и из листа поднимаются слои: идёт чтение. Потом слои сходятся обратно,
    лист снимается и летит на своё место в ленте, а стёкла расходятся под следующий."""

    def __init__(self, landed, seat):
        self.landed, self.seat = landed, seat       # landed(лист) — долетел; seat(лист) → QRectF, где он ляжет в ленте
        self.line, self.now, self.t = [], None, 0.0         # очередь, лист на сцене, сколько он тут
        self.look, self.rest, self.pix = [0.0, 0.0], 9.0, {}

    def take(self, page, shot=None, corners=None):
        """page — лист программы; shot — снимок с телефона (QImage), corners — углы листа на нём долями."""
        one = {"page": page, "shot": shot, "corners": corners, "set": False, "waits": 0.0}
        self.line.append(one)
        threading.Thread(target=self.prepare, args=(one, page.wide, page.stamp), daemon=True).start()

    def prepare(self, one, wide, stamp):
        """Тяжёлое заранее и в стороне: снимок с телефона огромный, и лист прилетал с заминкой."""
        try:
            shot = one["shot"]
            if shot is not None and shot.height() > SIDE:
                shot = shot.scaledToHeight(SIDE, Qt.SmoothTransformation)
            if shot is not None:
                shot = shot.convertToFormat(QImage.Format_RGB32)
            if shot is not None and one["corners"] is not None:
                one["table_image"] = self.table_of(shot, one["corners"])
            if wide is not None and wide.height() > 1500:
                one["wide"] = stamp, wide.scaledToHeight(1500, Qt.SmoothTransformation)
            one["shot"] = shot
        except Exception:
            journal.note()                        # обойдёмся тем, что есть: посчитается по ходу
        one["set"] = True

    def holds(self, page):
        return self.now is not None and self.now["page"] is page or any(one["page"] is page for one in self.line)

    def forget(self, page=None):
        """Лист убрали или ушли с экрана: не доигрываем."""
        self.line = [one for one in self.line if page is not None and one["page"] is not page]
        if self.now and (page is None or self.now["page"] is page):
            self.now, self.rest = None, 0.0

    @property
    def busy(self):
        return self.now is not None or bool(self.line)

    def step(self, dt, share, done):
        """share(лист) — доля прочитанного или None, если читать нечего; done(лист) — дочитан ли."""
        self.rest += dt
        if self.now is None:
            if not self.line:
                return
            self.line[0]["waits"] += dt
            if not self.line[0]["set"] and self.line[0]["waits"] < .8:
                return
            self.now, self.t = self.line.pop(0), 0.0
            self.now.update(share=0.0, fold=None, split=None, x=None, y=None, row=None, rush=None, press=getattr(self, "kept", 1.0))
        one = self.now
        self.t += dt
        if one["split"] is None and one["page"].wide is not None:
            one["split"] = Split(one["page"].wide)
        reading = self.t - LAND - RISE * .75
        if reading > 0 and one["fold"] is None:
            goal, timed = share(one["page"]), part(reading, 0, LEAST)
            goal = timed if goal is None else min(1.0 if done(one["page"]) else goal, timed)
            if self.line and one["rush"] is None:               # ждёт следующий лист: свет проходит этот до конца, а дочитается он в ленте
                one["rush"] = reading, one["share"]
            if one["rush"]:
                since, was = one["rush"]
                one["share"] = max(one["share"], mixed(was, 1.0, soft(part(reading, since, since + HURRY * max(.45, 1 - was)))))
            else:
                one["share"] += (goal - one["share"]) * (1 - math.exp(-dt * 7))
            if goal >= 1 and one["share"] > .975:
                one["share"] = 1.0
            if one["share"] >= 1 and (one["rush"] or reading > LEAST):
                one["fold"] = self.t
        if one["split"] and one["split"].ready:
            x, y, row = one["split"].place(one["share"])
            quick = 1.0 if one["x"] is None else 1 - math.exp(-dt * 12)
            one["x"] = x if one["x"] is None else mixed(one["x"], x, quick)
            one["y"] = y if one["y"] is None else mixed(one["y"], y, 1 - math.exp(-dt * 9))
            one["row"] = row
        if one["fold"] is not None and self.t - one["fold"] > FOLD + GO:
            self.now = None
            self.landed(one["page"])

    @property
    def stage(self):
        """Что сейчас с листом: fly, fix, read, ok; пусто — ждём."""
        if self.now is None:
            return ""
        if self.now["fold"] is not None:
            return "ok" if self.now["share"] >= .97 else "read"
        return "fly" if self.t < .5 else "fix" if self.t < LAND + RISE * .7 else "read"

    @property
    def away(self):
        """Насколько лист уже улетел со стёкол."""
        return 0.0 if self.now is None or self.now["fold"] is None else part(self.t, self.now["fold"] + FOLD, self.now["fold"] + FOLD + GO)

    def paint(self, p, stage, now, mouse=(0.0, 0.0), dt=.016):
        for n in (0, 1):
            self.look[n] += (mouse[n] - self.look[n]) * (1 - math.exp(-dt * 5))
        one, t = self.now, self.t
        size = one["page"].wide.size() if one else None
        shape = size.width() / size.height() if size and size.height() else .7071
        self.shape = getattr(self, "shape", shape)
        if one is None or t < LAND:                 # стёкла примеряют форму нового листа
            self.shape += ((shape if one else .7071) - self.shape) * (1 - math.exp(-dt * 6))
        else:
            self.shape = shape
        high = min(stage.height() * .84, stage.width() * .74 / max(.3, (self.shape * .83 + .45)), 640.0)
        box = QRectF(-high * self.shape / 2, -high / 2, high * self.shape, high)
        fold = one["fold"] if one else None
        still = reduced_motion()
        calm = 0.0 if one and t > LAND and not (fold and t > fold + FOLD) else 1.0       # ждём: стёкла дышат
        if one and t <= LAND:
            calm = 1 - soft(part(t, .3, LAND))
        elif one and fold and t > fold + FOLD:
            calm = soft(part(t, fold + FOLD, fold + FOLD + GO))
        if one is None:
            press, work = max(spring(part(self.rest, -.45, .6)), .0) if self.rest < .6 else 1.0, 0.0
        elif t < LAND + .05:
            press, work = mixed(one.get("press", 1.0), 1.0, soft(part(t, 0, .6))) * (1 - soft(part(t, LAND - .7, LAND + .05))), 0.0
        elif fold is None or t < fold + FOLD:
            press = spring(part(t, LAND + .05, LAND + RISE * 1.35))
            work = soft(part(t, LAND - .05, LAND + RISE * .9))
            if fold is not None:
                press *= 1 - soft(part(t, fold, fold + FOLD))
                work *= 1 - soft(part(t, fold, fold + FOLD * .95))
        else:
            press, work = spring(part(t, fold + FOLD + .05, fold + FOLD + GO + .6)), 0.0
        if one is None and self.rest < .6 and self.rest >= 0 and getattr(self, "kept", 1.0) < 1:
            press = max(press, self.kept)
        self.kept = press
        gap = high * mixed(.165, .148 + (0 if still else .017 * math.sin(now * 1.1)), calm) * press
        breath = [0 if still else calm * high * .0046 * math.sin(now * 1.1 + n * .9) for n in range(3)]
        lift = [gap * level + breath[n] for n, level in enumerate((-.35, .55, 1.55))]
        view = Tilt(stage.center() + QPointF(0, high * .075), 1.0, self.look)
        on = bool(one) and t >= LAND and not (fold is not None and t >= fold + FOLD)
        hide = 1.0
        if one:
            hide = 1 - soft(part(t, LAND - .45, LAND)) * (1 - (soft(part(t, fold + FOLD, fold + FOLD + .5)) if fold is not None else 0))
        ready = bool(one and one["split"] and one["split"].ready and one["row"])
        if not ready:
            work = 0.0
        sheet = self.sheet(p, one, box) if one else None
        ratio = p.device().devicePixelRatioF()
        for n in range(3):
            if hide > .01:
                self.glass(p, view.at(lift[n]), box, n, hide)
            if not on:
                continue
            if n == 0:
                self.paper(p, view.at(lift[0]), box, sheet, 1 - work)
            elif work > .005:
                self.layer(p, view.at(lift[n]), box, one["split"], n, work)
        if on and ready and one["share"] > 0 and (fold is None or t < fold + .3):
            light = soft(one["share"] * 22) * (1 - soft(part(t, fold, fold + .3)) if fold is not None else 1) * (soft(part(work, .6, 1)) if fold is None else 1)
            top = view.at(lift[2])
            warmth(p, top, box, one["x"], one["row"], light)
            curtain(p, top, view.at(lift[2] + high * .135), box, one["x"], one["y"], light)
        if one is None:
            return
        seat = view.at(lift[0])
        down = [seat.map(c) for c in (box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft())]
        if t < LAND:
            self.arrive(p, stage, one, box, sheet, down, ratio)
        elif fold is not None and t >= fold + FOLD:
            q = soft(part(t, fold + FOLD, fold + FOLD + GO))
            goal = self.seat(one["page"])
            aim = [goal.topLeft(), goal.topRight(), goal.bottomRight(), goal.bottomLeft()]
            bow = QPointF(0, -58 * math.sin(math.pi * q))
            corners = [a + (b - a) * q + bow for a, b in zip(down, aim)]
            self.laid(p, corners, sheet, mixed(1, .4, q))

    # --- части ---------------------------------------------------------------------------
    def arrive(self, p, stage, one, box, sheet, down, ratio):
        """Снимок летит на стёкла: одновременно ложится, выпрямляется и белеет, а стол вокруг тает."""
        t, shot, corners = self.t, one["shot"], one["corners"]
        q, seen = soft(part(t, .12, LAND)), soft(part(t, 0, .4))
        rise = (1 - out(part(t, 0, .8))) * stage.height() * .12
        if shot is None or corners is None:
            size = box.height() * .98
            start = QRectF(0, 0, size * box.width() / box.height(), size)
            start.moveCenter(stage.center() - QPointF(0, rise))
            front = [start.topLeft(), start.topRight(), start.bottomRight(), start.bottomLeft()]
        else:
            size = min(stage.height() * 1.02 / shot.height(), stage.width() * .8 / shot.width())
            frame = QRectF(0, 0, shot.width() * size, shot.height() * size)
            frame.moveCenter(stage.center() - QPointF(0, rise))
            front = [QPointF(frame.left() + x * frame.width(), frame.top() + y * frame.height()) for x, y in corners]
            table = 1 - soft(part(t, .3, .85))
            if table > .01:
                p.save()
                p.setOpacity(p.opacity() * seen * table)
                grown = frame.adjusted(-frame.width() * .06 * q, -frame.height() * .06 * q, frame.width() * .06 * q, frame.height() * .06 * q)
                p.drawPixmap(grown, self.table(one), QRectF(self.table(one).rect()))
                p.restore()
        bow = 46 * math.sin(math.pi * q)
        now = [a + (b - a) * q - QPointF(0, bow * (1 if n < 2 else .55)) for n, (a, b) in enumerate(zip(front, down))]
        white = soft(part(t, .35, LAND - .12))
        p.save()
        p.setOpacity(p.opacity() * seen)
        self.laid(p, now, self.mix(one, sheet, white), 1.0)
        p.restore()

    @staticmethod
    def laid(p, corners, sheet, strength):
        """Лист по четырём углам, с тенью."""
        shape = QPolygonF(corners)
        p.save()
        p.setPen(Qt.NoPen)
        middle = (corners[0] + corners[2]) / 2
        for grow, alpha in ((1.07, 9), (1.045, 11), (1.025, 16), (1.01, 24)):
            p.setBrush(QColor(0, 0, 0, round(alpha * strength)))
            p.drawPolygon(QPolygonF([middle + (c - middle) * grow + QPointF(0, 12 * strength) for c in corners]))
        warp = QTransform()
        source = QPolygonF([QPointF(0, 0), QPointF(sheet.width(), 0), QPointF(sheet.width(), sheet.height()), QPointF(0, sheet.height())])
        flat = QPixmap(sheet)
        flat.setDevicePixelRatio(1)
        if QTransform.quadToQuad(source, shape, warp):
            p.setTransform(warp, True)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(0, 0, flat)
        p.restore()

    def sheet(self, p, one, box):
        """Чистый лист в размере сцены."""
        ratio, page = p.device().devicePixelRatioF(), one["page"]
        key = (page.id, page.stamp, round(box.height() / 8), ratio)
        if one.get("sheet_for") != key:
            kept = one.get("wide")
            made = (kept[1] if kept and kept[0] == page.stamp else page.wide).scaled(max(2, round(box.width() * ratio)), max(2, round(box.height() * ratio)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            one["sheet"], one["sheet_for"], one["shot_flat"] = QPixmap.fromImage(made), key, None
        return one["sheet"]

    @staticmethod
    def mix(one, sheet, white):
        """Лист под сканером: линия идёт сверху вниз, над ней он уже чистый, под ней ещё снимок."""
        if white >= 1:
            return sheet
        if one.get("shot_flat") is None and (one["shot"] is None or one["corners"] is None):
            one["shot_flat"] = sheet                # из файла: сравнивать не с чем, идёт один свет
        if one.get("shot_flat") is None:            # снимок, вытянутый по углам листа: один раз
            shot, made = one["shot"], QPixmap(sheet.size())
            made.fill(QColor("#CFC5B2"))
            warp = QTransform()
            source = QPolygonF([QPointF(x * shot.width(), y * shot.height()) for x, y in one["corners"]])
            goal = QPolygonF([QPointF(0, 0), QPointF(made.width(), 0), QPointF(made.width(), made.height()), QPointF(0, made.height())])
            if QTransform.quadToQuad(source, goal, warp):
                q = QPainter(made)
                q.setRenderHint(QPainter.SmoothPixmapTransform)
                q.setTransform(warp)
                q.drawImage(0, 0, shot)
                q.end()
            one["shot_flat"] = made
        if white <= 0:
            return one["shot_flat"]
        made = QPixmap(one["shot_flat"])
        q = QPainter(made)
        wide, high = made.width(), made.height()
        line, tail = high * white, high * .16
        clean = QRectF(0, 0, wide, line)
        q.drawPixmap(clean, sheet, clean)
        glow = QLinearGradient(0, line - tail, 0, line)
        glow.setColorAt(0, tinted(T["ac"], 0))
        glow.setColorAt(1, tinted(T["ac"], .5))
        q.fillRect(QRectF(0, max(0.0, line - tail), wide, min(tail, line)), glow)
        for grow, strong in ((.012, .22), (.005, .5), (.0017, 1.0)):
            q.fillRect(QRectF(0, line - high * grow, wide, 2 * high * grow), tinted("#FFFFFF" if strong == 1 else T["ac"], strong))
        q.end()
        return made

    @staticmethod
    def table(one):
        if one.get("table") is None:
            one["table"] = QPixmap.fromImage(one.get("table_image") or Flow.table_of(one["shot"], one["corners"]))
        return one["table"]

    @staticmethod
    def table_of(shot, corners):
        """Стол вокруг листа: края мягкие, на месте самого листа пусто."""
        from PIL import Image, ImageDraw, ImageFilter
        w, h = max(2, round(shot.width() * 300 / shot.height())), 300
        mask = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle((w * .11, h * .08, w * .89, h * .92), 22, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(13))
        hole = Image.new("L", (w, h), 255)
        cx, cy = (sum(c[n] for c in corners) / 4 for n in (0, 1))
        ImageDraw.Draw(hole).polygon([((cx + (x - cx) * 1.07) * w, (cy + (y - cy) * 1.06) * h) for x, y in corners], fill=0)
        hole = hole.filter(ImageFilter.GaussianBlur(5))
        made = shot.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        for layer in (mask, hole):
            data = layer.tobytes()
            alpha = QImage(data, w, h, w, QImage.Format_Alpha8).copy()
            q = QPainter(made)
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.drawImage(0, 0, alpha)
            q.end()
        return made

    @staticmethod
    def glass(p, where, box, n, strength):
        tone = T["ac"] if n == 2 else T["fg"]
        fill = QLinearGradient(box.topLeft(), box.bottomRight())
        fill.setColorAt(0, tinted(tone, (.15 + .03 * n) * strength))
        fill.setColorAt(1, tinted(tone, .03 * strength))
        plate(p, where, box, fill, tinted(tone, (.75 if n == 2 else .28) * strength))
        if n == 1:
            p.save()
            p.setTransform(where, True)
            p.setPen(QPen(tinted(T["fg"], .15 * strength), 1.2))
            high, side = box.height(), box.height() * .065
            p.drawLines([QLineF(box.left() + side, y, box.right() - side, y) for row in range(6) for line in range(5)
                         for y in [box.top() + high * (.095 + row * .152 + line * .0155)]])
            p.restore()

    @staticmethod
    def paper(p, where, box, sheet, whole):
        p.save()
        p.setTransform(where, True)
        p.setPen(Qt.NoPen)
        for grow, alpha in ((22, 9), (13, 12), (6, 22)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 12, grow, grow + 12), 8 + grow, 8 + grow)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(box, 8, 8)
        if whole > .005:
            p.setOpacity(p.opacity() * whole)
            p.drawPixmap(box, sheet, QRectF(0, 0, sheet.width(), sheet.height()))
        p.restore()

    def layer(self, p, where, box, split, n, work):
        """Стекло со своим слоем. Наклонённую картинку держим готовой: при чтении она стоит на месте."""
        dark = dark_theme()
        glass = QColor("#282421") if dark else QColor("#FFFFFF")
        plate(p, where, box, tinted(glass, (.84 if n == 1 else .7) * work), tinted(T["ac"], (.5 if n == 1 else .85) * work))
        pictures = ([split.pale_lines if dark else split.lines, split.own] if n == 1 else [split.pale if dark else split.ink])
        ratio = p.device().devicePixelRatioF()
        turned = QTransform(where.m11(), where.m12(), where.m21(), where.m22(), 0, 0)
        frame = turned.mapRect(box)
        key = (id(split), dark, ratio, round(frame.width(), 1), round(frame.height(), 1), round(where.m12(), 4), round(where.m21(), 4))
        if self.pix.get(n, (None,))[0] != key:
            made = QPixmap(math.ceil(frame.width() * ratio) + 2, math.ceil(frame.height() * ratio) + 2)
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)
            q = QPainter(made)
            q.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            q.translate(-frame.topLeft())
            q.setTransform(turned, True)
            for picture in pictures:
                q.drawImage(box, picture)
            q.end()
            self.pix[n] = key, made
        p.save()
        p.setOpacity(p.opacity() * work)
        p.drawPixmap(frame.topLeft() + QPointF(where.dx(), where.dy()), self.pix[n][1])
        p.restore()


def warmth(p, where, flat, x, row, strength):
    """След чтения: только что прочитанное ещё светится."""
    p.save()
    p.setTransform(where, True)
    top, high = flat.top() + flat.height() * row[0], flat.height() * (row[1] - row[0])
    at, long = flat.left() + flat.width() * x, flat.width() * .3
    start = max(at - long, flat.left() + flat.width() * row[2])
    if at - start > 1:
        glow = QLinearGradient(at - long, 0, at, 0)
        glow.setColorAt(0, tinted(T["ac"], 0))
        glow.setColorAt(1, tinted(T["ac"], .3 * strength))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawRoundedRect(QRectF(start, top - 2, at - start, high + 4), 6, 6)
    p.restore()


# --- строка под листом ---------------------------------------------------------------------------
class Caption:
    """Одна строка на весь путь листа, без плашки. Слова сменяются буквами, проценты считаются ровно, под ними бежит нить света."""

    def __init__(self):
        self.text, self.was, self.at, self.wide, self.count, self.thread, self.spread, self.tick, self.fresh = "", "", 1.0, None, 0.0, 0.0, 4.0, 0.0, 0.0

    def paint(self, p, centre, now, dt, words, kind, share=None, going=0.0):
        """kind: idle, fly, fix, read, ok. share — доля для процентов или None. going — доля всего пути для нити."""
        from .studio import face        # здесь, а не наверху: studio сам берёт раскладку у toolbox
        if words != self.text:
            self.was, self.text, self.at = self.text, words, 0.0 if self.text else 1.0
        self.at += dt / .5
        easy = lambda speed: 1 - math.exp(-dt * speed)
        font = face(19, 800, True)
        size = QFontMetricsF(font)
        counts = share is not None
        self.count += (float(counts and self.at > .8) - self.count) * easy(10)
        wide = size.horizontalAdvance(words) + (62 if counts else 0)
        self.wide = wide if self.wide is None else self.wide + (wide - self.wide) * easy(11)
        x, y = centre.x() - self.wide / 2 + 20, centre.y()
        p.save()
        self.mark(p, QPointF(x - 32, y), kind, now, dt)
        p.setFont(font)
        base = y + size.capHeight() / 2
        k = max(0.0, min(1.0, self.at))
        if k < 1 and self.was:
            self.letters(p, self.was, x, base, size, k, False)
        self.letters(p, words, x, base, size, k, True)
        if self.count > .02:
            if counts:
                self.shown = round(max(0.0, min(1.0, share)) * 100)
            digit = max(size.horizontalAdvance(n) for n in "0123456789")
            p.setPen(tinted(T["ac"], self.count))
            at = x + self.wide - 52
            for sign in str(getattr(self, "shown", 0)):
                p.drawText(QPointF(at + (digit - size.horizontalAdvance(sign)) / 2, base), sign)
                at += digit
            p.setFont(face(14, 700))
            p.setPen(tinted(T["ac"], self.count * .8))
            p.drawText(QPointF(at + 5, base), "%")
        self.thread += (float(kind != "idle") - self.thread) * easy(7)
        if self.thread > .02:
            half = (self.wide / 2 + 110) * .86
            self.line(p, QRectF(centre.x() - half, y + 29, 2 * half, 2), going)
        p.restore()

    @staticmethod
    def letters(p, words, x, base, size, k, coming):
        for n, sign in enumerate(words):
            q = soft(k * 1.9 - n / len(words) * .9)
            alpha = q if coming else 1 - q
            if alpha > .01:
                p.setPen(tinted(T["fg"], alpha))
                p.drawText(QPointF(x, base + ((1 - q) * 14 if coming else -q * 14)), sign)
            x += size.horizontalAdvance(sign)

    def line(self, p, box, going):
        p.setPen(Qt.NoPen)
        rail = QLinearGradient(box.left(), 0, box.right(), 0)
        for at, alpha in ((0, 0), (.5, .17), (1, 0)):
            rail.setColorAt(at, tinted(T["fg"], alpha * self.thread))
        p.fillRect(box.adjusted(0, .2, 0, -.2), rail)
        hot = box.left() + box.width() * (.06 + .88 * going)
        for high, alpha in ((7, .16), (2, 1)):
            glow = QLinearGradient(box.left(), 0, hot, 0)
            glow.setColorAt(0, tinted(T["ac"], 0))
            glow.setColorAt(1, tinted(T["ac"], alpha * self.thread))
            p.fillRect(QRectF(box.left(), box.center().y() - high / 2, hot - box.left(), high), glow)
        spot = QRadialGradient(QPointF(hot, box.center().y()), 13)
        spot.setColorAt(0, tinted("#FFEDE2" if dark_theme() else T["ac"], self.thread))
        spot.setColorAt(.2, tinted(T["ac"], .8 * self.thread))
        spot.setColorAt(1, tinted(T["ac"], 0))
        p.setBrush(spot)
        p.drawEllipse(QPointF(hot, box.center().y()), 13, 13)

    def mark(self, p, at, kind, now, dt):
        """Живой знак: три слоя. Ждут, ловят лист, расходятся на чтении, а в конце вместо них встаёт галочка."""
        if kind != getattr(self, "kind", None):
            self.kind, self.fresh = kind, 0.0
        self.fresh += dt
        goal = {"idle": 4 + 1.3 * math.sin(now * 2), "fly": 2, "fix": 4, "read": 7.5 + .8 * math.sin(now * 6)}.get(kind, 2)
        self.spread += (goal - self.spread) * (1 - math.exp(-dt * 9))
        self.tick += (float(kind == "ok") - self.tick) * (1 - math.exp(-dt * 11))
        side = 13

        def leaf(lift, alpha, fill=0.0):
            shape = QPolygonF([at + QPointF(0, lift - side * .56), at + QPointF(side, lift), at + QPointF(0, lift + side * .56), at + QPointF(-side, lift)])
            p.setPen(QPen(tinted(T["ac"], alpha * (1 - self.tick)), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(tinted(T["ac"], fill * (1 - self.tick)) if fill else Qt.NoBrush)
            p.drawPolygon(shape)
        if self.tick < .98:
            fall = (1 - out(self.fresh / .5)) * -24 if kind == "fly" else 0
            leaf(self.spread, .4)
            leaf(0, .65)
            leaf(-self.spread + fall, 1, .22)
        if self.tick > .02:
            a, b, c = at + QPointF(-10, 1), at + QPointF(-3, 8), at + QPointF(11, -8)
            one, two = min(1.0, self.tick / .35), max(0.0, min(1.0, (self.tick - .35) / .6))
            path = QPainterPath(a)
            path.lineTo(a + (b - a) * one)
            if two > 0:
                path.lineTo(b + (c - b) * two)
            p.setPen(QPen(tinted(T["ac"], min(1.0, self.tick * 2)), 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
