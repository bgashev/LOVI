"""«Песок»: ход конвертации и отчёт на одном экране.

Карточка слева рассыпается на крупинки, они потоком перелетают направо и
собираются уже в новом формате. На месте улетевшей остаётся след, а в конце
между столбцами появляется отчёт. Всё рисуется в клетке 936×640 и
масштабируется под окно. Скорость песка идёт за настоящим ходом работы."""
import math
import time

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen)
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T, WINDOW, button, restyle, window_shape

W, H = 936, 640
CW, CH, CELL, K = 208, 72, 4, 2    # карточка, крупинка, плотность картинки
LX, RX, MID = 176, 760, 468
PAGE = 6
FLIGHT, STAGGER, SPAN = 1.7, .3, .5
COLORS = {"img": ("#ffb25c", "#c2415a"), "vid": ("#7a5cff", "#2b1150"),
          "aud": ("#2fc9a0", "#14606e")}
KIND_NAMES = {"img": "фото", "vid": "видео", "aud": "звук"}


def clamp(x):
    return min(max(x, 0.0), 1.0)


def mix(a, b, t):
    return a + (b - a) * t


def ease(t):
    return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def out(t):
    return 1 - (1 - t) ** 3


def back(t):
    return max(1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2, 0.0)


def noise(i):
    x = math.sin(i * 127.1) * 43758.5453
    return x - math.floor(x)


def color(name, alpha=1.0):
    item = QColor(T.get(name, name))
    item.setAlphaF(clamp(alpha) * item.alphaF())
    return item


def short(name, limit=12):
    return name if len(name) <= limit else name[:5] + "…" + name[-6:]


def seconds(value):
    if value >= 90:
        return f"{int(value // 60)} мин {int(value % 60)} с"
    return f"{max(value, .1):.1f}".replace(".", ",") + " с"


def text(p, value, x, y, size, ink, bold=True, align="center", room=None):
    """Строка, отцентрованная по вертикали в точке (x, y)."""
    p.setFont(font(size, bold))
    metrics = QFontMetricsF(p.font())
    if room:
        value = metrics.elidedText(value, Qt.ElideRight, room)
    width = metrics.horizontalAdvance(value)
    left = x - (width / 2 if align == "center" else 0)
    p.setPen(ink)
    p.drawText(QPointF(left, y + (metrics.ascent() - metrics.descent()) / 2), value)
    return width


def rounded(p, x, y, w, h, r, fill=None, pen=None):
    p.setBrush(fill if fill is not None else Qt.NoBrush)
    p.setPen(pen if pen is not None else Qt.NoPen)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def tick(p, x, y, size, ink, progress):
    a, b = clamp(progress * 2), clamp(progress * 2 - 1)
    path = QPainterPath(QPointF(x - size * .4, y))
    path.lineTo(x - size * .4 + size * .28 * a, y + size * .28 * a)
    if b:
        path.lineTo(x - size * .12 + size * .55 * b, y + size * .28 - size * .55 * b)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ink, size * .16, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


def drop(x, y, r):
    path = QPainterPath(QPointF(x, y - r * 1.12))
    path.cubicTo(x + r * .52, y - r * 1.12, x + r, y - r * .55, x + r, y + r * .05)
    path.cubicTo(x + r, y + r * .72, x + r * .55, y + r, x, y + r)
    path.cubicTo(x - r * .55, y + r, x - r, y + r * .72, x - r, y + r * .05)
    path.cubicTo(x - r, y - r * .55, x - r * .52, y - r * 1.12, x, y - r * 1.12)
    return path


class Unit:
    """Одна задача на экране: файл или пачка фото в один PDF."""

    def __init__(self, kind, old, name, new, new_name, note, count=1):
        self.kind, self.old, self.name = kind, old, name
        self.new, self.new_name, self.note, self.count = new, new_name, note, count
        self.state, self.progress = "wait", 0.0  # wait, run, done, fail
        self.seconds, self.error, self.outputs, self.lost = 0.0, "", [], 0


class Card:
    """Анимация одной задачи: что уже улетело, что собралось."""

    def __init__(self, unit, number):
        self.unit, self.number = unit, number
        self.started, self.q, self.land, self.fail = False, 0.0, 0.0, 0.0
        self.a, self.b = self.shot(False), self.shot(True)
        self.left = self.a.copy()
        self.right = QImage(self.a.size(), self.a.format())
        self.right.fill(Qt.transparent)
        self.cells, self.at = [], -1.0
        nx, ny = CW // CELL, CH // CELL
        for x in range(nx):
            for y in range(ny):
                sample = self.a.pixelColor((x * CELL + 2) * K, (y * CELL + 2) * K)
                if sample.alpha() < 120:
                    continue
                seed = number * 5003 + x * 97 + y
                u, w, r = x / (nx - 1), y / (ny - 1), noise(seed)
                after = self.b.pixelColor((x * CELL + 2) * K, (y * CELL + 2) * K)
                # [x, y, w, r, r2, r3, цвет до, цвет после, очередь вылета, где крупинка]
                self.cells.append([x, y, w, r, noise(seed + .37), noise(seed + .71),
                                   sample.rgb() & 0xF0F0F0, after.rgb() & 0xF0F0F0,
                                   clamp((1 - u) * .82 + r * .18), 0])

    def shot(self, after):
        unit = self.unit
        image = QImage(CW * K, CH * K, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.scale(K, K)
        scale = CH / 52 * .98
        p.translate(CW / 2, CH / 2)
        p.scale(scale, scale)
        rounded(p, -76, -26, 152, 52, 17, color("ac" if after else "card"))
        if after:
            fill = color("on")
        else:
            fill = QLinearGradient(-68, -18, -30, 18)
            fill.setColorAt(0, QColor(COLORS[unit.kind][0]))
            fill.setColorAt(1, QColor(COLORS[unit.kind][1]))
        rounded(p, -68, -18, 38, 36, 11, fill)
        text(p, unit.new if after else unit.old, -49, 0, 10,
             color("ac") if after else QColor("#fff"))
        ink = color("on" if after else "fg")
        text(p, short(unit.new_name if after else unit.name), -22, -7, 11, ink, True, "left", 94)
        note = unit.note if after else KIND_NAMES[unit.kind]
        text(p, note, -22, 9, 9, color("on" if after else "mu", .85 if after else 1), True, "left", 94)
        p.end()
        return image

    def settled(self):
        return self.land >= 1 or self.fail >= 1

    def move(self, flow):
        """Переносит крупинки между левой картинкой, воздухом и правой."""
        if flow == self.at:
            return
        self.at, changes = flow, []
        for cell in self.cells:
            k = clamp((flow - cell[8] * (1 - SPAN)) / SPAN)
            place = 0 if k <= 0 else 2 if k >= 1 else 1
            if place != cell[9]:
                changes.append((cell, cell[9], place))
                cell[9] = place
        if not changes:
            return
        for image, source, side in ((self.left, self.a, 0), (self.right, self.b, 2)):
            p = QPainter(image)
            p.setCompositionMode(QPainter.CompositionMode_Source)
            for cell, old, new in changes:
                if side not in (old, new):
                    continue
                rect = QRectF(cell[0] * CELL * K, cell[1] * CELL * K, CELL * K, CELL * K)
                if new == side:
                    p.drawImage(rect, source, rect)
                else:
                    p.fillRect(rect, Qt.transparent)
            p.end()


class Stage(QWidget):
    settled = Signal()  # песок долетел, отчёт на экране

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.units, self.cards = [], []
        self.page, self.clock, self.over = 0, 0.0, -1
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.cancel_btn = button("Отменить", "soft")
        self.open_btn = button("Открыть папку", "go")
        self.pack_btn = button("Сжать PDF", "soft")
        self.again_btn = button("Ещё файлы", "soft")
        for item in (self.cancel_btn, self.open_btn, self.pack_btn, self.again_btn):
            item.setParent(self)
            item.hide()
        self.on_open = lambda unit: None
        self.reset()
        self.hide()

    def reset(self):
        self.timer.stop()
        self.units, self.cards = [], []
        self.page, self.clock, self.over = 0, 0.0, -1
        self.last_start, self.rest, self.end = -1.0, 0.0, 0.0
        self.shown, self.report, self.took, self.where = 0.0, None, 0.0, ""
        for item in (self.cancel_btn, self.open_btn, self.pack_btn, self.again_btn):
            item.hide()
        self.unsetCursor()

    def start(self, units, where):
        self.reset()
        self.units, self.where = units, where
        self.began = time.monotonic()
        self.last = self.began
        self.turn_page(0)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.show()
        self.layout_buttons()
        self.show()
        self.timer.start(16)

    def turn_page(self, number):
        self.page = number
        first = number * PAGE
        self.cards = [Card(u, first + i) for i, u in enumerate(self.units[first:first + PAGE])]
        self.last_start, self.rest = -1.0, 0.0

    def recolor(self):
        """Тему сменили: картинки карточек рисуются заново."""
        for card in self.cards:
            card.a, card.b = card.shot(False), card.shot(True)
            for cell in card.cells:
                x, y = (cell[0] * CELL + 2) * K, (cell[1] * CELL + 2) * K
                cell[6] = card.a.pixelColor(x, y).rgb() & 0xF0F0F0
                cell[7] = card.b.pixelColor(x, y).rgb() & 0xF0F0F0
                cell[9] = 0
            card.left = card.a.copy()
            card.right.fill(Qt.transparent)
            card.at = -1.0
            card.move(card.q)
        self.update()

    # --- ход ---------------------------------------------------------------
    def step(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, .05), now
        self.advance(dt)
        self.update()

    def advance(self, dt):
        self.clock += dt
        ready = True
        for card in self.cards:
            unit = card.unit
            if not card.started:
                if ready and unit.state != "wait" and self.clock - self.last_start >= STAGGER:
                    card.started, self.last_start = True, self.clock
                ready = card.started
                if not card.started:
                    continue
            if unit.state == "fail":  # крупинки возвращаются на место
                card.q = max(card.q - dt / .5, 0.0)
                if not card.q:
                    card.fail = min(card.fail + dt / .4, 1.0)
            else:
                cap = 1.0 if unit.state == "done" else .14 + .72 * unit.progress
                if card.q < cap:
                    card.q = min(card.q + dt / FLIGHT, cap)
                if card.q >= 1:
                    card.land = min(card.land + dt / .6, 1.0)
            card.move(card.q)
        done = 0.0
        for index, unit in enumerate(self.units):
            first = self.page * PAGE
            if index < first:
                done += 1
            elif index < first + len(self.cards):
                card = self.cards[index - first]
                real = 1.0 if unit.state in ("done", "fail") else unit.progress
                done += 1.0 if card.settled() else min(real, card.q)
        goal = done / max(len(self.units), 1)
        self.shown += (goal - self.shown) * min(dt * 9, 1)
        if not all(card.settled() for card in self.cards):
            return
        if (self.page + 1) * PAGE < len(self.units):  # следующая шестёрка
            self.rest += dt
            if self.rest > .45:
                self.turn_page(self.page + 1)
            return
        self.end = min(self.end + dt / .6, 1.0)
        if self.end >= .75 and self.report is None:
            self.finish()
        if self.report is not None and self.clock - self.report > 1.6:
            self.timer.stop()

    def work_done(self):
        """Вся настоящая работа закончена: засекаем время для отчёта."""
        self.took = time.monotonic() - self.began
        self.cancel_btn.hide()

    def finish(self):
        self.report = self.clock
        self.cancel_btn.hide()
        good = [u for u in self.units if u.state == "done"]
        self.open_btn.setVisible(bool(good))
        self.pack_btn.setVisible(any(u.new == "PDF" for u in good))
        restyle(self.again_btn, "soft" if good else "go")
        self.again_btn.show()
        self.layout_buttons()
        self.settled.emit()

    # --- места -------------------------------------------------------------
    def frame(self):
        scale = min(self.width() / W, self.height() / H) or 1.0
        return scale, (self.width() - W * scale) / 2, (self.height() - H * scale) / 2

    def spot(self, x, y, w, h):
        scale, left, top = self.frame()
        return QRectF(left + x * scale, top + y * scale, w * scale, h * scale).toRect()

    def line(self, i):
        count = len(self.cards)
        return 338 + (i - (count - 1) / 2) * min(88, 440 / max(count, 1))

    def layout_buttons(self):
        self.cancel_btn.setGeometry(self.spot(MID - 80, 566, 160, 42))
        row = [(b, w) for b, w in ((self.open_btn, 230), (self.pack_btn, 150), (self.again_btn, 150))
               if not b.isHidden()]
        x = MID - (sum(w for _, w in row) + 10 * (len(row) - 1)) / 2
        for item, width in row:
            item.setGeometry(self.spot(x, 566, width, 44))
            x += width + 10

    def resizeEvent(self, _):
        self.layout_buttons()

    def card_at(self, point):
        if self.report is None:
            return -1
        for i, card in enumerate(self.cards):
            if card.unit.state == "done" and self.spot(RX - CW / 2, self.line(i) - CH / 2, CW, CH).contains(point):
                return i
        return -1

    def mouseMoveEvent(self, event):
        over = self.card_at(event.position().toPoint())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over >= 0 else Qt.ArrowCursor)
            self.setToolTip("Открыть файл" if over >= 0 else "")
            self.update()

    def mousePressEvent(self, event):
        over = self.card_at(event.position().toPoint())
        if over >= 0 and event.button() == Qt.LeftButton:
            self.on_open(self.cards[over].unit)

    # --- рисование ------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillPath(window_shape(self.rect(), 0 if self.window().isMaximized() else WINDOW["radius"]),
                   color("bg"))
        scale, left, top = self.frame()
        p.translate(left, top)
        p.scale(scale, scale)
        for i, card in enumerate(self.cards):
            self.trace(p, card, self.line(i))
        for i, card in enumerate(self.cards):
            self.sand(p, card, self.line(i), i)
        self.head(p)
        if self.report is not None:
            self.summary(p, self.clock - self.report)

    def whole(self, p, image, x, y, scale=1.0):
        p.save()
        p.translate(x, y)
        p.scale(scale, scale)
        for spread in (9, 5, 2):  # мягкая тень
            rounded(p, -CW / 2 - spread / 2, -CH / 2 + 4, CW + spread, CH + spread / 2, 24,
                    QColor(0, 0, 0, 7))
        p.drawImage(QRectF(-CW / 2, -CH / 2, CW, CH), image)
        p.restore()

    def trace(self, p, card, y):
        gone = clamp((card.q - .45) / .45)
        unit, land, fail = card.unit, card.land, card.fail
        if fail:
            p.setOpacity(fail)
            rounded(p, LX - 101, y - 32, 202, 64, 22, color("bad", .08), QPen(color("bad", .6), 1.5, Qt.DashLine))
            text(p, f"✕  {unit.old} · не вышло", LX, y - 10, 13, color("fg"))
            text(p, unit.error, LX, y + 12, 11, color("bad"), True, "center", 186)
            p.setOpacity(1)
            return
        if gone <= 0:
            return
        e = out(gone)
        p.save()
        p.translate(LX, y)
        p.scale(.94 + .06 * e, .94 + .06 * e)
        pen = QPen(color("ac" if land else "mu", e * (.35 + .35 * land)), 1.5, Qt.CustomDashLine)
        pen.setDashPattern([4, 4.6])
        pen.setDashOffset(-self.clock * 9)
        rounded(p, -101, -32, 202, 64, 22, color("ac", .08 * e) if land else None, pen)
        if land < 1:
            text(p, f"{unit.old}  →  {unit.new}", 0, 0, 13, color("mu", e * (1 - land) * .8))
        if land > 0:
            p.setOpacity(land)
            p.save()
            p.translate(-66, 0)
            p.scale(back(land), back(land))
            p.setPen(Qt.NoPen)
            p.setBrush(color("ac"))
            p.drawEllipse(QPointF(), 15, 15)
            tick(p, 0, 0, 15, color("on"), land)
            p.restore()
            slide = (1 - out(land)) * 14
            title = f"{unit.count} фото → PDF" if unit.new == "PDF" else f"{unit.old} → {unit.new}"
            text(p, title, -42, -9 + slide, 14, color("fg"), True, "left", 134)
            text(p, "готово за " + seconds(unit.seconds), -42, 11 + slide, 11, color("mu"), True, "left")
        p.restore()
        if 0 < land < 1:
            p.setPen(Qt.NoPen)
            for j in range(5):
                k = clamp(land * 1.5 - j * .1)
                p.setBrush(color("ac", (1 - k) * .9))
                r = 3.2 - j * .4
                p.drawEllipse(QPointF(mix(LX + CW / 2, RX - CW / 2, ease(k)), y), r, r)

    def sand(self, p, card, y, i):
        entry = back(clamp(self.clock * 3.2 - i * .18))
        if card.q <= 0:
            if card.fail < 1:
                p.setOpacity(1 - card.fail)
                self.whole(p, card.a, LX, y, entry)
                p.setOpacity(1)
            return
        if card.q >= 1:
            since = card.land
            lift = 1.03 if i == self.over else 1 + math.sin(since * math.pi) * .07
            self.whole(p, card.b, RX, y, lift)
            if 0 < since < 1:
                self.shine(p, RX, y, since)
                rounded(p, RX - CW / 2 - since * 18, y - CH / 2 - since * 12, CW + since * 36,
                        CH + since * 24, 26 + since * 10, None, QPen(color("ac", 1 - since), 2))
            if i == self.over:
                rounded(p, RX - CW / 2 - 3, y - CH / 2 - 3, CW + 6, CH + 6, 27, None, QPen(color("fg"), 2))
                p.setPen(Qt.NoPen)
                p.setBrush(color("on"))
                p.drawEllipse(QPointF(RX + CW / 2 - 22, y), 14, 14)
                text(p, "↗", RX + CW / 2 - 22, y, 15, color("ac"))
            return
        p.drawImage(QRectF(LX - CW / 2, y - CH / 2, CW, CH), card.left)
        p.drawImage(QRectF(RX - CW / 2, y - CH / 2, CW, CH), card.right)
        self.grains(p, card, y)

    def grains(self, p, card, y):
        """Крупинки в воздухе рисуются пачками по цвету и размеру: так быстрее."""
        t, accent = self.clock, QColor(T["ac"]).rgb() & 0xFFFFFF
        waiting = card.unit.state == "run" and card.q >= .14 + .72 * card.unit.progress - .02
        dots, tails = {}, {}
        top = (338 - y) * .62

        def spot(k, cell, x0, x1, yy):
            e, arc = ease(k), math.sin(k * math.pi)
            wave = math.sin(e * 7.5 + cell[2] * 2.4 - t * 3.2)
            return (x0 + (x1 - x0) * e + arc * (cell[3] - .5) * 34,
                    yy + arc * (top + wave * (34 + cell[2] * 20) + (cell[4] - .5) * 52))

        for cell in card.cells:
            if cell[9] != 1:
                continue
            k = (card.q - cell[8] * (1 - SPAN)) / SPAN
            if waiting:  # пока файл долго считается, поток не замирает
                k = clamp(k + math.sin(t * 2.6 + cell[3] * 6.3) * .05)
            x0 = LX - CW / 2 + cell[0] * CELL
            x1 = RX - CW / 2 + cell[0] * CELL
            yy = y - CH / 2 + cell[1] * CELL
            arc = math.sin(k * math.pi)
            px, py = spot(k, cell, x0, x1, yy)
            ink = accent if arc > .35 and cell[5] > .42 else cell[6] if k < .5 else cell[7]
            size = CELL * (1 - arc * (.25 + cell[4] * .5)) + (arc * 3.5 if cell[5] > .965 else 0)
            step = max(round(size * 2), 3)
            point = QPointF(px + size / 2, py + size / 2)
            dots.setdefault((ink, step, arc > .45), []).append(point)
            if arc > .4 and cell[5] > .55:
                bx, by = spot(max(k - .035, 0), cell, x0, x1, yy)
                tails.setdefault(ink, []).append(QLineF(bx + size / 2, by + size / 2, point.x(), point.y()))
        p.save()
        p.setRenderHint(QPainter.Antialiasing, False)  # крупинки мелкие, сглаживание им ни к чему
        for ink, lines in tails.items():
            shade = QColor(ink)
            shade.setAlpha(70)
            p.setPen(QPen(shade, 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLines(lines)
        for (ink, step, round_), points in dots.items():
            shade = QColor(ink)
            shade.setAlpha(235)
            p.setPen(QPen(shade, step / 2 * (1.16 if round_ else 1.1), Qt.SolidLine,
                          Qt.RoundCap if round_ else Qt.SquareCap if step < 3 else Qt.FlatCap))
            if not round_ and step >= 3:  # квадратные крупинки
                p.setPen(Qt.NoPen)
                p.setBrush(shade)
                half = step / 4 + .15
                p.drawRects([QRectF(q.x() - half, q.y() - half, half * 2, half * 2) for q in points])
            else:
                p.drawPoints(points)
        p.restore()
        if waiting:
            p.setPen(Qt.NoPen)
            for j in range(34):
                k = (t * (.34 + noise(j) * .3) + noise(j + 5)) % 1
                arc = math.sin(k * math.pi)
                x = mix(LX + 40, RX - 40, ease(k))
                dy = arc * (top + math.sin(k * 8 + j - t * 3) * 30 + (noise(j + 2) - .5) * 50)
                p.setBrush(color("ac", arc * .85))
                r = 1.2 + noise(j + 9) * 1.6
                p.drawEllipse(QPointF(x, y + dy), r, r)

    def shine(self, p, x, y, k):
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(x - CW / 2 + 2, y - CH / 2 + 1, CW - 4, CH - 2), 22, 22)
        p.setClipPath(clip)
        sx = x - CW / 2 - 60 + (CW + 120) * k
        light = QLinearGradient(sx - 40, y, sx + 40, y - 14)
        light.setColorAt(0, QColor(255, 255, 255, 0))
        light.setColorAt(.5, QColor(255, 255, 255, 170))
        light.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(sx - 45, y - CH / 2, 90, CH), light)
        p.restore()

    def head(self, p):
        end = self.end
        total = len(self.units)
        finished = sum(1 for u in self.units if u.state in ("done", "fail"))
        if end < .5:
            p.save()
            p.setOpacity(1 - end * 2)
            p.translate(0, -end * 26)
            q = clamp(self.shown)
            text(p, f"{round(q * 100)}%", MID, 78, 56, color("fg"))
            ready = min(finished, sum(1 for u in self.units[:self.page * PAGE]) +
                        sum(1 for c in self.cards if c.settled()))
            title = "Останавливаю…" if not self.cancel_btn.isEnabled() else \
                f"Пересыпаю в новый формат · готово {ready} из {total}"
            text(p, title, MID, 122, 15, color("mu"))
            rounded(p, 368, 142, 200, 4, 2, color("ac", .2))
            rounded(p, 368, 142, max(200 * q, 4), 4, 2, color("ac"))
            p.restore()
        enter = clamp(end * 2 - 1)
        if enter > 0:
            good = any(u.state == "done" for u in self.units)
            title = "Готово" if good else "Не вышло"
            p.setFont(font(38))
            width = QFontMetricsF(p.font()).horizontalAdvance(title)
            x = MID - (width + 70) / 2
            p.save()
            p.setOpacity(enter)
            p.translate(x + 27, 100)
            p.scale(back(enter), back(enter))
            p.fillPath(drop(0, 0, 25), color("ac" if good else "bad"))
            if good:
                tick(p, 0, 1, 24, color("on"), enter)
            else:
                text(p, "✕", 0, 1, 24, color("on"))
            p.restore()
            p.setOpacity(enter)
            text(p, title, x + 70 + (1 - enter) * 18, 100, 38, color("fg"), True, "left")
            p.setOpacity(1)

    def totals(self):
        """(получилось файлов, всего файлов, пары «что → во что»)."""
        good = total = 0
        pairs = {}
        for unit in self.units:
            total += unit.count
            if unit.state == "done":
                good += unit.count - unit.lost
                key = (unit.old, unit.new, unit.kind)
                pairs[key] = pairs.get(key, 0) + unit.count - unit.lost
        return good, total, pairs

    def summary(self, p, since):
        good, total, pairs = self.totals()

        def rise(delay):
            k = out(clamp((since - delay) / .55))
            p.setOpacity(k)
            return (1 - k) * 18

        word = ("файл" if good % 10 == 1 and good % 100 != 11 else
                "файла" if 2 <= good % 10 <= 4 and not 12 <= good % 100 <= 14 else "файлов")
        text(p, "Превратил", MID, 190 + rise(0), 13, color("mu"))
        dy = rise(.08)
        text(p, f"{good} {word}", MID, 222 + dy, 42, color("fg"))
        # плашки превращений
        shown = list(pairs.items())[:6]
        chips = []
        p.setFont(font(12))
        metrics = QFontMetricsF(p.font())
        for (old, new, kind), count in shown:
            tail = f" ×{count}" if count > 1 else ""
            chips.append((old, new, tail, kind, 44 + metrics.horizontalAdvance(f"{old} → {new}{tail}")))
        if len(pairs) > 6:
            chips.append(("", "", f"ещё {len(pairs) - 6}", "", 24 + metrics.horizontalAdvance(f"ещё {len(pairs) - 6}")))
        rows, width = [[]], 0
        for chip in chips:
            if rows[-1] and width + chip[4] > 340:
                rows.append([])
                width = 0
            rows[-1].append(chip)
            width += chip[4] + 7
        y, number = 260, 0
        for row in rows:
            x = MID - (sum(c[4] for c in row) + 7 * (len(row) - 1)) / 2
            for old, new, tail, kind, w in row:
                dy = rise(.3 + number * .07)
                number += 1
                rounded(p, x, y + dy, w, 32, 16, color("card"))
                if kind:
                    rounded(p, x + 10, y + 8 + dy, 16, 16, 6, QColor(COLORS[kind][0]))
                    at = x + 32
                    at += text(p, old + " ", at, y + 16 + dy, 12, color("mu"), True, "left")
                    at += text(p, "→ ", at, y + 16 + dy, 12, color("ac"), True, "left")
                    at += text(p, new, at, y + 16 + dy, 12, color("fg"), True, "left")
                    text(p, tail, at, y + 16 + dy, 11, color("mu"), True, "left")
                else:
                    text(p, tail, x + w / 2, y + 16 + dy, 12, color("mu"))
                x += w + 7
            y += 39
        y = max(y + 14, 352)
        dy = rise(.24)
        stats = ((seconds(self.took), "заняло"), (f"{good} из {total}", "готово"),
                 (str(total - good), "ошибок"))
        for i, (value, caption) in enumerate(stats):
            x = MID - 165 + i * 112
            rounded(p, x, y + dy, 106, 62, 18, color("card"))
            text(p, value, x + 53, y + 24 + dy, 17, color("bad" if i == 2 and total > good else "fg"),
                 True, "center", 100)
            text(p, caption, x + 53, y + 46 + dy, 10, color("mu"))
        dy = rise(.32)
        text(p, self.where + " · оригиналы не тронуты", MID, y + 82 + dy, 11, color("mu"), True,
             "center", 360)
        more = len(self.units) - len(self.cards)
        if more > 0:
            text(p, f"на экране последние {len(self.cards)} из {len(self.units)}", MID,
                 y + 100 + dy, 11, color("mu"))
        p.setOpacity(1)
